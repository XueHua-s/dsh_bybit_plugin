"""Own continuous reconciliation of one protected Mainnet Bybit account."""

import asyncio
import fcntl
import json
import resource
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from functools import partial
from hashlib import sha256
from pathlib import Path
from time import monotonic, process_time, time_ns

from quant_data.commands import identifier
from quant_data.mainnet_authorization_evidence import MAINNET_EVIDENCE_MAX_AGE_NS
from quant_data.mainnet_emergency import MainnetEmergencyStore
from quant_data.mainnet_exit_observation import MainnetExitProgress, latest_position_exit
from quant_data.mainnet_strategy_store import MainnetStrategyStore
from quant_data.migrations import revision_is_at_least
from quant_data.postgres_owner import OwnerUnavailable, PostgresOwner
from quant_data.reconciliation_contracts import (
    AccountSessionRecord,
    ReconciliationEnvironment,
    ReconciliationEvidence,
    ReconciliationRecord,
)
from quant_data.reconciliation_events import NativeEventEvidence
from quant_execution.bybit_http_provider import BybitReconciliationReader
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from quant_execution.bybit_read_transport import ReadTransport, UrllibReadTransport
from sqlalchemy.orm import Session, sessionmaker

from .bybit_database import open_bybit_database
from .bybit_mainnet_bootstrap import add_mainnet_owner_arguments, mainnet_arguments, mainnet_inputs
from .bybit_mainnet_control import MainnetControlState, MainnetOwnerControl, MainnetRuntimeFactory
from .bybit_mainnet_execution import build_verified_mainnet_runtime
from .bybit_mainnet_policy import NS_PER_MS, MainnetControlPolicy, validate_owner_policy
from .bybit_mainnet_status import (
    MainnetEmergencyStatus,
    MainnetObservationBinding,
    MainnetOwnerStatus,
    MainnetPositionExitStatus,
    MainnetStatusServer,
    MainnetStrategyActivityStatus,
)
from .bybit_owner_supervisor import OwnerLifecycle
from .bybit_private_frame import read_private_frame
from .bybit_private_stream import BybitPrivateStream, PrivateStreamHealth
from .bybit_session import BybitAccountSession, BybitSessionUnavailable
from .local_database_lock import open_bybit_account_lock
from .market_data import Connector
from .native_process_output import sanitized_native_output, threaded_status_output
from .native_risk_observation import NativeRiskObservation, native_risk_view
from .operator_telemetry import runtime_telemetry
from .telemetry_adapters import MeasureVenueReads, owner_publisher
from .trading_observation import MainnetTradingBook, mainnet_book
from .venue_history import HistoryRead, OwnerVenueHistory

# Mainnet proposal recovery and status require the current strategy ledger.
_SCHEMA_REVISION = "0035_mainnet_proposal_timing"


class _MainnetAccountSession(BybitAccountSession):
    def __init__(
        self,
        sessions: sessionmaker[Session],
        profile: ProfileBinding,
        session_id: str,
        account_ref: str,
        symbols: tuple[str, ...],
        ownership: PostgresOwner | None = None,
    ) -> None:
        scope = json.dumps({"profile": asdict(profile), "symbols": symbols}, sort_keys=True, separators=(",", ":"))
        super().__init__(
            sessions,
            session_id=session_id,
            account_ref=account_ref,
            binding=profile,
            config_fingerprint=sha256(scope.encode()).hexdigest(),
            environment=ReconciliationEnvironment.MAINNET,
            ownership=ownership,
        )
        self._symbols = frozenset(symbols)

    def collect_reconciliation(
        self,
        provider: BybitReconciliationReader,
        *,
        private_stream_healthy: bool,
        private_events: tuple[NativeEventEvidence, ...] = (),
        now_ns: int | None = None,
    ) -> ReconciliationEvidence:
        evidence = super().collect_reconciliation(
            provider, private_stream_healthy=private_stream_healthy, private_events=private_events, now_ns=now_ns
        )
        if evidence.complete and self._scope_unavailable(evidence):
            return replace(evidence, complete=False, protected_reason="mainnet_instrument_scope_changed")
        return evidence

    def _scope_unavailable(self, evidence: ReconciliationEvidence) -> bool:
        return any(
            not isinstance(rows, (tuple, list))
            or any(not isinstance(row, dict) or row.get("symbol") not in self._symbols for row in rows)
            for rows in (evidence.positions, evidence.orders)
        )


async def serve_mainnet(
    database: Path | str,
    profile: ProfileBinding,
    session_id: str,
    account_ref: str,
    symbols: tuple[str, ...],
    reader: BybitMainnetReconciliationReader,
    *,
    interval: float,
    publish: Callable[[dict[str, object]], None],
    connector: Connector | None = None,
    proxy_url: str | None = None,
    lock_directory: Path | None = None,
    observation: MainnetObservationBinding | None = None,
    policy: MainnetControlPolicy | None = None,
    manual_symbols: tuple[str, ...] | None = None,
    runtime_factory: MainnetRuntimeFactory | None = None,
) -> None:
    """Own a migrated Mainnet account with default protection and explicit local authorization."""
    identifier(session_id, "session")
    identifier(account_ref, "account")
    if not 0 < interval <= 10:
        raise ValueError("invalid Mainnet reconciliation interval")
    validate_owner_policy(account_ref, symbols, observation, policy, manual_symbols)
    if isinstance(database, Path) and (database.is_symlink() or not database.is_file()):
        raise ValueError("existing Mainnet operator database required")
    locks = Path.home().resolve(strict=True) / ".bybit-quant-mainnet" if lock_directory is None else lock_directory
    executor = ThreadPoolExecutor(thread_name_prefix="bybit-mainnet-owner")
    lifecycle = OwnerLifecycle(executor)
    try:
        lifecycle.restore_loop()
        with open_bybit_account_lock(locks, profile.expected_uid) as identity_lock:
            fcntl.flock(identity_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with open_bybit_database(database, exclusive="mainnet") as storage:
                with storage.engine.connect() as connection:
                    if not revision_is_at_least(connection, _SCHEMA_REVISION):
                        raise ValueError("current Mainnet account schema required")
                preflight = await asyncio.to_thread(reader.preflight, profile, symbols)
                if lifecycle.stopping():
                    return
                if not preflight.verified_for_protection:
                    raise BybitSessionUnavailable("mainnet_preflight_denied")
                sessions = sessionmaker(storage.engine)
                session = _MainnetAccountSession(sessions, profile, session_id, account_ref, symbols, storage.ownership)
                await asyncio.to_thread(session.open)
                stream = BybitPrivateStream(session, reader, connector=connector, proxy_url=proxy_url)
                emergency = MainnetEmergencyStore(sessions, session_id, account_ref)
                history = OwnerVenueHistory(reader, profile, session_id, "mainnet") if observation is not None else None
                controller = (
                    None
                    if policy is None
                    else MainnetOwnerControl(
                        sessions,
                        session,
                        reader,
                        stream,
                        policy,
                        lifecycle,
                        runtime_factory or partial(build_verified_mainnet_runtime, proxy_url=proxy_url),
                        emergency,
                    )
                )
                await _observe(
                    session,
                    stream,
                    lifecycle,
                    interval,
                    publish,
                    observation,
                    controller,
                    emergency,
                    MainnetStrategyStore(sessions, session_id, account_ref),
                    lambda: latest_position_exit(sessions, session_id, account_ref),
                    policy,
                    read_venue_history=None if history is None else history.read,
                )
    finally:
        lifecycle.release_signals()
        executor.shutdown(wait=False, cancel_futures=True)


async def _observe(
    session: _MainnetAccountSession,
    stream: BybitPrivateStream,
    lifecycle: OwnerLifecycle,
    interval: float,
    publish: Callable[[dict[str, object]], None],
    observation: MainnetObservationBinding | None,
    controller: MainnetOwnerControl | None,
    emergency: MainnetEmergencyStore,
    strategies: MainnetStrategyStore,
    read_exit: Callable[[], MainnetExitProgress | None],
    policy: MainnetControlPolicy | None = None,
    *,
    read_venue_history: HistoryRead | None = None,
) -> None:
    sample_time, sample_cpu = monotonic(), process_time()
    evidence: ReconciliationRecord | None = None
    latency: float | None = None
    failed = False
    cpu_percent = 0.0
    stop_reason = "mainnet_observer_stopped"

    def read_status(include_strategy_activity: bool = False) -> MainnetOwnerStatus:
        session.require_owner()
        account, snapshot = session.observation()
        control = (
            MainnetControlState("disabled", emergency=emergency.progress())
            if controller is None
            else controller.state()
        )
        status = _status(
            account,
            stream.health(),
            snapshot,
            control=control,
            position_exit=read_exit(),
            latency=latency,
            failed=failed,
            cpu_percent=cpu_percent,
        )
        if include_strategy_activity:
            status.strategy_activity = MainnetStrategyActivityStatus.from_activity(
                strategies.activity(status.generation)
            )
        return status

    def read_book() -> MainnetTradingBook:
        account, snapshot = session.observation()
        if snapshot is None or not _fresh_reconciliation(snapshot, account, stream.health()):
            raise BybitSessionUnavailable("mainnet_book_unavailable")
        status = read_status()
        fills = session.recent_fills(snapshot) if snapshot.complete else None
        return mainnet_book(snapshot, fills, protected=status.protected)

    def read_risk() -> NativeRiskObservation:
        account, snapshot = session.observation()
        fresh = _fresh_reconciliation(snapshot, account, stream.health())
        status = read_status()
        return native_risk_view(
            session,
            account,
            snapshot if fresh else None,
            protected=status.protected,
            policy=None if policy is None else policy.risk,
            max_exposure=None if policy is None else policy.limits.max_total_notional_usdt,
        )

    server = (
        None
        if observation is None
        else MainnetStatusServer(
            observation,
            session.session_id,
            read_status,
            read_book,
            account_ref=session.account_ref,
            operations=controller,
            read_risk=read_risk,
            read_venue_history=read_venue_history,
            read_events=session.trading_events,
        )
    )
    try:
        await stream.start()
        if server is not None:
            await server.open()
        while not lifecycle.stopping():
            await asyncio.to_thread(session.require_owner)
            if server is not None:
                server.require_running()
            if controller is not None:
                await controller.advance_strategy(evidence)
            health = stream.health()
            if health.reason == "private_generation_fence_failed":
                raise BybitSessionUnavailable("mainnet_generation_fence_failed")
            observed = None
            elapsed_ms = None
            reconcile_failed = False
            if health.healthy:
                started = monotonic()
                try:
                    observed = await stream.reconcile()
                except BybitSessionUnavailable:
                    reconcile_failed = True
                elapsed_ms = round((monotonic() - started) * 1000, 2)
            evidence, latency, failed = observed, elapsed_ms, reconcile_failed
            if controller is not None:
                await controller.advance(evidence)
            now, cpu = monotonic(), process_time()
            elapsed = now - sample_time
            cpu_percent = round(100 * (cpu - sample_cpu) / elapsed, 2) if elapsed > 0 else 0.0
            publish(read_status(include_strategy_activity=True).model_dump())
            sample_time, sample_cpu = now, cpu
            await lifecycle.wait(interval)
    except OwnerUnavailable:
        stop_reason = "mainnet_database_ownership_lost"
        publish(
            {"environment": "mainnet", "state": "ownership_lost", "protected": True, "order_submission_allowed": False}
        )
        raise
    finally:
        try:
            if server is not None:
                await server.close()
        finally:
            try:
                if controller is not None:
                    await controller.close()
            finally:
                try:
                    await stream.close()
                finally:
                    await asyncio.to_thread(session.protect, stop_reason)
    publish({"environment": "mainnet", "state": "stopped", "protected": True, "order_submission_allowed": False})


def _fresh_reconciliation(
    evidence: ReconciliationRecord | None, account: AccountSessionRecord, health: PrivateStreamHealth
) -> bool:
    return (
        evidence is not None
        and health.healthy
        and health.queued_events == 0
        and health.generation == account.generation == evidence.generation
        and account.reconciliation_revision == evidence.revision
        and 0 <= time_ns() - evidence.observed_at_ns <= MAINNET_EVIDENCE_MAX_AGE_NS
    )


def _status(
    account: AccountSessionRecord,
    health: PrivateStreamHealth,
    evidence: ReconciliationRecord | None,
    *,
    control: MainnetControlState,
    position_exit: MainnetExitProgress | None,
    latency: float | None,
    failed: bool,
    cpu_percent: float,
) -> MainnetOwnerStatus:
    current = not failed and _fresh_reconciliation(evidence, account, health)
    age_ms = None
    if evidence is not None and (evidence.generation, evidence.revision) == (
        account.generation,
        account.reconciliation_revision,
    ):
        age_ns = time_ns() - evidence.observed_at_ns
        if age_ns >= 0:
            age_ms = age_ns / NS_PER_MS
    usage = resource.getrusage(resource.RUSAGE_SELF)
    complete = bool(current and evidence is not None and evidence.complete)
    allowed = control.active and complete
    return MainnetOwnerStatus(
        protected=not allowed,
        order_submission_allowed=allowed,
        native_state=control.native_state,
        authorized_until_ms=None if control.expires_at_ns is None else control.expires_at_ns // NS_PER_MS,
        native_market_queue=control.market_queue,
        native_execution_event_queue=control.execution_event_queue,
        native_acceptance_latency_ms=control.acceptance_latency_ms,
        emergency=None if control.emergency is None else MainnetEmergencyStatus(**asdict(control.emergency)),
        position_exit=None
        if position_exit is None
        else MainnetPositionExitStatus(
            sequence=position_exit.sequence,
            request_id=position_exit.request_id,
            symbol=position_exit.symbol,
            expires_at_ms=position_exit.expires_at_ns // NS_PER_MS,
            command_state=position_exit.command_state,
            filled_quantity=position_exit.filled_quantity,
        ),
        session_id=account.session_id,
        generation=account.generation,
        reconciliation_revision=account.reconciliation_revision,
        reconciliation_fresh=current,
        reconciliation_complete=complete,
        reconciliation_failed=failed,
        reconciliation_latency_ms=latency,
        reconciliation_age_ms=age_ms,
        reconciliation_reason=evidence.protected_reason if current and evidence is not None else None,
        private_stream_healthy=health.healthy,
        private_stream_reason=health.reason,
        queued_events=health.queued_events,
        reconnects=health.reconnects,
        process_cpu_percent=cpu_percent,
        process_peak_rss_bytes=usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024),
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: ReadTransport | None = None,
    connector: Connector | None = None,
    lock_directory: Path | None = None,
    runtime_factory: MainnetRuntimeFactory | None = None,
) -> None:
    parser = mainnet_arguments(__doc__)
    add_mainnet_owner_arguments(parser)
    parser.add_argument("--control-policy-fd", type=int, help="inherited Mainnet operator policy pipe")
    args = parser.parse_args(argv)
    target: Path | str = args.database if args.database is not None else args.postgres_service

    try:
        if args.status_capability_socket is None and any(
            value is not None
            for value in (
                args.status_port,
                args.control_capability_socket,
                args.order_capability_socket,
                args.proposal_capability_socket,
            )
        ):
            raise ValueError("Mainnet status requires a private capability socket")
        if args.control_policy_fd == args.credentials_fd:
            raise ValueError("Mainnet credentials and authorization require distinct pipes")
        observation = (
            None
            if args.status_capability_socket is None
            else MainnetObservationBinding(
                args.status_capability_socket,
                8768 if args.status_port is None else args.status_port,
                args.control_capability_socket,
                args.order_capability_socket,
                args.proposal_capability_socket,
            )
        )
        with (
            sanitized_native_output() as (output, errors),
            threaded_status_output(output) as write_status,
            runtime_telemetry(
                args.telemetry_port, "mainnet_owner", diagnostics=errors, order_scope=(target, args.session)
            ) as telemetry,
        ):
            if telemetry is not None:
                transport = MeasureVenueReads(
                    transport or UrllibReadTransport(endpoint=BybitRestEndpoint.MAINNET, proxy_url=args.proxy_url),
                    telemetry,
                )
            profile, reader, symbols = mainnet_inputs(args, transport, None)
            manual_symbols = None if args.manual_approval_symbol is None else tuple(args.manual_approval_symbol)
            policy = (
                None
                if args.control_policy_fd is None
                else MainnetControlPolicy.parse(
                    read_private_frame(args.control_policy_fd, 16_384),
                    session_id=args.session,
                    profile_ref=profile.profile_ref,
                    account_ref=args.account_ref,
                    symbols=symbols if manual_symbols is None else manual_symbols,
                )
            )
            asyncio.run(
                serve_mainnet(
                    target,
                    profile,
                    args.session,
                    args.account_ref,
                    symbols,
                    reader,
                    interval=args.reconcile_interval,
                    publish=owner_publisher(write_status, telemetry),
                    connector=connector,
                    proxy_url=args.proxy_url,
                    lock_directory=lock_directory,
                    observation=observation,
                    policy=policy,
                    manual_symbols=manual_symbols,
                    runtime_factory=runtime_factory,
                )
            )
    except Exception:  # noqa: BLE001 - the operator receives no wire, identity or credential details
        print("Mainnet reconciliation worker failed", file=sys.stderr, flush=True)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
