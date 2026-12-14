"""Check the independent engine through its same-user private broker."""

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import urlsplit

from .local_capability import MARKET_CAPABILITY_SESSION, read_local_capability
from .monitoring import HealthResponse

_MAX_HEALTH_BYTES = 262_144


def main() -> None:
    parser = argparse.ArgumentParser(description="Read authenticated public Testnet market readiness")
    parser.add_argument("--capability-socket", type=Path, required=True)
    parser.add_argument("--origin", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    try:
        token = read_local_capability(args.capability_socket, args.origin, MARKET_CAPABILITY_SESSION, "market")
        origin = urlsplit(args.origin)
        host = origin.hostname
        if host is None:
            raise ValueError("market_health_unavailable")
        with closing(HTTPConnection(host, origin.port, timeout=2)) as client:
            client.request("GET", "/api/v1/health", headers={"Authorization": f"Bearer {token}"})
            response = client.getresponse()
            if response.status not in {200, 503}:
                raise ValueError("market_health_unavailable")
            body = response.read(_MAX_HEALTH_BYTES + 1)
            if len(body) > _MAX_HEALTH_BYTES:
                raise ValueError("market_health_unavailable")
            health = HealthResponse.model_validate_json(body)
            ready = response.status == 200
            if health.ready != ready or (health.status == "ready") != ready:
                raise ValueError("market_health_unavailable")
            safe = health.model_copy(update={"last_error": "engine_error" if health.last_error else None})
            result = safe.model_dump_json()
            if token in result:
                raise ValueError("market_health_unavailable")
    except (HTTPException, OSError, ValueError):
        parser.exit(2, "market_health_unavailable\n")
    print(result)
    if not ready:
        parser.exit(1)
