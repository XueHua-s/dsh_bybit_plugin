"""Own the loopback Testnet observation server on the native owner's event loop."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import time_ns
from typing import Protocol

from quant_data.ledger import CommandLedger
from quant_data.native_entry_control import NativeEntryControl
from quant_data.reconciliation_store import AccountSessionRecord, ReconciliationRecord
from quant_execution.bybit_native_node import NativeNodeHealth
from quant_risk.models import RiskPolicy

from .bybit_entry_gate import BybitEntryGate
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitSession
from .bybit_status_api import TestnetEntryReceipt, TestnetEntryRequest, TestnetStatus, create_testnet_status_app
from .bybit_stop_drain import StopDrainFacts
from .bybit_strategy_activation import (
    TestnetActivationReceipt,
    TestnetActivationRequest,
    TestnetActivationSet,
    TestnetStrategyActivation,
)
from .bybit_strategy_execution import (
    TestnetStrategyExecution,
    TestnetStrategyReceipt,
    TestnetStrategyRequestInput,
    TestnetStrategyRequests,
)
from .bybit_strategy_execution_evidence import TestnetStrategyExecutionEvidence, strategy_execution_evidence
from .bybit_strategy_history import TestnetStrategyHistory, observe_strategy_history
from .bybit_strategy_performance import strategy_performance
from .bybit_strategy_plan import StrategyPlanUnavailable, TestnetStrategyPlan, TestnetStrategyPlanner
from .bybit_strategy_status import current_private_stream, fresh_reconciliation
from .local_capability import LocalCapabilityBroker
from .local_http_server import LOOPBACK_HOST, LoopbackCapabilityServer
from .native_risk_observation import NativeRiskObservation, native_risk_view
from .paper_config import Capability
from .research_evaluation import TestnetSymbol
from .testnet_position_contract import TestnetStrategyPerformance
from .trading_observation import TradingBook, testnet_book
from .venue_history import HistoryRead


@dataclass(frozen=True)
class TestnetStatusBinding:
    socket_path: Path
    port: int
    proposal_socket_path: Path | None = None
    control_socket_path: Path | None = None

    def __post_init__(self) -> None:
        paths = tuple(path for path in (self.socket_path, self.proposal_socket_path, self.control_socket_path) if path)
        if type(self.port) is not int or not 1 <= self.port <= 65535 or len(set(paths)) != len(paths):
            raise ValueError("invalid Testnet status binding")


class _RuntimeHealth(Protocol):
    def health(self) -> NativeNodeHealth: ...


class TestnetStatusServer(LoopbackCapabilityServer):
    """Bind the fixed listener before publishing its private capability."""

    def __init__(
        self,
        binding: TestnetStatusBinding,
        session: BybitSession,
        ledger: CommandLedger,
        gate: BybitEntryGate,
        stream: BybitPrivateStream,
        native: _RuntimeHealth | None,
        stopping: Callable[[], bool],
        planner: TestnetStrategyPlanner | None = None,
        requests: TestnetStrategyRequests | None = None,
        execution: TestnetStrategyExecution | None = None,
        *,
        activation: TestnetStrategyActivation | None = None,
        native_restart_count: int = 0,
        risk_policy: RiskPolicy | None = None,
        read_venue_history: HistoryRead | None = None,
    ) -> None:
        control = gate.control
        principal = Capability(secrets.token_urlsafe(48).encode("ascii"), session.session_id, frozenset({"observe"}))
        authority = f"{LOOPBACK_HOST}:{binding.port}"
        observer = LocalCapabilityBroker(binding.socket_path, principal, f"http://{authority}", environment="testnet")
        brokers = (observer,)

        def private_control(path: Path | None) -> Capability | None:
            if path is None:
                return None
            capability = Capability(
                secrets.token_urlsafe(48).encode("ascii"), session.session_id, frozenset({"control"})
            )
            nonlocal brokers
            brokers += (LocalCapabilityBroker(path, capability, f"http://{authority}", environment="testnet"),)
            return capability

        submit_capability = private_control(binding.proposal_socket_path if execution is not None else None)
        control_capability = private_control(binding.control_socket_path)

        def change_entry(request: TestnetEntryRequest) -> TestnetEntryReceipt:
            with gate.serialized(wait_seconds=2) as window:
                receipt = window.control.change(request.action, request.request_id, time_ns())
            return TestnetEntryReceipt(
                session_id=session.session_id,
                request_id=request.request_id,
                action=request.action,
                applied_revision=receipt.applied_revision,
                entry_mode=receipt.state.mode,
                entry_revision=receipt.state.revision,
            )

        def observe() -> tuple[TestnetStatus, AccountSessionRecord, ReconciliationRecord | None]:
            account, snapshot = session.observation()
            status = _status(
                account,
                snapshot,
                control,
                stream,
                native,
                stopping=stopping(),
                strategy_symbols=() if planner is None else planner.symbols,
                native_restart_count=native_restart_count,
            )
            if execution is not None and status.scheduling_allowed and execution.open_for(status.entry_revision):
                status = status.model_copy(
                    update={
                        "strategy_grant_active": True,
                        "strategy_position_actions": execution.position_actions,
                    }
                )
            return status, account, snapshot

        def read() -> TestnetStatus:
            return observe()[0]

        def risk() -> NativeRiskObservation:
            status, account, snapshot = observe()
            fresh = status.reconciliation_fresh and status.private_stream_healthy
            return native_risk_view(
                session,
                account,
                snapshot if fresh else None,
                protected=status.protected or status.entry_mode != "open",
                policy=risk_policy,
            )

        def history() -> TestnetStrategyHistory:
            status = read()
            versions = execution.authorized_versions() if execution is not None and status.strategy_grant_active else ()
            return observe_strategy_history(
                requests,
                status.session_id,
                status.generation,
                status.entry_revision,
                status.strategy_grant_active,
                versions,
            )

        def observation_of_execution(request_id: str) -> TestnetStrategyExecutionEvidence | None:
            assert requests is not None
            return strategy_execution_evidence(requests.store, session.session_id, request_id)

        def performance(
            symbol: TestnetSymbol, start_ms: int, end_ms: int, opened_since_ms: int | None
        ) -> TestnetStrategyPerformance:
            assert requests is not None
            return strategy_performance(
                requests.store, session.session_id, symbol, start_ms, end_ms, opened_since_ms=opened_since_ms
            )

        def capture() -> tuple[int, ReconciliationRecord]:
            status, _, snapshot = observe()
            if not status.scheduling_allowed or status.managed_pending or snapshot is None:
                raise StrategyPlanUnavailable("strategy_plan_not_ready")
            return status.entry_revision, snapshot

        def read_book() -> TradingBook:
            status, _, snapshot = observe()
            if not status.reconciliation_fresh or not status.private_stream_healthy or snapshot is None:
                raise ValueError("testnet_book_not_reconciled")
            return testnet_book(
                snapshot, status.protected or status.entry_mode != "open", session.recent_fills(snapshot)
            )

        async def plan(symbols: tuple[str, ...]) -> TestnetStrategyPlan:
            assert planner is not None
            return await planner.plan(symbols, capture)

        def submit(request: TestnetStrategyRequestInput) -> TestnetStrategyReceipt:
            assert execution is not None
            return execution.enqueue(request, capture)

        def change_activation(request: TestnetActivationRequest) -> TestnetActivationReceipt:
            assert activation is not None
            return activation.change(request, capture)

        def active_strategies() -> TestnetActivationSet:
            status = read()
            active = [] if activation is None else activation.active(status.generation, status.entry_revision)
            return TestnetActivationSet(
                session_id=session.session_id,
                generation=status.generation,
                entry_revision=status.entry_revision,
                active=active,
            )

        async def advance() -> None:
            if execution is not None:
                await execution.advance(capture, stopping)

        self.advance = advance

        def strategy_readiness(entry: StopDrainFacts, dependencies_ready: bool) -> str:
            if planner is None:
                return "disabled"
            if execution is None:
                return "observe_only"
            if entry["frozen"]:
                return "entry_blocked"
            if not execution.open_for(entry["revision"]):
                return "grant_unavailable"
            if not dependencies_ready:
                return "waiting_for_health"
            return "managed_orders_pending" if entry["managed_pending"] else "ready"

        self.strategy_readiness = strategy_readiness

        app = create_testnet_status_app(
            principal,
            authority,
            read,
            lambda request_id: ledger.native_request(session.session_id, session.account_ref, request_id),
            None if planner is None else plan,
            None if requests is None else requests.read,
            None if execution is None else submit,
            submit_capability,
            read_book=read_book,
            read_risk=risk,
            read_events=session.trading_events,
            read_venue_history=read_venue_history,
            read_strategy_history=history,
            read_strategy_execution=None if requests is None else observation_of_execution,
            read_strategy_performance=None if requests is None else performance,
            control_capability=control_capability,
            change_entry=change_entry,
            change_activation=None if activation is None else change_activation,
            read_activations=active_strategies,
        )
        super().__init__(app, binding.port, brokers, label="testnet_status")


def _status(
    account: AccountSessionRecord,
    snapshot: ReconciliationRecord | None,
    control: NativeEntryControl,
    stream: BybitPrivateStream,
    native: _RuntimeHealth | None,
    *,
    stopping: bool,
    strategy_symbols: tuple[str, ...],
    native_restart_count: int,
) -> TestnetStatus:
    private, entry = stream.health(), control.state()
    node = None if native is None else native.health()
    fresh = fresh_reconciliation(snapshot, account.generation)
    private_ready = current_private_stream(private, account.generation)
    native_state = "disabled" if node is None else node.state
    return TestnetStatus(
        session_id=account.session_id,
        generation=account.generation,
        reconciliation_revision=account.reconciliation_revision,
        reconciliation_fresh=fresh,
        private_stream_healthy=private_ready,
        protected=account.protected,
        entry_mode=entry.mode,
        entry_revision=entry.revision,
        managed_pending=len(control.pending(entry)),
        native_state=native_state,
        market_queue=None if node is None else node.market_queue,
        execution_queue=None if node is None else node.execution_event_queue,
        private_reconnects=private.reconnects,
        native_restart_count=native_restart_count,
        native_acceptance_latency_ms=None if node is None else node.acceptance_latency_ms,
        strategy_symbols=strategy_symbols,
        scheduling_allowed=(
            not stopping and not entry.frozen and fresh and private_ready and native_state == "connected"
        ),
    )
