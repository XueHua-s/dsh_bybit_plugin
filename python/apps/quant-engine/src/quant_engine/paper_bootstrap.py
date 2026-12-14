"""Explicit credential-free synthetic service; migrations are a separate operator action."""

import argparse
import ipaddress
import secrets
import socket
from pathlib import Path

import uvicorn

from .bootstrap import loopback_host
from .builtin_paper_market import BuiltinPaperMarket
from .operator_telemetry import add_telemetry_argument, runtime_telemetry
from .paper_api import create_paper_app
from .paper_capability import PaperCapabilityBroker
from .paper_config import Capability, PostgresPaperTarget, capability_from_fd, synthetic_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Explicit synthetic internal-paper service (no exchange)")
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument("--database", type=Path, help="existing migrated SQLite database")
    storage.add_argument("--postgres-service", help="libpq service for an existing migrated PostgreSQL database")
    parser.add_argument("--session", required=True)
    provisioning = parser.add_mutually_exclusive_group(required=True)
    provisioning.add_argument("--capability-fd", type=int)
    provisioning.add_argument("--capability-socket")
    parser.add_argument("--host", type=loopback_host, default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    add_telemetry_argument(parser)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid_port")
    try:
        target = PostgresPaperTarget(args.postgres_service) if args.postgres_service is not None else args.database
        config = synthetic_config(target, args.session)
        order_scope = (target.service if isinstance(target, PostgresPaperTarget) else target, args.session)
        # The deployed paper process owns one immutable, credential-free bundle.
        # No fixture file, network feed, or model input is accepted at startup.
        fixture_registry = BuiltinPaperMarket(config)
        host = str(ipaddress.ip_address(args.host))
        origin_host = f"[{host}]" if ":" in host else host
        authority = f"{origin_host}:{args.port}"
        if args.capability_socket is not None:
            capability = Capability(secrets.token_urlsafe(48).encode("ascii"), args.session)
            broker = PaperCapabilityBroker(args.capability_socket, capability, f"http://{authority}")
            # Reserve the endpoint before admission/broker publication; never probe then rebind.
            with (
                socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM) as listener,
                runtime_telemetry(args.telemetry_port, "internal_paper", order_scope=order_scope) as telemetry,
            ):
                listener.bind((host, args.port))
                listener.listen(128)
                listener.setblocking(False)
                app = create_paper_app(
                    config,
                    capability,
                    broker=broker,
                    fixture_registry=fixture_registry,
                    telemetry=telemetry,
                    authority=authority,
                )
                server = uvicorn.Server(
                    uvicorn.Config(app, access_log=False, log_level="critical", timeout_graceful_shutdown=10)
                )
                server.run(sockets=[listener])
                if not server.started:
                    raise ValueError("private_capability_unavailable")
            return
        capability = capability_from_fd(args.capability_fd, args.session)
    except (ValueError, OSError):
        parser.error("private_capability_or_paper_configuration_unavailable")
    with runtime_telemetry(args.telemetry_port, "internal_paper", order_scope=order_scope) as telemetry:
        app = create_paper_app(
            config, capability, fixture_registry=fixture_registry, telemetry=telemetry, authority=authority
        )
        uvicorn.run(
            app, host=args.host, port=args.port, access_log=False, log_level="critical", timeout_graceful_shutdown=10
        )


if __name__ == "__main__":
    main()
