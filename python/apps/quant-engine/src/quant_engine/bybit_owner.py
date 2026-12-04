"""Independent Testnet account reconciliation and optional native connection."""

from __future__ import annotations

import asyncio
import resource
import sys
from collections.abc import Callable
from pathlib import Path
from time import monotonic, process_time, time_ns
from typing import Protocol

from quant_data.ledger import CommandLedger
from quant_data.migrations import revision_is_at_least
from quant_data.model_evidence_store import ModelEvidenceStore
from quant_data.native_cancel import NativeCancelStore
from quant_data.native_entry_control import NativeEntryControl
from quant_data.native_protection import NATIVE_PROTECTION_REVISION
from quant_data.native_strategy_activation import STRATEGY_ACTIVATION_REVISION, StrategyActivationStore
from quant_data.native_strategy_selection import STRATEGY_SELECTION_REVISION
from quant_data.native_strategy_store import NativeStrategyStore
from quant_data.postgres_owner import OwnerUnavailable
from quant_data.research_ledger import RESEARCH_REVISION, ResearchLedger, ResearchScope
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_http_provider import BybitReadOnlyProvider
from quant_execution.bybit_native_node import create_native_runtime
from quant_execution.bybit_preflight import ProviderUnavailable
from sqlalchemy.orm import sessionmaker

from .bybit_database import POSTGRES_TESTNET_REVISION, open_bybit_database, open_read_only_research
from .bybit_entry_gate import BybitEntryGate
from .bybit_operator_cancel import CancelRuntime, OperatorCancel, OperatorCancelExecution
from .bybit_operator_exit import OperatorExit, OperatorExitExecution
from .bybit_operator_frame import OperatorReceipt
from .bybit_operator_order import OperatorOrder, OperatorOrderExecution
from .bybit_owner_supervisor import (
    DEFAULT_NATIVE_RESTARTS,
    MAX_NATIVE_RESTARTS,
    OwnerLifecycle,
    RecoverableNativeFailure,
    supervise_owner,
)
from .bybit_private_stream import BybitPrivateStream
from .bybit_profiles import TrustedBybitProfile
from .bybit_session import BybitSession, BybitSessionUnavailable
from .bybit_status_server import TestnetStatusBinding, TestnetStatusServer
from .bybit_stop_drain import BybitStopDrain
from .bybit_strategy_activation import TestnetStrategyActivation
from .bybit_strategy_execution import StrategyRuntime, TestnetStrategyExecution, TestnetStrategyRequests
from .bybit_strategy_grant import StrategyGrant
from .bybit_strategy_plan import TestnetStrategyPlanner
from .bybit_strategy_policy import TestnetStrategyPolicy
from .bybit_strategy_status import current_private_stream, fresh_reconciliation
from .venue_history import OwnerVenueHistory

StreamFactory = Callable[[BybitSession, BybitReadOnlyProvider], BybitPrivateStream]


class NativeRuntime(StrategyRuntime, CancelRuntime, Protocol):
    def start(self) -> None: ...

    async def close(self) -> None: ...


NativeFactory = Callable[[BybitAccountBinding, BybitCredentialMaterial, tuple[str, ...]], NativeRuntime]
StatusFactory = Callable[[NativeRuntime | None], TestnetStatusServer]


async def serve(
    database: Path | str,
    profile: TrustedBybitProfile,
    session_id: str,
    account_ref: str,
    provider: BybitReadOnlyProvider,
    *,
    publish: Callable[[dict[str, object]], None],
    interval: float = 5,
    stream_factory: StreamFactory = BybitPrivateStream,
    native_symbols: tuple[str, ...] = (),
    native_factory: NativeFactory = create_native_runtime,
    operator_order: OperatorOrder | None = None,
    operator_cancel: OperatorCancel | None = None,
    operator_exit: OperatorExit | None = None,
    status_binding: TestnetStatusBinding | None = None,
    strategy_policy: TestnetStrategyPolicy | None = None,
    strategy_grant: StrategyGrant | None = None,
    strategy_feedback_database: Path | str | None = None,
    native_restart_limit: int = DEFAULT_NATIVE_RESTARTS,
) -> None:
    """Run until a process signal; database access requires exclusive native ownership."""
    if not 0 < interval <= 10:
        raise ValueError("invalid reconciliation interval")
    if type(native_restart_limit) is not int or not 0 <= native_restart_limit <= MAX_NATIVE_RESTARTS:
        raise ValueError("invalid native restart limit")
    if strategy_policy is not None and (
        status_binding is None or not set(strategy_policy.symbols) <= set(native_symbols)
    ):
        raise ValueError("strategy policy requires native observation scope")
    action_count = sum(action is not None for action in (operator_order, operator_cancel, operator_exit))
    if action_count > 1 or (action_count and not native_symbols):
        raise ValueError("operator action requires its own native launch")
    if strategy_grant is not None and (
        action_count
        or strategy_policy is None
        or status_binding is None
        or status_binding.proposal_socket_path is None
        or strategy_grant.risk_policy.account_id != account_ref
        or strategy_grant.risk_policy.environment != "testnet"
        or not set(strategy_grant.symbols) <= set(strategy_policy.symbols)
    ):
        raise ValueError("strategy grant requires its own scoped native launch")
    if operator_exit is not None and (
        operator_exit.command.account_ref != account_ref
        or operator_exit.command.symbol not in native_symbols
        or operator_exit.command.exit_mode is None
    ):
        raise ValueError("operator exit scope invalid")
    if operator_order is not None and (
        operator_order.command.symbol not in native_symbols
        or operator_order.command.account_ref != account_ref
        or operator_order.policy.account_id != account_ref
        or operator_order.policy.environment != "testnet"
        or not operator_order.command.immediate_or_cancel
        or operator_order.command.reduce_only
    ):
        raise ValueError("operator order scope invalid")
    use_feedback = strategy_grant is not None and bool(strategy_grant.adjustments)
    if strategy_feedback_database is not None and not use_feedback:
        raise ValueError("strategy feedback requires an adjustment grant")
    with (
        open_bybit_database(database, exclusive="testnet") as storage,
        open_read_only_research((strategy_feedback_database or database) if use_feedback else None) as feedback,
    ):
        engine = storage.engine
        with engine.connect() as connection:
            if storage.ownership is not None and not revision_is_at_least(connection, POSTGRES_TESTNET_REVISION):
                raise ValueError("migrated PostgreSQL Testnet account scope required")
            if not revision_is_at_least(connection, "0007_native_execution_state"):
                raise ValueError("native Testnet schema required")
            if not revision_is_at_least(connection, NATIVE_PROTECTION_REVISION):
                raise ValueError("native protection history migration required")
            strategy_schema = revision_is_at_least(connection, "0008_native_strategy_requests")
            activation_schema = revision_is_at_least(connection, STRATEGY_ACTIVATION_REVISION)
            selection_schema = revision_is_at_least(connection, STRATEGY_SELECTION_REVISION)
            if strategy_grant is not None and not selection_schema:
                raise ValueError("native Testnet strategy selection migration required")
            reversal_schema = revision_is_at_least(connection, "0009_strategy_reversals")
            if strategy_grant is not None and strategy_grant.position_actions == "reverse" and not reversal_schema:
                raise ValueError("native strategy reversals schema required")
            if strategy_grant is not None and not revision_is_at_least(connection, RESEARCH_REVISION):
                raise ValueError("native strategy approval schema required")
        sessions = sessionmaker(engine)
        research_scope = ResearchScope(session_id, account_ref, profile.profile_ref)
        research_ledger = ResearchLedger(sessions)
        policy_at_ms = time_ns() // 1_000_000
        if strategy_policy is not None and (strategy_grant is not None or strategy_policy.has_candidates):
            strategy_policy.require_execution_approvals(
                research_ledger,
                research_scope,
                () if strategy_grant is None else strategy_grant.symbols,
                policy_at_ms,
            )
        adjustments = (
            strategy_policy.bind_adjustments(
                strategy_grant.adjustments,
                research_ledger,
                research_scope,
                ModelEvidenceStore(sessionmaker(feedback)),
                policy_at_ms,
            )
            if feedback is not None and strategy_policy is not None and strategy_grant is not None
            else None
        )
        session = BybitSession(
            sessions,
            session_id=session_id,
            account_ref=account_ref,
            profile=profile,
            config_fingerprint=profile.ledger_fingerprint(),
            ownership=storage.ownership,
        )
        session.open()
        history = (
            OwnerVenueHistory(provider, session.binding(), session_id, "testnet")
            if status_binding is not None
            else None
        )
        ledger = CommandLedger(sessions)
        cancel_store = NativeCancelStore(sessions, session_id)
        entry_gate = BybitEntryGate(storage.gate, NativeEntryControl(sessions, session_id, account_ref))
        execution: OperatorOrderExecution | OperatorCancelExecution | OperatorExitExecution | None = None
        if operator_order is not None:
            execution = OperatorOrderExecution(operator_order, session, ledger, entry_gate, entry_gate.control.state())
        elif operator_cancel is not None:
            execution = OperatorCancelExecution(operator_cancel, session, cancel_store)
        elif operator_exit is not None:
            execution = OperatorExitExecution(operator_exit, session, ledger)
        requests = (
            TestnetStrategyRequests(
                session,
                ledger,
                NativeStrategyStore(
                    sessions, session_id, reversals=reversal_schema, selection_history=selection_schema
                ),
            )
            if status_binding is not None and strategy_schema
            else None
        )

        async def attempt(lifecycle: OwnerLifecycle, restarts: int) -> None:
            stream = stream_factory(session, provider)
            drain = BybitStopDrain(entry_gate, session, cancel_store)
            status_factory: StatusFactory | None = None
            if status_binding is not None:
                binding = status_binding

                def observe(native: NativeRuntime | None) -> TestnetStatusServer:
                    active_grant = strategy_grant if restarts == 0 else None
                    activation = (
                        TestnetStrategyActivation(
                            session,
                            entry_gate,
                            strategy_policy,
                            active_grant,
                            StrategyActivationStore(sessions, session_id),
                            research_ledger,
                            research_scope,
                        )
                        if activation_schema
                        and binding.control_socket_path is not None
                        and active_grant is not None
                        and strategy_policy is not None
                        and native is not None
                        else None
                    )
                    planner = (
                        None
                        if native is None or strategy_policy is None
                        else TestnetStrategyPlanner(
                            strategy_policy,
                            provider,
                            native,
                            focus=None if activation is None else activation.focus,
                            selected=None if requests is None else requests.store.selections,
                            adjustments=adjustments if active_grant is not None else None,
                        )
                    )
                    strategy = None
                    if (
                        active_grant is not None
                        and strategy_policy is not None
                        and planner is not None
                        and requests is not None
                        and native is not None
                    ):
                        strategy = TestnetStrategyExecution(
                            active_grant,
                            strategy_policy,
                            planner,
                            session,
                            ledger,
                            requests,
                            entry_gate,
                            native,
                            provider,
                            stream,
                            native_symbols,
                        )
                    return TestnetStatusServer(
                        binding,
                        session,
                        ledger,
                        entry_gate,
                        stream,
                        native,
                        lifecycle.stopping,
                        planner,
                        requests,
                        strategy,
                        activation=activation,
                        native_restart_count=restarts,
                        read_venue_history=None if history is None else history.read,
                        risk_policy=(
                            strategy_grant.risk_policy
                            if strategy_grant is not None
                            else operator_order.policy
                            if operator_order is not None
                            else None
                        ),
                    )

                status_factory = observe
            await _run_owner(
                session,
                ledger,
                stream,
                provider,
                publish,
                interval,
                native_symbols,
                native_factory,
                execution if restarts == 0 else None,
                drain,
                status_factory,
                lifecycle,
                restarts,
            )

        await supervise_owner(
            attempt,
            publish,
            native=bool(native_symbols),
            restart_limit=native_restart_limit if native_symbols else 0,
        )


async def _run_owner(
    session: BybitSession,
    ledger: CommandLedger,
    stream: BybitPrivateStream,
    provider: BybitReadOnlyProvider,
    publish: Callable[[dict[str, object]], None],
    interval: float,
    native_symbols: tuple[str, ...],
    native_factory: NativeFactory,
    execution: OperatorOrderExecution | OperatorCancelExecution | OperatorExitExecution | None,
    drain: BybitStopDrain,
    status_factory: StatusFactory | None,
    lifecycle: OwnerLifecycle,
    restarts: int,
) -> None:
    loop = asyncio.get_running_loop()
    background_fault = False

    def background_failure(_loop: asyncio.AbstractEventLoop, _context: object) -> None:
        nonlocal background_fault
        background_fault = True
        lifecycle.interrupt_attempt()

    previous_handler = loop.get_exception_handler()
    native: NativeRuntime | None = None
    status_server: TestnetStatusServer | None = None
    native_failure: str | None = None
    operator_receipt: OperatorReceipt | None = None
    if native_symbols:
        loop.set_exception_handler(background_failure)
    last: dict[str, object] | None = None
    try:
        session.require_owner()
        await stream.start()
        if native_symbols and not lifecycle.stopping():
            profile = session.profile
            try:
                credential = await asyncio.to_thread(provider.verified_stream_credential, session.binding())
            except ProviderUnavailable:
                native_failure = "native_identity_unverified"
                raise RuntimeError(native_failure) from None
            if not lifecycle.stopping():
                try:
                    native = native_factory(
                        BybitAccountBinding(profile.profile_ref, profile.expected_uid, profile.expected_parent_uid),
                        BybitCredentialMaterial(credential.api_key, credential.api_secret.decode("ascii")),
                        native_symbols,
                    )
                finally:
                    lifecycle.restore_loop()
                session.require_owner()
                native.start()
        if status_factory is not None and not lifecycle.stopping():
            status_server = status_factory(native)
            await status_server.open()
        sample_time, sample_cpu = monotonic(), process_time()
        while not lifecycle.stopping():
            session.require_owner()
            if status_server is not None:
                status_server.require_running()
            health = stream.health()
            result = None
            reconcile_failed = False
            reconciliation_ms = None
            if health.healthy:
                begin = monotonic()
                try:
                    result = await stream.reconcile()
                except BybitSessionUnavailable:
                    reconcile_failed = True
                reconciliation_ms = round((monotonic() - begin) * 1000, 2)
            if native is not None:
                await drain.step(result, stream, native, provider, native_symbols, stopping=lifecycle.stopping)
            if execution is not None and native is not None and operator_receipt is None and not lifecycle.stopping():
                operator_receipt = await execution.attempt(
                    result, stream, native, provider, native_symbols, stopping=lifecycle.stopping
                )
            if status_server is not None and not lifecycle.stopping():
                await status_server.advance()
            health = stream.health()
            account = session.status()
            if result is not None and result.revision != account.reconciliation_revision:
                result = session.latest_reconciliation()
            entry = drain.facts(native_symbols, result)
            node = None if native is None else native.health()
            ready = current_private_stream(health, account.generation) and fresh_reconciliation(
                result, account.generation
            )
            strategy_state = (
                "disabled"
                if status_server is None
                else status_server.strategy_readiness(entry, node is not None and node.state == "connected" and ready)
            )
            facts: dict[str, object] = {
                "environment": "testnet",
                "ready": ready,
                "protected": account.protected,
                "entry_control": entry,
                "strategy_runtime": strategy_state,
                "private_stream_healthy": health.healthy,
                "private_stream_reason": health.reason,
                "queued_events": health.queued_events,
                "reconnects": health.reconnects,
                "generation": account.generation,
                "reconciliation_revision": account.reconciliation_revision,
                "reconciliation_complete": None if result is None else result.complete,
                "reconciliation_failed": reconcile_failed,
                "reconciliation_latency_ms": reconciliation_ms,
                "equity_history_ready": None
                if result is None
                else (
                    result.complete and isinstance(result.wallet, dict) and "performance_checkpoint" in result.wallet
                ),
            }
            if execution is not None:
                facts[execution.status_field] = (
                    {"outcome": "awaiting_evidence"} if operator_receipt is None else operator_receipt.facts(ledger)
                )
            if node is not None:
                native_failure = node.reason
                now, cpu = monotonic(), process_time()
                usage = resource.getrusage(resource.RUSAGE_SELF)
                facts.update(
                    {
                        "native_node_state": node.state,
                        "native_node_reason": node.reason,
                        "native_restart_count": restarts,
                        "native_market_queue": node.market_queue,
                        "native_execution_event_queue": node.execution_event_queue,
                        "native_acceptance_latency_ms": node.acceptance_latency_ms,
                        "process_cpu_percent": round(100 * (cpu - sample_cpu) / (now - sample_time), 2),
                        "process_peak_rss_bytes": usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024),
                    }
                )
                sample_time, sample_cpu = now, cpu
            if facts != last:
                publish(facts)
                last = facts
            if native_failure is not None:
                break
            await lifecycle.wait(interval)
    except OwnerUnavailable:
        native_failure = "testnet_database_ownership_lost"
        publish({"environment": "testnet", "state": "ownership_lost", "protected": True})
        raise
    finally:
        reason = native_failure or ("native_background_failure" if background_fault else None)
        try:
            try:
                if status_server is not None:
                    await status_server.close()
            finally:
                await _shutdown(session, stream, native, native_enabled=bool(native_symbols), reason=reason)
        finally:
            loop.set_exception_handler(previous_handler)
    if reason is not None:
        raise RecoverableNativeFailure(reason)


async def _shutdown(
    session: BybitSession,
    stream: BybitPrivateStream,
    native: NativeRuntime | None,
    *,
    native_enabled: bool,
    reason: str | None,
) -> None:
    try:
        try:
            if native_enabled:
                await asyncio.to_thread(session.protect, reason or "testnet_native_stopping")
        finally:
            await stream.close()
    finally:
        try:
            if native is not None:
                await native.close()
        finally:
            stopped_reason = "testnet_native_stopped" if native_enabled else "testnet_observer_stopped"
            await asyncio.to_thread(session.protect, reason or stopped_reason)
