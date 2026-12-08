"""Safe local CLI and deterministic offline Pydantic/OpenAPI export."""

from __future__ import annotations

import argparse
import ipaddress
import json
import secrets
import socket
from contextlib import ExitStack
from pathlib import Path
from typing import Never

import uvicorn
from quant_data.market_store import MarketSnapshotStore
from quant_data.research_artifacts import ResearchArtifactStore

from .api import create_app, validate_symbols
from .bybit_public_instrument import BybitPublicInstrumentReader
from .instrument_catalog import InstrumentCatalog
from .local_capability import MARKET_CAPABILITY_SESSION, LocalCapabilityBroker
from .market_instrument_api import InstrumentMetadata
from .operator_telemetry import add_telemetry_argument, runtime_telemetry
from .paper_config import Capability
from .research_lab_model import ResearchModelLedger
from .research_pair_datasets import load_pair_datasets
from .research_passive_datasets import load_passive_datasets
from .research_scheduled_review import ScheduledResearchPin
from .research_strategy_api import load_strategy_datasets
from .research_venue_datasets import load_venue_datasets
from .service import EngineService


def loopback_host(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
        if address.is_loopback:
            return str(address)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("only loopback IP addresses are allowed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Public linear Testnet observation service; no trading")
    parser.add_argument("--symbols", nargs="+", required=True)
    parser.add_argument("--host", type=loopback_host, default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--capability-socket", required=True, help="private Unix socket for local observation access")
    parser.add_argument("--stale-after", type=float, default=30.0)
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument("--database", type=Path, help="existing migrated SQLite database")
    storage.add_argument("--postgres-service", help="libpq service for an existing migrated PostgreSQL database")
    parser.add_argument(
        "--strategy-dataset", type=Path, action="append", default=[], help="load a local closed-candle research archive"
    )
    parser.add_argument(
        "--venue-dataset",
        nargs=2,
        type=Path,
        metavar=("ARCHIVE", "SPEC"),
        action="append",
        default=[],
        help="load a recorded market-event archive and its offline replay settings",
    )
    parser.add_argument(
        "--passive-dataset",
        nargs=2,
        type=Path,
        metavar=("ARCHIVE", "SPEC"),
        action="append",
        default=[],
        help="load a sealed order-book and trade archive with research window settings",
    )
    parser.add_argument(
        "--pair-dataset", type=Path, action="append", default=[], help="load a sealed two-contract research archive"
    )
    artifacts = parser.add_mutually_exclusive_group()
    artifacts.add_argument("--research-artifacts", type=Path, help="existing migrated research SQLite destination")
    artifacts.add_argument("--research-artifacts-postgres-service", help="separate migrated research libpq destination")
    model = parser.add_mutually_exclusive_group()
    model.add_argument("--research-model-ledger", type=Path, help="existing model SQLite source opened read-only")
    model.add_argument("--research-model-postgres-service", help="existing libpq model ledger source opened read-only")
    parser.add_argument(
        "--review-schedule",
        nargs=2,
        action="append",
        default=[],
        metavar=("SYMBOL", "SHA256"),
        help="expose one verified scheduled research report per configured symbol",
    )
    add_telemetry_argument(parser)
    args = parser.parse_args()
    market_target = args.database if args.postgres_service is None else args.postgres_service
    artifact_target = (
        args.research_artifacts
        if args.research_artifacts_postgres_service is None
        else args.research_artifacts_postgres_service
    )
    model_source: Path | str | None = (
        args.research_model_ledger
        if args.research_model_postgres_service is None
        else args.research_model_postgres_service
    )
    if not 1 <= args.port <= 65535 or args.port == 80:
        parser.error("an explicit non-default HTTP port is required")
    try:
        symbols = validate_symbols(tuple(args.symbols))
        review_schedules = tuple(
            ScheduledResearchPin(symbol=symbol, schedule_sha256=digest) for symbol, digest in args.review_schedule
        )
        store = (
            MarketSnapshotStore.postgres(args.postgres_service)
            if args.postgres_service is not None
            else MarketSnapshotStore.sqlite(args.database)
        )
        with ExitStack() as resources:
            resources.callback(store.close)
            host, port = args.host, args.port
            authority = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
            capability = Capability(
                secrets.token_urlsafe(48).encode("ascii"), MARKET_CAPABILITY_SESSION, frozenset({"observe"})
            )
            broker = LocalCapabilityBroker(
                args.capability_socket, capability, f"http://{authority}", environment="market"
            )
            telemetry = resources.enter_context(runtime_telemetry(args.telemetry_port, "market"))
            artifact_store = None
            if artifact_target is not None:
                sources = (market_target,) if model_source is None else (market_target, model_source)
                artifact_store = ResearchArtifactStore(artifact_target, separate_from=sources)
                resources.callback(artifact_store.close)
            model_ledger = None if model_source is None else ResearchModelLedger(model_source)
            if model_ledger is not None:
                resources.callback(model_ledger.close)
            app = create_app(
                symbols,
                capability=capability,
                authority=authority,
                broker=broker,
                service=EngineService(symbols, market_store=store),
                stale_after=args.stale_after,
                strategy_datasets=load_strategy_datasets(args.strategy_dataset),
                venue_datasets=(*load_venue_datasets(args.venue_dataset), *load_passive_datasets(args.passive_dataset)),
                pair_datasets=load_pair_datasets(args.pair_dataset),
                instrument_catalog=InstrumentCatalog(),
                instrument_metadata=(
                    None
                    if store.instruments is None
                    else InstrumentMetadata(store.instruments, BybitPublicInstrumentReader())
                ),
                research_artifacts=artifact_store,
                model_ledger=model_ledger,
                review_schedules=review_schedules,
                telemetry=telemetry,
            )
            listener = resources.enter_context(socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET))
            listener.bind((host, port))
            listener.listen(128)
            listener.setblocking(False)
            server = uvicorn.Server(uvicorn.Config(app, access_log=False, timeout_graceful_shutdown=10))
            server.run(sockets=[listener])
            if not server.started:
                raise ValueError("market_engine_startup_failed")
    except ValueError as error:
        parser.error(str(error))
    except (FileNotFoundError, RuntimeError) as error:
        parser.error(str(error))
    except OSError:
        parser.error("market_engine_listener_unavailable")


def export_openapi() -> None:
    """Generate schema without entering ASGI lifespan or opening network sockets."""
    parser = argparse.ArgumentParser(description="Export deterministic engine OpenAPI without starting ingestion")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--paper", action="store_true", help="Export the separate optional internal-paper application")
    kind.add_argument("--demo", action="store_true", help="Export Demo observation without opening its listener")
    kind.add_argument("--testnet", action="store_true", help="Export Testnet observation without opening its listener")
    kind.add_argument("--mainnet", action="store_true", help="Export Mainnet observation without opening its listener")
    kind.add_argument("--dsh", action="store_true", help="Export the authenticated DSH Host routes")
    args = parser.parse_args()
    serialized = json.dumps(_openapi_document(args), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text() != serialized:
            parser.exit(1, "OpenAPI schema is out of date\n")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized)


def _openapi_document(args: argparse.Namespace) -> dict[str, object]:
    if args.dsh:
        from .dsh_gateway_contract import dsh_gateway_schema

        return dsh_gateway_schema()
    if args.paper:
        from .paper_api import create_paper_app
        from .paper_config import synthetic_config

        app = create_paper_app(
            synthetic_config(Path("/nonexistent/schema-only"), "schema-session"),
            Capability(b"x" * 32, "schema-session"),
        )
    elif args.demo:
        from .bybit_demo_status import create_demo_status_app

        def unused_demo() -> Never:
            raise RuntimeError("schema-only")

        app = create_demo_status_app(
            Capability(b"x" * 32, "schema-session"),
            "127.0.0.1:8769",
            unused_demo,
            unused_demo,
            lambda _: None,
            lambda _: None,
        )
    elif args.testnet:
        from .bybit_status_api import create_testnet_status_app

        def unused_status() -> Never:
            raise RuntimeError("schema-only")

        app = create_testnet_status_app(
            Capability(b"x" * 32, "schema-session"), "127.0.0.1:8767", unused_status, lambda _: None
        )
    elif args.mainnet:
        from .bybit_mainnet_status import create_mainnet_status_app

        def unused_observation() -> Never:
            raise RuntimeError("schema-only")

        app = create_mainnet_status_app(
            Capability(b"x" * 32, "schema-session"),
            "127.0.0.1:8768",
            lambda _: unused_observation(),
            unused_observation,
        )
    else:
        app = create_app(
            ("BTCUSDT",), capability=Capability(b"x" * 32, MARKET_CAPABILITY_SESSION), authority="127.0.0.1:8765"
        )
    return app.openapi()


if __name__ == "__main__":
    main()
