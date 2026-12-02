"""Authenticate and continuously reconcile an isolated Bybit Demo account."""

import argparse
import asyncio
import fcntl
import json
import secrets
import sys
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

from quant_data.commands import Environment, identifier
from quant_data.ledger import CommandLedger
from quant_data.migrations import revision_is_at_least
from quant_data.native_cancel import NativeCancelStore
from quant_data.native_entry_control import NativeEntryControl
from quant_data.native_protection import NATIVE_PROTECTION_REVISION
from quant_data.postgres_owner import OwnerUnavailable
from quant_data.reconciliation_contracts import ReconciliationEnvironment, ReconciliationRecord
from quant_execution.bybit_account import BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitDemoReconciliationReader
from quant_execution.bybit_native_node import NativeBybitRuntime, create_demo_runtime
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from quant_execution.bybit_read_transport import ReadTransport, UrllibReadTransport
from sqlalchemy.orm import sessionmaker

from .bybit_database import open_bybit_database
from .bybit_demo_status import DemoOwnerStatus, create_demo_status_app
from .bybit_entry_gate import BybitEntryGate
from .bybit_operator_cancel import OperatorCancel, OperatorCancelExecution
from .bybit_operator_exit import OperatorExit, OperatorExitExecution
from .bybit_operator_frame import OperatorReceipt
from .bybit_operator_order import OperatorOrder, OperatorOrderExecution
from .bybit_owner_supervisor import OwnerLifecycle, RecoverableNativeFailure, supervise_owner
from .bybit_private_frame import read_private_frame, read_profile_credential
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession, BybitEntrySession, BybitSessionUnavailable
from .bybit_strategy_status import current_private_stream, fresh_reconciliation
from .local_capability import LocalCapabilityBroker
from .local_database_lock import open_bybit_account_lock
from .local_http_server import LOOPBACK_HOST, LoopbackCapabilityServer
from .market_data import Connector
from .native_process_output import sanitized_native_output
from .operator_telemetry import RuntimeTelemetry, add_telemetry_argument, runtime_telemetry
from .paper_config import Capability
from .telemetry_adapters import MeasureHttp, MeasureVenueReads, owner_publisher
from .trading_observation import DemoTradingBook, demo_book

_SCHEMA_REVISION = NATIVE_PROTECTION_REVISION
_ORDER_REVISION = NATIVE_PROTECTION_REVISION
type DemoRuntimeFactory = Callable[[ProfileBinding, BybitCredentialMaterial, tuple[str, ...]], NativeBybitRuntime]
type _DemoExecution = OperatorOrderExecution | OperatorCancelExecution | OperatorExitExecution


async def serve_demo(
    database: Path | str,
    profile: ProfileBinding,
    session_id: str,
    account_ref: str,
    reader: BybitDemoReconciliationReader,
    capability_path: Path,
    port: int,
    *,
    interval: float,
    publish: Callable[[dict[str, object]], None],
    telemetry: RuntimeTelemetry | None = None,
    connector: Connector | None = None,
    lock_directory: Path | None = None,
    order: OperatorOrder | None = None,
    cancel: OperatorCancel | None = None,
    cancel_symbol: str | None = None,
    position_exit: OperatorExit | None = None,
    runtime_factory: DemoRuntimeFactory = create_demo_runtime,
) -> None:
    identifier(session_id, "session")
    identifier(account_ref, "account")
    if not BybitRestEndpoint.DEMO.matches(profile) or not 0 < interval <= 10 or not 1 <= port <= 65535:
        raise ValueError("invalid Demo owner scope")
    if any(
        uid is not None and (not uid.isascii() or not 1 <= len(uid) <= 32)
        for uid in (
            profile.expected_uid,
            profile.expected_parent_uid,
        )
    ):
        raise ValueError("invalid Demo account identity")
    if isinstance(database, Path) and (database.is_symlink() or not database.is_file()):
        raise ValueError("existing Demo operator database required")
    if order is not None and (
        order.command.environment is not Environment.DEMO
        or order.command.account_ref != account_ref
        or order.policy.environment != "demo"
        or order.policy.account_id != account_ref
        or order.demo_fee_ceiling is None
    ):
        raise ValueError("invalid Demo native order scope")
    if (cancel is None) != (cancel_symbol is None) or (cancel is not None and cancel.environment != "demo"):
        raise ValueError("invalid Demo native cancellation scope")
    if sum(action is not None for action in (order, cancel, position_exit)) > 1 or (
        position_exit is not None
        and (
            position_exit.command.environment is not Environment.DEMO
            or position_exit.command.account_ref != account_ref
            or position_exit.command.exit_mode is None
            or position_exit.demo_fee_ceiling is None
        )
    ):
        raise ValueError("invalid Demo native exit scope")
    submission = order if order is not None else position_exit
    symbol = submission.command.symbol if submission is not None else cancel_symbol
    symbols = () if symbol is None else (symbol,)
    locks = Path.home() / ".bybit-quant-demo" if lock_directory is None else lock_directory
    with open_bybit_account_lock(locks, profile.expected_uid) as identity:
        fcntl.flock(identity, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open_bybit_database(database, exclusive="demo") as storage:
            with storage.engine.connect() as connection:
                if not revision_is_at_least(connection, _SCHEMA_REVISION if submission is None else _ORDER_REVISION):
                    raise ValueError("current Demo account schema required")
            sessions = sessionmaker(storage.engine)
            ledger = CommandLedger(sessions)
            cancels = NativeCancelStore(sessions, session_id, environment=ReconciliationEnvironment.DEMO)
            fingerprint = sha256(
                json.dumps(asdict(profile), sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()

            async def attempt(lifecycle: OwnerLifecycle, restarts: int) -> None:
                await asyncio.to_thread(reader.verified_stream_credential, profile)
                if lifecycle.stopping():
                    return
                session: BybitAccountSession
                native = None
                execution: _DemoExecution | None = None
                receipt = None
                if order is not None and restarts == 0:
                    entry = BybitEntrySession(
                        sessions,
                        session_id=session_id,
                        account_ref=account_ref,
                        binding=profile,
                        config_fingerprint=fingerprint,
                        environment=ReconciliationEnvironment.DEMO,
                        demo_entry_revision=order.entry_revision,
                        ownership=storage.ownership,
                    )
                    session = entry
                else:
                    session = BybitAccountSession(
                        sessions,
                        session_id=session_id,
                        account_ref=account_ref,
                        binding=profile,
                        config_fingerprint=fingerprint,
                        environment=ReconciliationEnvironment.DEMO,
                        ownership=storage.ownership,
                    )
                await asyncio.to_thread(session.open)
                stream = BybitPrivateStream(session, reader, connector=connector)
                if order is not None and isinstance(session, BybitEntrySession) and ledger.find(order.command) is None:
                    control = NativeEntryControl(sessions, session_id, account_ref, environment=Environment.DEMO)
                    authorized = control.state()
                    execution = OperatorOrderExecution(
                        order, session, ledger, BybitEntryGate(storage.gate, control), authorized
                    )
                elif cancel is not None and restarts == 0:
                    execution = OperatorCancelExecution(cancel, session, cancels)
                    receipt = execution.prior_receipt(symbols, stopping=lifecycle.stopping)
                elif position_exit is not None and restarts == 0:
                    execution = OperatorExitExecution(position_exit, session, ledger)
                    receipt = execution.prior_receipt(symbols, stopping=lifecycle.stopping)
                if execution is not None and receipt is None:
                    material = await asyncio.to_thread(reader.verified_trade_credential, profile)
                    if lifecycle.stopping():
                        return
                    try:
                        native = runtime_factory(
                            profile,
                            BybitCredentialMaterial(material.api_key, material.api_secret.decode("ascii")),
                            symbols,
                        )
                    finally:
                        lifecycle.restore_loop()
                await _observe(
                    session,
                    stream,
                    lifecycle,
                    capability_path,
                    port,
                    interval,
                    publish,
                    telemetry,
                    ledger=ledger,
                    cancels=cancels,
                    reader=reader,
                    native=native,
                    execution=execution,
                    receipt=receipt,
                    symbols=symbols,
                )

            await supervise_owner(attempt, publish, native=bool(symbols), restart_limit=1, environment="demo")


async def _observe(
    session: BybitAccountSession,
    stream: BybitPrivateStream,
    lifecycle: OwnerLifecycle,
    capability_path: Path,
    port: int,
    interval: float,
    publish: Callable[[dict[str, object]], None],
    telemetry: RuntimeTelemetry | None,
    *,
    ledger: CommandLedger,
    cancels: NativeCancelStore,
    reader: BybitDemoReconciliationReader,
    native: NativeBybitRuntime | None,
    execution: _DemoExecution | None,
    receipt: OperatorReceipt | None,
    symbols: tuple[str, ...],
) -> None:
    latency_ms: float | None = None
    failed = False
    stop_reason = "demo_observer_stopped"
    authority = f"{LOOPBACK_HOST}:{port}"
    principal = Capability(secrets.token_urlsafe(48).encode("ascii"), session.session_id, frozenset({"observe"}))
    broker = LocalCapabilityBroker(capability_path, principal, f"http://{authority}", environment="demo")

    def observation() -> tuple[DemoOwnerStatus, ReconciliationRecord | None]:
        session.require_owner()
        account, snapshot = session.observation()
        private = stream.health()
        fresh = fresh_reconciliation(snapshot, account.generation)
        status = DemoOwnerStatus(
            session_id=account.session_id,
            generation=account.generation,
            reconciliation_revision=account.reconciliation_revision,
            ready=not lifecycle.stopping()
            and not failed
            and current_private_stream(private, account.generation)
            and fresh,
            private_stream_healthy=private.healthy and account.generation == private.generation,
            queued_events=private.queued_events,
            reconnects=private.reconnects,
            reconciliation_complete=None if snapshot is None else snapshot.complete,
            reconciliation_failed=failed,
            reconciliation_latency_ms=latency_ms,
        )
        return status, snapshot

    def book() -> DemoTradingBook:
        status, snapshot = observation()
        if not status.ready or snapshot is None:
            raise BybitSessionUnavailable("demo_book_unavailable")
        return demo_book(snapshot)

    app = create_demo_status_app(
        principal,
        authority,
        lambda: observation()[0],
        book,
        lambda request_id: ledger.native_request(
            session.session_id, session.account_ref, request_id, environment=Environment.DEMO
        ),
        cancels.receipt,
        read_events=session.trading_events,
    )
    if telemetry is not None:
        app.add_middleware(MeasureHttp, telemetry=telemetry)
    server = LoopbackCapabilityServer(app, port, (broker,), label="demo_status")
    try:
        await asyncio.to_thread(session.require_owner)
        await stream.start()
        if native is not None:
            if native.environment is not Environment.DEMO:
                raise ValueError("Demo native runtime environment mismatch")
            await asyncio.to_thread(session.require_owner)
            native.start()
        await server.open()
        while not lifecycle.stopping():
            server.require_running()
            await asyncio.to_thread(session.require_owner)
            current = None
            if stream.health().healthy:
                started = monotonic()
                try:
                    current = await stream.reconcile()
                    failed = False
                except BybitSessionUnavailable:
                    failed = True
                latency_ms = round((monotonic() - started) * 1_000, 2)
            facts = observation()[0].model_dump(exclude={"session_id"})
            if native is not None:
                health = native.health()
                if health.state == "failed":
                    raise RecoverableNativeFailure("demo_native_transport_unavailable")
                if execution is not None and receipt is None and not lifecycle.stopping():
                    receipt = await execution.attempt(
                        current, stream, native, reader, symbols, stopping=lifecycle.stopping
                    )
                facts.update(
                    {
                        "native_state": health.state,
                        "native_market_queue": health.market_queue,
                        "native_execution_event_queue": health.execution_event_queue,
                        "native_acceptance_latency_ms": health.acceptance_latency_ms,
                    }
                )
            if execution is not None:
                facts[f"{execution.status_field}_outcome"] = None if receipt is None else receipt.outcome
                facts[f"{execution.status_field}_reasons"] = () if receipt is None else receipt.reasons
            publish(facts)
            await lifecycle.wait(interval)
    except OwnerUnavailable:
        stop_reason = "demo_database_ownership_lost"
        publish({"environment": "demo", "state": "ownership_lost", "protected": True})
        raise
    finally:
        try:
            await server.close()
        finally:
            try:
                await stream.close()
            finally:
                try:
                    if native is not None:
                        await native.close()
                finally:
                    await asyncio.to_thread(session.protect, stop_reason)


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: ReadTransport | None = None,
    connector: Connector | None = None,
    lock_directory: Path | None = None,
    runtime_factory: DemoRuntimeFactory = create_demo_runtime,
) -> None:
    parser = argparse.ArgumentParser(description="Run the protected Bybit Demo reconciliation owner")
    database = parser.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service")
    parser.add_argument("--session", required=True)
    parser.add_argument("--profile-ref", required=True)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--expected-uid", required=True)
    parser.add_argument("--expected-parent-uid")
    parser.add_argument("--credentials-fd", type=int, required=True)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-order-fd", type=int, help="private launcher approval for one IOC limit order")
    actions.add_argument("--approved-cancel-fd", type=int, help="private launcher approval to cancel one managed order")
    actions.add_argument("--approved-exit-fd", type=int, help="private launcher approval for one position exit")
    parser.add_argument("--native-symbol")
    parser.add_argument("--status-capability-socket", type=Path, required=True)
    parser.add_argument("--status-port", type=int, default=8769)
    parser.add_argument("--reconcile-interval", type=float, default=5)
    add_telemetry_argument(parser)
    args = parser.parse_args(argv)
    target: Path | str = args.database if args.database is not None else args.postgres_service
    action = next(
        (fd for fd in (args.approved_order_fd, args.approved_cancel_fd, args.approved_exit_fd) if fd is not None), None
    )
    output = sanitized_native_output() if action is not None else nullcontext((sys.stdout, sys.stderr))
    with (
        output as (status, errors),
        runtime_telemetry(
            args.telemetry_port, "demo_owner", diagnostics=errors, order_scope=(target, args.session)
        ) as telemetry,
    ):
        try:
            endpoint = BybitRestEndpoint.DEMO
            profile = ProfileBinding(
                args.profile_ref, args.expected_uid, args.expected_parent_uid, "demo", "linear", endpoint.value
            )
            credential = read_profile_credential(args.credentials_fd, profile.profile_ref, environment="demo")
            order = None
            cancel = None
            position_exit = None
            if (action is None) != (args.native_symbol is None) or action == args.credentials_fd:
                raise ValueError("Demo native action requires its own pipe and instrument")
            if args.approved_order_fd is not None:
                order = OperatorOrder.parse(
                    read_private_frame(args.approved_order_fd, 16384),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=(args.native_symbol,),
                    environment="demo",
                )
            elif args.approved_cancel_fd is not None:
                cancel = OperatorCancel.parse(
                    read_private_frame(args.approved_cancel_fd, 4096),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    environment="demo",
                )
            elif args.approved_exit_fd is not None:
                position_exit = OperatorExit.parse(
                    read_private_frame(args.approved_exit_fd, 4096),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=(args.native_symbol,),
                    environment="demo",
                )
            source = UrllibReadTransport(endpoint=endpoint) if transport is None else transport
            reader = BybitDemoReconciliationReader(
                credential,
                source if telemetry is None else MeasureVenueReads(source, telemetry),
                demo_fee_ceiling=None if order is None else order.demo_fee_ceiling,
            )
            asyncio.run(
                serve_demo(
                    target,
                    profile,
                    args.session,
                    args.account_ref,
                    reader,
                    args.status_capability_socket,
                    args.status_port,
                    interval=args.reconcile_interval,
                    publish=owner_publisher(status, telemetry),
                    telemetry=telemetry,
                    connector=connector,
                    lock_directory=lock_directory,
                    order=order,
                    cancel=cancel,
                    cancel_symbol=None if cancel is None else args.native_symbol,
                    position_exit=position_exit,
                    runtime_factory=runtime_factory,
                )
            )
        except Exception:  # noqa: BLE001 - secure CLI boundary, including credential/transport errors
            print("Demo reconciliation worker failed", file=errors, flush=True)
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
