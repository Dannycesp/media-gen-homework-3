"""The nebius-serverless Transport protocols (core/transport.py), answered by the backend."""

import json
from collections.abc import Mapping
from typing import Any

from nebius_serverless.core.transport import CreateResult

from localcloud import backend

FAILURES = {"ResourceExhausted": "capacity", "NotEnoughResources": "capacity"}


class _Transport:
    kind: str

    def __init__(self, *, profile: str | None = None, project: str | None = None) -> None:
        pass

    def _create(self, body: Mapping[str, Any], *, dry_run: bool) -> CreateResult:
        copy = {"metadata": dict(body["metadata"]), "spec": dict(body["spec"])}
        try:
            record = backend.create(self.kind, copy, dry_run=dry_run)
        except backend.CloudError as e:
            return CreateResult(
                failure=FAILURES.get(e.code, "rejected"), code=e.code, message=str(e)
            )
        if record is None:
            return CreateResult(accepted=True)
        return CreateResult(record["metadata"]["id"], accepted=True, state="STARTING")

    def create(self, body: Mapping[str, Any], idempotency_key: str) -> CreateResult:
        return self._create(body, dry_run=False)

    def dry_run(self, body: Mapping[str, Any]) -> CreateResult:
        return self._create(body, dry_run=True)

    def bucket_id(self, name: str, project: str) -> str | None:
        return backend.bucket_id(name)


class JobTransport(_Transport):
    kind = "job"

    def get(self, job_id: str) -> dict[str, Any]:
        return backend.get(job_id)

    def cancel(self, job_id: str) -> dict[str, Any]:
        backend.end(job_id, "CANCELLED")
        return {"id": job_id, "resource_id": job_id}


class EndpointTransport(_Transport):
    kind = "endpoint"

    def get(self, endpoint_id: str) -> dict[str, Any]:
        record = json.loads(json.dumps(backend.get(endpoint_id)))
        record["spec"].pop("auth_token", None)
        return record

    def reveal_token(self, endpoint_id: str) -> str | None:
        return backend.get(endpoint_id)["spec"].get("auth_token")

    def stop(self, endpoint_id: str) -> dict[str, Any]:
        return backend.end(endpoint_id, "STOPPED")

    def start(self, endpoint_id: str) -> dict[str, Any]:
        return backend.start(endpoint_id)

    def delete(self, endpoint_id: str) -> dict[str, Any]:
        return backend.end(endpoint_id, "DELETED")
