"""Jobs and Endpoints as Docker containers, with Nebius record shapes and states.

One JSON record per resource under .localcloud/. There is no daemon: a resource's state is
read from its container each time somebody asks.
"""

import json
import os
import shlex
import socket
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path(os.getenv("LOCALCLOUD_HOME", REPO / ".localcloud"))
S3_ROOT = HOME / "s3"  # each bucket is a folder: Jobs mount it, the S3 gateway serves it
TLS = HOME / "certs"
CA_BUNDLE = TLS / "bundle.pem"
HF_CACHE = Path(os.getenv("HF_HOME", Path.home() / ".cache/huggingface"))

PROJECT = "project-local"
REGION = "eu-north1"
# Create to container start of one H100 Job, measured by the course (module 1, lesson 05)
STARTUP_S = float(os.getenv("LOCALCLOUD_STARTUP_S", "157.7"))
QUOTA = 2  # preemptible VMs per region on a new Nebius account (module 3, lesson 3.1)
MIN_FREE_GB = 16  # one Sana worker; the GPU shares this memory with the rest of the machine

WORKER = "santa-worker:local"
IMAGES = {  # the course's amd64 images -> our arm64 build of the same code
    "docker.io/mnrozhkov/santa-worker:v0.1.0": WORKER,
    "cr.eu-north1.nebius.cloud/e00gw2b7v3pxetvpy7/sana-serve:d315ae1": WORKER,
}
SERVE = (
    "uvicorn serve:app --app-dir /app --host 0.0.0.0 --port 8000 "
    "--ssl-keyfile /tls/key.pem --ssl-certfile /tls/cert.pem"
)
FINAL = {"COMPLETED", "FAILED", "ERROR", "CANCELLED", "STOPPED", "DELETED"}


class CloudError(RuntimeError):
    """What Nebius would refuse. code is the API's status name."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def docker(*args: str) -> str:
    result = subprocess.run(["docker", *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"docker {args[0]}: {result.stderr.strip()}")
    return result.stdout.strip()


def now() -> datetime:
    return datetime.now(UTC)


def free_gb() -> float:
    fields = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    return int(fields["MemAvailable"].split()[0]) / 1024**2


# --- records -------------------------------------------------------------------------------


def _path(resource_id: str) -> Path:
    return HOME / "resources" / f"{resource_id}.json"


def _save(record: dict) -> dict:
    path = _path(record["metadata"]["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(record, indent=2))
    temporary.replace(path)
    return record


def get(resource_id: str) -> dict:
    """The record, with its state brought up to date from the container."""
    try:
        record = json.loads(_path(resource_id).read_text())
    except FileNotFoundError:
        raise CloudError("NotFound", f"{resource_id} does not exist") from None
    status = record["status"]
    if status["state"] in FINAL:
        return record
    state = json.loads(docker("inspect", "--format", "{{json .State}}", f"lc-{resource_id}"))
    started = datetime.fromisoformat(status["billed_from"]) + timedelta(seconds=STARTUP_S)
    if state["Status"] in {"created", "running"}:
        status["state"] = "RUNNING" if now() >= started else "STARTING"
        if status["state"] == "RUNNING":
            status.setdefault("started_at", started.isoformat())
        return _save(record)
    return _close(record, "COMPLETED" if state["ExitCode"] == 0 else "FAILED", state["FinishedAt"])


def everything(kind: str) -> list[dict]:
    """Every record of one kind ("job" or "endpoint"), deleted ones included, oldest first."""
    ids = [p.stem for p in (HOME / "resources").glob(f"ai{kind}-*.json")]
    return sorted((get(i) for i in ids), key=lambda r: r["metadata"]["created_at"])


def _close(record: dict, state: str, finished: str | None = None) -> dict:
    """End the billed interval and the container's life."""
    status = record["status"]
    if start := status.pop("billed_from", None):
        end = datetime.fromisoformat(finished) if finished else now()
        status["finished_at"] = end.isoformat()
        status["billed_s"] += (end - datetime.fromisoformat(start)).total_seconds()
    status["state"] = state
    return _save(record)


# --- lifecycle -----------------------------------------------------------------------------


def create(kind: str, body: dict, *, dry_run: bool = False) -> dict | None:
    """Create a Job or an Endpoint from a Nebius request body."""
    spec = body["spec"]
    name = body["metadata"]["name"]
    if spec["image"] not in IMAGES:
        raise CloudError("InvalidArgument", f"no local build of {spec['image']}")
    for volume in spec.get("volumes", []):
        if not (S3_ROOT / volume["source"]).is_dir():
            raise CloudError("NotFound", f"bucket {volume['source']}")
    if any(r["metadata"]["name"] == name and r["status"]["state"] != "DELETED"
           for r in everything(kind)):  # fmt: skip
        raise CloudError("AlreadyExists", f"{kind} {name}")
    if dry_run:
        return None
    _check_capacity()

    resource_id = f"ai{kind}-{uuid.uuid4().hex[:12]}"
    files = HOME / "injected" / resource_id
    for i, item in enumerate(spec.pop("injected_files", [])):
        files.mkdir(parents=True, exist_ok=True)
        (files / str(i)).write_bytes(item["content"])
        spec.setdefault("injected", []).append([str(files / str(i)), item["container_path"]])
    if kind == "endpoint":
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            spec["local_port"] = s.getsockname()[1]
    record = {
        "metadata": {**body["metadata"], "id": resource_id, "created_at": now().isoformat()},
        "spec": spec,
        "status": {"state": "STARTING", "billed_s": 0.0},
    }
    return _launch(record)


def _check_capacity() -> None:
    running = [r for k in ("job", "endpoint") for r in everything(k)
               if r["status"]["state"] not in FINAL]  # fmt: skip
    if len(running) >= QUOTA:
        raise CloudError("ResourceExhausted", f"Spot quota: {QUOTA} GPUs, all in use")
    if free_gb() < MIN_FREE_GB:
        raise CloudError("NotEnoughResources", f"{free_gb():.0f} GB free, need {MIN_FREE_GB}")


def _launch(record: dict) -> dict:
    """Run the container. It sleeps through the simulated VM start, then runs the command."""
    resource_id, spec, status = record["metadata"]["id"], record["spec"], record["status"]
    status |= {"state": "STARTING", "billed_from": now().isoformat()}
    if spec.get("container_command"):
        command = [spec["container_command"], *shlex.split(spec.get("args", ""))]
    else:
        command = shlex.split(SERVE)
    if timeout := spec.get("timeout_seconds"):
        command = ["timeout", str(timeout), *command]
    # The weights are read from disk; read-only, so a Job never downloads into the shared cache
    mounts = [f"{HF_CACHE}:/cache/huggingface:ro"]
    mounts += [f"{S3_ROOT / v['source']}:{v['container_path']}:{v['mode']}"
               for v in spec.get("volumes", [])]  # fmt: skip
    mounts += [f"{local}:{inside}:ro" for local, inside in spec.get("injected", [])]
    ports = []
    if port := spec.get("local_port"):
        mounts.append(f"{TLS}:/tls:ro")
        ports = ["-p", f"127.0.0.1:{port}:8000"]
        status["public_endpoints"] = [f"https://localhost:{port}"]
    _save(record)
    try:
        # fmt: off
        docker(
            "run", "-d", "--name", f"lc-{resource_id}", "--gpus", "all", "--shm-size", "16g",
            "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
            *ports, *(part for mount in mounts for part in ("-v", mount)),
            "--entrypoint", "sh", IMAGES[spec["image"]],
            "-c", 'sleep "$1"; shift; exec "$@"', "sh", str(STARTUP_S), *command,
        )
        # fmt: on
    except RuntimeError:
        _close(record, "ERROR")
        raise
    return record


def end(resource_id: str, state: str, code: str | None = None) -> dict:
    """Kill the container now: a cancel, a stop, a delete, or a simulated Spot preemption."""
    record = get(resource_id)
    if record["status"]["state"] not in FINAL:
        docker("kill", f"lc-{resource_id}")
        record = get(resource_id)
        if code:
            record["status"]["state_details"] = {"code": code}
        record["status"]["state"] = state
    elif state == "DELETED":
        record["status"]["state"] = state
    if state in {"STOPPED", "DELETED"}:  # Jobs keep their container for the logs
        subprocess.run(["docker", "rm", "-f", f"lc-{resource_id}"], capture_output=True)
    return _save(record)


def start(resource_id: str) -> dict:
    record = get(resource_id)
    if record["status"]["state"] != "STOPPED":
        raise CloudError("FailedPrecondition", f"{resource_id} is {record['status']['state']}")
    _check_capacity()
    return _launch(record)


def bucket_id(name: str) -> str | None:
    """Locally a bucket's id is its name."""
    return name if name and (S3_ROOT / name).is_dir() else None
