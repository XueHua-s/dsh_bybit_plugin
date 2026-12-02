"""Engine-owned Bybit account sessions and reconciliation gates.

The session owns only opaque account identity and redacted reconciliation
projections.  It never resolves credentials or performs exchange IO; a future
host adapter may feed validated evidence into this boundary.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from time import time_ns

from quant_data.commands import Environment, LedgerConflict, OrderCommand
from quant_data.native_protection import ProtectionRecord
from quant_data.postgres_owner import PostgresOwner
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_events import NativeEventEvidence
from quant_data.reconciliation_store import (
    AccountSessionRecord,
    ReconciliationEvidence,
    ReconciliationRecord,
    ReconciliationStore,
)
from quant_data.risk_observation import ObservedRiskEvent
from quant_data.trading_event_read import TradingJournalPage, native_event_page
from quant_execution.bybit_http_provider import BybitReadOnlyProvider, BybitReconciliationReader
from quant_execution.bybit_preflight import (
    BybitRestEndpoint,
    PreflightEvidence,
    PreflightStatus,
    ProfileBinding,
    ProviderUnavailable,
    ReadOnlyTestnetProvider,
    run_demo_preflight,
    run_testnet_preflight,
)
from quant_execution.bybit_reconciliation import BybitReconciliationProjector, ReconciliationError
from quant_risk.models import OrderIntent
from sqlalchemy.orm import Session, sessionmaker

from .bybit_profiles import TrustedBybitProfile


class BybitSessionUnavailable(RuntimeError):
    """A fixed, safe session boundary failure."""


@dataclass(frozen=True)
class BybitSessionStatus:
    """Credential-free projection suitable for a health endpoint."""

    session_id: str
    account_ref: str
    generation: int
    reconciliation_revision: int
    protected: bool
    status: str
    ready: bool
    reason: str | None


class BybitAccountSession:
    """Persist one environment-bound account generation and its redacted reports."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        session_id: str,
        account_ref: str,
        binding: ProfileBinding,
        config_fingerprint: str,
        environment: ReconciliationEnvironment,
        ownership: PostgresOwner | None = None,
    ) -> None:
        endpoint = BybitRestEndpoint[environment.name]
        if not endpoint.matches(binding):
            raise ValueError("account profile must match its reconciliation environment")
        self.session_id = session_id
        self.account_ref = account_ref
        self._binding = binding
        self._sessions = sessions
        self._store = ReconciliationStore(sessions, environment=environment)
        self._environment = environment
        self._ownership = ownership
        self._owned_generation: int | None = None
        self._account: AccountSessionRecord | None = None
        self._config_fingerprint = config_fingerprint

    def open(self) -> BybitSessionStatus:
        """Open or verify the durable account binding; starts protected."""
        with self._owned_store() as store:
            self._account = store.open_session(
                self.session_id,
                self.account_ref,
                self._config_fingerprint,
                expected_uid=self._binding.expected_uid,
                category="linear",
            )
            self._owned_generation = self._account.generation
        return self.status()

    def begin_generation(self) -> BybitSessionStatus:
        self._require_account()
        generation = self._owned_generation
        if generation is None:
            raise BybitSessionUnavailable("native_account_unavailable")
        with self._owned_store() as store:
            self._account = store.begin_generation(self.session_id, generation)
            self._owned_generation = self._account.generation
        return self.status()

    @contextmanager
    def _owned_store(self) -> Iterator[ReconciliationStore]:
        if self._ownership is None:
            yield self._store
        else:
            with self._ownership.bound_sessions() as sessions:
                yield ReconciliationStore(sessions, environment=self._environment)

    def require_owner(self) -> None:
        if self._ownership is not None:
            self._ownership.require()

    @contextmanager
    def execution_window(self) -> Iterator[None]:
        """Keep the owner-before-account lock order through a synchronous native handoff."""
        if self._ownership is None:
            yield
        else:
            with self._ownership.execution_window():
                yield

    def binding(self) -> ProfileBinding:
        return self._binding

    def collect_reconciliation(
        self,
        provider: BybitReconciliationReader,
        *,
        private_stream_healthy: bool,
        private_events: tuple[NativeEventEvidence, ...] = (),
        now_ns: int | None = None,
    ) -> ReconciliationEvidence:
        """Collect without committing so a stream owner can check its observation fence."""
        self._require_account()
        account = self.snapshot()
        observed = tuple({event.client_order_id for event in private_events if event.client_order_id is not None})
        clients = self._store.reconciliation_clients(self.session_id, account.generation, observed)
        batch = provider.reconciliation_batch(
            self.binding(),
            session_id=self.session_id,
            generation=account.generation,
            revision=account.reconciliation_revision + 1,
            expected_client_order_ids=clients,
            private_stream_healthy=private_stream_healthy,
            private_events=private_events,
            performance_anchor=self._store.equity_anchor(self.session_id),
        )
        return BybitReconciliationProjector.normalize(batch, now_ns=time_ns() if now_ns is None else now_ns)

    def protect(self, reason: str, *, event_id: str | None = None, command_id: str | None = None) -> None:
        self._require_account()
        if self._owned_generation is None:
            raise BybitSessionUnavailable("native_account_unavailable")
        with self._owned_store() as store:
            store.protect(
                self.session_id,
                reason,
                expected_generation=self._owned_generation,
                event_id=event_id,
                command_id=command_id,
            )
        self.snapshot()

    def record_reconciliation(self, evidence: ReconciliationEvidence) -> ReconciliationRecord:
        self._require_account()
        if evidence.session_id != self.session_id or evidence.generation != self._owned_generation:
            raise LedgerConflict("reconciliation account generation mismatch")
        with self._owned_store() as store:
            record = store.record(evidence)
        self._account = self._store.account_session(self.session_id)
        return record

    def snapshot(self) -> AccountSessionRecord:
        self._account = self._store.account_session(self.session_id)
        return self._account

    def latest_reconciliation(self) -> ReconciliationRecord:
        return self._store.latest(self.session_id)

    def observation(self) -> tuple[AccountSessionRecord, ReconciliationRecord | None]:
        """Read the account together with the evidence for its current generation."""
        return self._store.account_observation(self.session_id)

    async def trading_events(self, after: int | None) -> TradingJournalPage:
        def read() -> TradingJournalPage:
            with self.execution_window():
                return native_event_page(self._sessions, self._environment, self.session_id, after)

        return await asyncio.to_thread(read)

    def recent_fills(self, snapshot: ReconciliationRecord) -> tuple[object, ...]:
        if snapshot.session_id != self.session_id:
            raise ValueError("fill history is outside the account session")
        return self._store.recent_fills(snapshot)

    def risk_activity(
        self, snapshot: ReconciliationRecord | None
    ) -> tuple[tuple[ObservedRiskEvent, ...], Decimal | None]:
        return self._store.risk_activity(self.session_id, snapshot)

    def protection_history(self, *, after: int = 0, limit: int = 100) -> tuple[ProtectionRecord, ...]:
        return self._store.protection_history(self.session_id, after=after, limit=limit)

    def status(self) -> BybitSessionStatus:
        account = self._require_account()
        return BybitSessionStatus(
            self.session_id,
            self.account_ref,
            account.generation,
            account.reconciliation_revision,
            account.protected,
            account.status,
            False,
            account.protection_reason,
        )

    def _require_account(self) -> AccountSessionRecord:
        if self._account is None:
            raise BybitSessionUnavailable(f"{self._binding.environment}_session_not_open")
        return self._account


class BybitEntrySession(BybitAccountSession):
    """Keep generation-bound preflight and temporary entry authorization together."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        session_id: str,
        account_ref: str,
        binding: ProfileBinding,
        config_fingerprint: str,
        environment: ReconciliationEnvironment,
        demo_entry_revision: int | None = None,
        ownership: PostgresOwner | None = None,
    ) -> None:
        if environment is ReconciliationEnvironment.DEMO:
            if type(demo_entry_revision) is not int or demo_entry_revision < 0:
                raise ValueError("Demo entry revision required")
        elif environment is not ReconciliationEnvironment.TESTNET or demo_entry_revision is not None:
            raise ValueError("invalid entry session environment")
        super().__init__(
            sessions,
            session_id=session_id,
            account_ref=account_ref,
            binding=binding,
            config_fingerprint=config_fingerprint,
            environment=environment,
            ownership=ownership,
        )
        self._demo_entry_revision = demo_entry_revision
        self._run_preflight = (
            run_demo_preflight if environment is ReconciliationEnvironment.DEMO else run_testnet_preflight
        )
        self._preflight: tuple[int, PreflightEvidence] | None = None

    def begin_generation(self) -> BybitSessionStatus:
        self._preflight = None
        return super().begin_generation()

    def preflight(
        self, provider: ReadOnlyTestnetProvider, symbol: str, now_ms: int | Callable[[], int]
    ) -> PreflightEvidence:
        """Run fixed GET-only evidence checks; never returns order authority."""
        generation = self._require_account().generation
        evidence = self._run_preflight(self.binding(), provider, symbol, now_ms)
        self._preflight = (generation, evidence)
        return evidence

    def reconcile_provider(
        self,
        provider: BybitReadOnlyProvider,
        *,
        private_stream_healthy: bool,
        private_events: tuple[NativeEventEvidence, ...] = (),
        now_ns: int | None = None,
    ) -> ReconciliationRecord:
        """Fetch and record one scoped batch without clearing account protection."""
        try:
            evidence = self.collect_reconciliation(
                provider, private_stream_healthy=private_stream_healthy, private_events=private_events, now_ns=now_ns
            )
            return self.record_reconciliation(evidence)
        except (ProviderUnavailable, ReconciliationError, LedgerConflict):
            reason = f"{self.binding().environment}_reconciliation_read_failed"
            self.protect(reason)
            raise BybitSessionUnavailable(reason) from None

    def activate(self, revision: int, activated_at_ns: int) -> BybitSessionStatus:
        self._require_account()
        if self._owned_generation is None:
            raise BybitSessionUnavailable("native_account_unavailable")
        with self._owned_store() as store:
            self._account = store.activate(
                self.session_id,
                self._owned_generation,
                revision,
                activated_at_ns,
                demo_entry_revision=self._demo_entry_revision,
            )
        return self.status()

    def status(self) -> BybitSessionStatus:
        account = self._require_account()
        preflight_ready = (
            self._preflight is not None
            and self._preflight[0] == account.generation
            and self._preflight[1].status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
            and self._preflight[1].funds_observed_positive is True
            and self._preflight[1].instrument is not None
        )
        return replace(
            super().status(), ready=not account.protected and account.status == "running" and preflight_ready
        )

    def require_ready(self, symbol: str | None = None) -> AccountSessionRecord:
        account = self._require_account()
        environment = self.binding().environment
        if account.protected or account.status != "running":
            raise BybitSessionUnavailable(f"{environment}_session_not_ready")
        if self._preflight is None or self._preflight[0] != account.generation:
            raise BybitSessionUnavailable(f"{environment}_preflight_missing")
        evidence = self._preflight[1]
        if evidence.status is not PreflightStatus.ELIGIBLE_FOR_RECONCILIATION or evidence.instrument is None:
            raise BybitSessionUnavailable(f"{environment}_preflight_denied")
        if evidence.funds_observed_positive is not True:
            raise BybitSessionUnavailable(f"{environment}_preflight_funds_unavailable")
        if symbol is not None and symbol != evidence.instrument.symbol:
            raise BybitSessionUnavailable(f"{environment}_preflight_symbol_mismatch")
        return account


class BybitSession(BybitEntrySession):
    """Preserve the trusted Testnet profile entry point."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        session_id: str,
        account_ref: str,
        profile: TrustedBybitProfile,
        config_fingerprint: str,
        ownership: PostgresOwner | None = None,
    ) -> None:
        binding = ProfileBinding(
            profile.profile_ref,
            profile.expected_uid,
            profile.expected_parent_uid,
            profile.environment,
            profile.category,
            profile.endpoint,
            accept_testnet_oauth_scopes=profile.accept_testnet_oauth_scopes,
        )
        super().__init__(
            sessions,
            session_id=session_id,
            account_ref=account_ref,
            binding=binding,
            config_fingerprint=config_fingerprint,
            environment=ReconciliationEnvironment.TESTNET,
            ownership=ownership,
        )
        self.profile = profile


def order_intent(command: OrderCommand) -> OrderIntent:
    """Convert a server-owned command to the evaluator's typed intent."""
    if command.environment not in (Environment.DEMO, Environment.TESTNET, Environment.MAINNET):
        raise ValueError("native admission requires an explicit Bybit environment")
    if command.limit_price is None:
        raise ValueError("native admission currently requires limit orders")
    return OrderIntent(
        command.request_id,
        command.symbol,
        "BUY" if command.side.value == "buy" else "SELL",
        command.quantity,
        command.limit_price,
        Decimal(1),
    )


__all__ = ["BybitAccountSession", "BybitSession", "BybitSessionStatus", "BybitSessionUnavailable", "order_intent"]
