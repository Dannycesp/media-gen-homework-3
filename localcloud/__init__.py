"""Nebius Serverless AI, simulated on this machine: Jobs, Endpoints, a bucket, a price clock.

Notebooks call activate() once, before any course import. With LOCALCLOUD=0 nothing is
simulated and the same notebooks talk to the real Nebius. Differences: docs/LOCAL_VS_CLOUD.md.
"""

import os

from dotenv import load_dotenv

from localcloud import backend


def activate() -> None:
    """Point the course code (nebius-serverless, boto3, aws, LLM clients) at this machine."""
    load_dotenv(backend.REPO / ".env")
    if os.getenv("LOCALCLOUD") == "0":
        return
    import nebius_serverless as ns
    from nebius_serverless.core import sdk_transport

    from localcloud import transport

    ns.configure(project=backend.PROJECT, region=backend.REGION)
    sdk_transport.SdkTransport = transport.JobTransport
    sdk_transport.SdkEndpointTransport = transport.EndpointTransport
    for name in ("REQUESTS_CA_BUNDLE", "SSL_CERT_FILE"):  # Endpoints are https, with our own CA
        os.environ[name] = str(backend.CA_BUNDLE)
    print(
        f"localcloud: simulated Nebius on this machine, "
        f"{backend.STARTUP_S:g} s simulated VM start per GPU resource"
    )
