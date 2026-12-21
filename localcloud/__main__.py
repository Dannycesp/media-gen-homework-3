"""uv run python -m localcloud up | down | usage | preempt JOB_ID"""

import secrets
import subprocess
import sys

import certifi

from localcloud import backend

S3_CONTAINER = "localcloud-s3"
S3_PORT = 17070
BUCKET = "ai-media-gen"
SPOT_USD_PER_HOUR = 2.07  # H100 spot, module 1 lesson 05 (read by the course on 2026-11-15)


def write_env() -> None:
    env = backend.REPO / ".env"
    if env.exists():
        return
    example = (backend.REPO / ".env.example").read_text()
    env.write_text(example.replace("<generated>", secrets.token_hex(16)))
    env.chmod(0o600)
    print("wrote .env with a new local S3 secret")


def make_certificate() -> None:
    """A CA of our own and a certificate for localhost: Nebius Endpoints are always https."""
    if backend.CA_BUNDLE.exists():
        return
    backend.TLS.mkdir(parents=True, exist_ok=True)

    def openssl(*args: str) -> None:
        subprocess.run(["openssl", *args], check=True, capture_output=True, cwd=backend.TLS)

    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-subj",
            "/CN=localcloud CA", "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "ca.key", "-out", "ca.pem")  # fmt: skip
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
            "-keyout", "key.pem", "-out", "localhost.csr")  # fmt: skip
    (backend.TLS / "san.ext").write_text(
        "subjectAltName=DNS:localhost,IP:127.0.0.1\nauthorityKeyIdentifier=keyid\n"
        "basicConstraints=CA:FALSE\n"
    )
    openssl("x509", "-req", "-in", "localhost.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
            "-CAcreateserial", "-days", "365", "-extfile", "san.ext", "-out", "cert.pem")  # fmt: skip
    ca = (backend.TLS / "ca.pem").read_text()
    backend.CA_BUNDLE.write_text(open(certifi.where()).read() + ca)


def up() -> None:
    write_env()
    make_certificate()
    (backend.S3_ROOT / BUCKET).mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker", "rm", "-f", S3_CONTAINER], capture_output=True)
    # fmt: off
    backend.docker(
        "run", "-d", "--name", S3_CONTAINER, "--restart", "unless-stopped",
        "--user", f"{backend.os.getuid()}:{backend.os.getgid()}",
        "--env-file", str(backend.REPO / ".env"),
        "-p", f"127.0.0.1:{S3_PORT}:7070", "-v", f"{backend.S3_ROOT}:/s3",
        "versity/versitygw:v1.12.0", "--region", backend.REGION, "posix", "/s3",
    )
    # fmt: on
    print(f"S3 gateway on http://localhost:{S3_PORT}, bucket {BUCKET}")


def usage() -> None:
    """Billing -> Usage: every GPU resource, how long it billed and what an H100 would cost."""
    total = 0.0
    print(f"{'name':<44}{'state':<11}{'billed s':>9}{'USD at $2.07/h':>16}")
    for kind in ("endpoint", "job"):
        for r in backend.everything(kind):
            seconds = r["status"]["billed_s"]
            total += seconds
            usd = seconds * SPOT_USD_PER_HOUR / 3600
            print(
                f"{r['metadata']['name']:<44}{r['status']['state']:<11}{seconds:>9.0f}{usd:>16.4f}"
            )
    print(f"{'total':<55}{total:>9.0f}{total * SPOT_USD_PER_HOUR / 3600:>16.4f}")


match sys.argv[1:]:
    case ["up"]:
        up()
    case ["down"]:
        backend.docker("rm", "-f", S3_CONTAINER)
    case ["usage"]:
        usage()
    case ["preempt", job_id]:
        backend.end(job_id, "ERROR", code="Preempted")
    case _:
        sys.exit(__doc__)
