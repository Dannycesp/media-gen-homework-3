"""The `nebius` commands the course uses, answered by the backend. LOCALCLOUD=0 runs the real CLI."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from localcloud import backend
from localcloud.backend import CloudError


def _seconds(text: str) -> int:
    return int(text[:-1]) * {"s": 1, "m": 60, "h": 3600}[text[-1]]


def _create_job(args: list[str]) -> dict:
    p = argparse.ArgumentParser()
    for flag in ("--parent-id", "--name", "--image", "--container-command", "--args", "--platform",
                 "--preset", "--disk-size", "--timeout", "--restart-policy", "--subnet-id",
                 "--format"):  # fmt: skip
        p.add_argument(flag)
    for flag in ("--preemptible", "--follows-spot-price", "--async", "--dry-run"):
        p.add_argument(flag, action="store_true")
    for flag in ("--inject-file", "--volume"):
        p.add_argument(flag, action="append", default=[])
    a = p.parse_args(args)
    files = [item.split(":", 1) for item in a.inject_file]
    volumes = [item.split(":") for item in a.volume]
    body = {
        "metadata": {"parent_id": a.parent_id, "name": a.name},
        "spec": {
            "image": a.image,
            "container_command": a.container_command,
            "args": a.args,
            "platform": a.platform,
            "preset": a.preset,
            "preemptible": a.preemptible,
            "timeout_seconds": _seconds(a.timeout),
            "injected_files": [
                {"content": Path(local).read_bytes(), "container_path": inside}
                for local, inside in files
            ],
            "volumes": [
                {"source": source, "container_path": inside, "mode": (*mode, "rw")[0]}
                for source, inside, *mode in volumes
            ],
        },
    }
    record = backend.create("job", body, dry_run=a.dry_run)
    return {"resource_id": record["metadata"]["id"]} if record else {}


def _option(args: list[str], name: str) -> str | None:
    return args[args.index(name) + 1] if name in args else None


def run(args: list[str]) -> str:
    """Answer one command with what the real CLI prints: JSON, or plain text."""
    match args:
        case ["profile", "current", *_]:
            return "localcloud"
        case ["config", "get", "parent-id", *_]:
            return backend.PROJECT
        case ["storage", "bucket", "get-by-name", *rest]:
            found = backend.bucket_id(_option(rest, "--name"))
            if not found:
                raise CloudError("NotFound", f"bucket {_option(rest, '--name')}")
            answer = {"metadata": {"id": found}, "status": {"region": backend.REGION}}
        case ["ai", "job", "create", *rest]:
            answer = _create_job(rest)
        case ["ai", "job", "operation", "list", *rest]:
            record = backend.get(_option(rest, "--resource-id"))
            done = record["status"].get("finished_at")
            cancelled = record["status"]["state"] == "CANCELLED"
            answer = {"operations": [{"description": "Cancel Job", "finished_at": done}]
                      if cancelled else []}  # fmt: skip
        case ["ai", "job" | "endpoint" as kind, "list", *_]:
            items = [r for r in backend.everything(kind) if r["status"]["state"] != "DELETED"]
            answer = {"items": items}
        case ["ai", "job" | "endpoint" as kind, "get-by-name", *rest]:
            named = [r for r in backend.everything(kind)
                     if r["metadata"]["name"] == _option(rest, "--name")]  # fmt: skip
            if not named:
                raise CloudError("NotFound", f"{kind} {_option(rest, '--name')}")
            answer = named[-1]
        case ["ai", "job" | "endpoint", verb, *rest]:
            resource_id = _option(rest, "--id") or rest[0]
            match verb:
                case "get":
                    answer = backend.get(resource_id)
                case "logs":
                    flags = ["-f"] if "--follow" in rest else []
                    subprocess.run(["docker", "logs", *flags, f"lc-{resource_id}"])
                    return ""
                case "cancel" | "stop" | "delete":
                    state = {"cancel": "CANCELLED", "stop": "STOPPED", "delete": "DELETED"}[verb]
                    answer = backend.end(resource_id, state)
                case "start":
                    answer = backend.start(resource_id)
                case _:
                    raise CloudError("Unimplemented", f"localcloud has no `{' '.join(args[:3])}`")
        case _:
            raise CloudError("Unimplemented", f"localcloud has no `{' '.join(args[:3])}`")
    if answer.get("status", {}).get("state") == "DELETED" and "delete" not in args:
        raise CloudError("NotFound", answer["metadata"]["id"])
    return json.dumps(answer, indent=2)


def main() -> None:
    if os.getenv("LOCALCLOUD") == "0":
        here = Path(sys.argv[0]).resolve().parent
        path = [p for p in os.environ["PATH"].split(":") if Path(p).resolve() != here]
        real = shutil.which("nebius", path=":".join(path))
        if not real:
            sys.exit("LOCALCLOUD=0, but the real nebius CLI is not installed")
        os.execv(real, ["nebius", *sys.argv[1:]])
    try:
        print(run(sys.argv[1:]))
    except CloudError as e:
        sys.exit(str(e))
