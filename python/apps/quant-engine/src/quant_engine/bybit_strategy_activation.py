"""An operator may choose a verified strategy within a live Testnet grant."""

from collections.abc import Callable
from time import time_ns
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.commands import InvalidTransition, LedgerConflict
from quant_data.native_strategy_activation import StrategyActivation, StrategyActivationStore, StrategyFocus
from quant_data.reconciliation_store import ReconciliationRecord
from quant_data.research_ledger import ResearchLedger, ResearchScope

from .bybit_entry_gate import BybitEntryGate
from .bybit_session import BybitSession
from .bybit_strategy_grant import StrategyGrant
from .bybit_strategy_policy import TestnetStrategyPolicy
from .research_evaluation import Digest, TestnetSymbol
from .research_strategy_models import StrategyRef

_Opaque = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Generation = Annotated[int, Field(gt=0, le=2**53 - 1)]


class TestnetActivatedStrategy(StrategyRef):
    evaluation_sha256: Digest


class TestnetActivationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"]
    session_id: _Opaque
    request_id: _Opaque
    generation: _Generation
    entry_revision: _Counter
    symbol: TestnetSymbol
    strategy: TestnetActivatedStrategy | None


class TestnetActivationReceipt(TestnetActivationRequest):
    recorded_at_ms: _Counter
    expires_at_ms: _Counter


class TestnetActivationSet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    session_id: _Opaque
    generation: _Counter
    entry_revision: _Counter
    active: Annotated[list[TestnetActivationReceipt], Field(max_length=32)]


class TestnetStrategyActivation:
    """Enforce a verified preference within one existing operator grant."""

    def __init__(
        self,
        session: BybitSession,
        gate: BybitEntryGate,
        policy: TestnetStrategyPolicy,
        grant: StrategyGrant,
        store: StrategyActivationStore,
        ledger: ResearchLedger,
        scope: ResearchScope,
    ) -> None:
        self._session = session
        self._gate = gate
        self._policy = policy
        self._grant = grant
        self._digest = grant.digest()
        self._store = store
        self._ledger = ledger
        self._scope = scope

    def _receipt(self, row: StrategyActivation) -> TestnetActivationReceipt:
        focus = row.focus
        return TestnetActivationReceipt(
            environment="testnet",
            session_id=self._session.session_id,
            request_id=row.request_id,
            generation=row.generation,
            entry_revision=row.entry_revision,
            symbol=row.symbol,
            strategy=None
            if focus is None
            else TestnetActivatedStrategy(
                strategy_id=focus.strategy_id,
                version=focus.version,
                evaluation_sha256=focus.evaluation_digest,
            ),
            recorded_at_ms=row.recorded_at_ns // 1_000_000,
            expires_at_ms=row.expires_at_ns // 1_000_000,
        )

    def _current(self, generation: int, revision: int) -> dict[str, StrategyActivation]:
        now = time_ns()
        if revision != self._grant.entry_revision or now >= self._grant.expires_at_ns:
            return {}
        self._session.require_owner()
        return self._store.current(generation, revision, self._digest, now)

    def focus(self, generation: int, revision: int) -> dict[str, StrategyFocus]:
        return {
            symbol: row.focus for symbol, row in self._current(generation, revision).items() if row.focus is not None
        }

    def active(self, generation: int, revision: int) -> list[TestnetActivationReceipt]:
        rows = self._current(generation, revision)
        return [self._receipt(rows[symbol]) for symbol in sorted(rows) if rows[symbol].focus is not None]

    def change(
        self, request: TestnetActivationRequest, capture: Callable[[], tuple[int, ReconciliationRecord]]
    ) -> TestnetActivationReceipt:
        if request.session_id != self._session.session_id or request.symbol not in self._grant.symbols:
            raise InvalidTransition("strategy_activation_scope")
        selected = request.strategy
        focus = (
            None
            if selected is None
            else StrategyFocus(selected.strategy_id, selected.version, selected.evaluation_sha256)
        )
        existing = self._store.get(request.request_id)
        if existing is not None:
            if (
                existing.generation,
                existing.entry_revision,
                existing.symbol,
                existing.focus,
                existing.grant_digest,
            ) != (request.generation, request.entry_revision, request.symbol, focus, self._digest):
                raise LedgerConflict("strategy_activation_conflict")
            return self._receipt(existing)
        state = self._gate.control.state()
        with self._gate.opening_window(state) as window:
            self._session.require_owner()
            revision, snapshot = capture()
            now = time_ns()
            if (
                revision != self._grant.entry_revision
                or revision != request.entry_revision
                or snapshot.generation != request.generation
                or now >= self._grant.expires_at_ns
            ):
                raise InvalidTransition("strategy_activation_stale")
            self._policy.require_activation(self._ledger, self._scope, request.symbol, focus, now // 1_000_000)
            window.require()
            self._session.require_owner()
            now = time_ns()
            if now >= self._grant.expires_at_ns:
                raise InvalidTransition("strategy_activation_stale")
            record = self._store.record(
                StrategyActivation(
                    request.request_id,
                    request.generation,
                    revision,
                    self._digest,
                    request.symbol,
                    focus,
                    now,
                    self._grant.expires_at_ns,
                )
            )
        return self._receipt(record)
