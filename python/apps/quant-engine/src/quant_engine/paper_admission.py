"""One serialized, durable authority over a synthetic account and native paper OMS."""

from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
from dataclasses import asdict
from decimal import Decimal
from uuid import uuid4

from quant_data.admission_contracts import AdmissionDecision, PaperFundingSettlement, SessionSnapshot
from quant_data.admission_store import AdmissionStore
from quant_data.commands import (
    CommandRecord,
    CommandState,
    Environment,
    LedgerConflict,
    OrderCommand,
    OrderType,
    RiskCode,
    Side,
)
from quant_data.cycle_receipt_store import CycleReceiptStore
from quant_data.ledger import CommandLedger
from quant_data.paper_trial_store import PaperTrialStore
from quant_data.postgres_owner import OwnerUnavailable
from quant_execution.paper_models import PaperDepth, PaperOrder, PaperSnapshot
from quant_execution.paper_runtime import PaperRuntime
from quant_risk.evaluator import evaluate
from quant_risk.models import OrderIntent
from sqlalchemy.exc import SQLAlchemyError

from . import paper_cycle_service
from .builtin_paper_market import BuiltinPaperMarket, FixtureSuperseded, matches_native_quote
from .operator_telemetry import RuntimeTelemetry
from .paper_api_models import PaperStatus, SubmitRequest
from .paper_config import PaperConfig
from .paper_context import risk_context
from .paper_cycle_service import AiOrderBinding
from .paper_database import PaperDatabase
from .paper_market_ingestion import ingest_loop
from .paper_observations import PaperObservations, UnknownPaperOrder
from .paper_risk_mark import MS, economic_sample, mark_book, native_running, reconciled


class PaperUnavailable(RuntimeError):
    """Fixed safe boundary error; original exceptions never enter HTTP responses."""


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, default=str, sort_keys=True).encode()).hexdigest()


class PaperAdmission:
    """Serialized synthetic account authority with durable risk and dispatch state."""

    def __init__(
        self,
        config: PaperConfig,
        *,
        telemetry: RuntimeTelemetry | None = None,
        market: BuiltinPaperMarket | None = None,
    ) -> None:
        self.config = config
        self._market = market
        self._telemetry = telemetry
        self._owner = str(uuid4())
        self._lock = threading.RLock()
        self._database: PaperDatabase | None = None
        self._state = "idle"
        self._store: AdmissionStore | None = None
        self._ledger: CommandLedger | None = None
        self._receipt_store: CycleReceiptStore | None = None
        self._runtime: PaperRuntime | None = None
        self._snapshot: SessionSnapshot | None = None
        self._poll: asyncio.Task[None] | None = None
        self._pending = 0
        self._observations = PaperObservations(config.session_id, self._owner)
        self._equity_sample: tuple[object, ...] | None = None
        self._funding_rates: dict[str, Decimal] = {}

    async def open(self, database: PaperDatabase | None = None) -> None:
        await asyncio.to_thread(self._open, database)
        self._poll = asyncio.create_task(ingest_loop(self), name="paper-native-ingestion")

    def _open(self, database: PaperDatabase | None) -> None:
        self._owns_database = database is None
        try:
            database = PaperDatabase(self.config.database) if database is None else database
            self._snapshot = database.open_session(
                self.config.session_id,
                self._owner,
                _digest({"policy": asdict(self.config.policy), "accounting": "linear_perpetual"}),
                self.config.fixtures[0].starting_balance,
                time.time_ns() // MS,
            )
            self._store = AdmissionStore(database.sessions)
            self._receipt_store = CycleReceiptStore(database.sessions)
            self._ledger = CommandLedger(database.sessions)
            self._database = database
            self._state = "protected" if self._snapshot.protected else "idle"
        except Exception:  # noqa: BLE001 - fail closed at native/persistence boundary
            if database is not None and self._owns_database:
                database.close()
            raise PaperUnavailable("paper_database_or_ownership_unavailable") from None

    def _require_owner(self, *, periodic: bool = False) -> None:
        if self._database is None:
            raise PaperUnavailable("database_unavailable")
        try:
            self._database.require_owner(periodic=periodic)
        except OwnerUnavailable:
            self._protect("database_ownership_lost")
            raise PaperUnavailable("database_ownership_lost") from None

    async def start(self) -> PaperStatus:
        return await asyncio.to_thread(self._start)

    def _start(self) -> PaperStatus:
        with self._lock:
            if self._state == "running":
                return self._status()
            if self._state != "idle":
                raise PaperUnavailable("explicit_new_session_required")
            self._require_owner()
            try:
                market = self._market
                candidate = None if market is None else market.for_time(time.time_ns())
                self._runtime = PaperRuntime(self.config.fixtures if candidate is None else candidate.fixtures)
                native = self._runtime.start()
                if native.account_id != self.config.policy.account_id or not native.process_alive:
                    raise PaperUnavailable("native_account_unavailable")
                self._require_owner()
                if market is not None and candidate is not None:
                    market.publish(candidate, native)
                self._state = "running"
            except Exception:  # noqa: BLE001 - fail closed at native/persistence boundary
                self._protect("native_start_failed")
                raise PaperUnavailable("native_start_failed") from None
            return self._status()

    async def planning_snapshot(self) -> tuple[SessionSnapshot, PaperSnapshot]:
        return await paper_cycle_service.planning_snapshot(self)

    async def advance_research_market(
        self, depth: PaperDepth, funding_rate: Decimal, funding: tuple[PaperTrialStore, PaperFundingSettlement] | None
    ) -> None:
        await asyncio.to_thread(self._advance_research_market, depth, funding_rate, funding)

    def _advance_research_market(
        self, depth: PaperDepth, funding_rate: Decimal, funding: tuple[PaperTrialStore, PaperFundingSettlement] | None
    ) -> None:
        with self._lock:
            store, _, runtime = self._required()
            self._drain()
            before = runtime.snapshot()
            if self._state != "running" or depth.symbol is None or before.open_order_ids:
                raise PaperUnavailable("paper_market_advance_fenced")
            self._require_owner()
            try:
                self._record_risk_mark(before)
                if funding is not None:
                    self._observations.settle_funding(store, runtime, *funding)
                runtime.feed(depth)
                self._observations.advance_depth(depth.symbol)
                self._funding_rates[depth.symbol] = funding_rate
                self._record_risk_mark(runtime.snapshot())
            except Exception:  # noqa: BLE001 - failed or uncertain market/account advancement fences this owner
                self._protect("research_market_advance_failed")
                raise PaperUnavailable("research_market_advance_failed") from None

    async def settle_research_order(self, order: CommandRecord) -> CommandRecord:
        return await asyncio.to_thread(self._settle_research_order, order)

    def _settle_research_order(self, order: CommandRecord) -> CommandRecord:
        with self._lock:
            store, ledger, runtime = self._required()
            if self._state != "running":
                raise PaperUnavailable("paper_not_running")
            self._require_owner()
            try:
                settled = self._observations.settle_order(store, ledger, runtime, order)
                self._record_risk_mark(runtime.snapshot())
                return settled
            except Exception:  # noqa: BLE001 - command identity or terminal evidence may be uncertain
                self._protect("research_order_unsettled")
                raise PaperUnavailable("research_order_unsettled") from None

    async def submit(self, request: SubmitRequest) -> CommandRecord:
        return await self._submit_async(request)

    async def submit_ai_order(self, request: SubmitRequest, binding: AiOrderBinding) -> CommandRecord:
        return await self._submit_async(request, binding)

    async def _submit_async(
        self,
        request: SubmitRequest,
        binding: AiOrderBinding | None = None,
    ) -> CommandRecord:
        if self._pending >= self.config.queue_capacity:
            raise PaperUnavailable("admission_queue_full")
        self._pending += 1
        job = asyncio.create_task(asyncio.to_thread(self._submit_guarded, request, binding))
        try:
            return await asyncio.shield(job)
        finally:
            if job.done():
                self._pending -= 1
            else:

                def completed(task: asyncio.Task[CommandRecord]) -> None:
                    self._pending -= 1
                    if not task.cancelled():
                        task.exception()  # Caller disconnect cannot orphan an unobserved failure.

                job.add_done_callback(completed)

    def _submit_guarded(self, request: SubmitRequest, binding: AiOrderBinding | None = None) -> CommandRecord:
        with self._lock:
            self._require_owner()
            try:
                return self._submit(request, binding)
            except (LedgerConflict, FixtureSuperseded):
                raise
            except Exception:  # noqa: BLE001 - native/persistence uncertainty freezes before releasing writer
                self._protect("admission_or_dispatch_failed")
                raise PaperUnavailable("admission_or_dispatch_failed") from None

    def _submit(self, request: SubmitRequest, binding: AiOrderBinding | None = None) -> CommandRecord:
        with self._lock:
            store, ledger, runtime = self._required()
            self._drain()
            if self._state != "running":
                raise PaperUnavailable("paper_not_running")
            command = OrderCommand(
                Environment.INTERNAL_PAPER,
                self.config.session_id,
                request.request_id,
                request.symbol,
                Side(request.side),
                OrderType.LIMIT,
                Decimal(request.quantity),
                Decimal(request.limit_price),
            )
            durable = store.snapshot(self.config.session_id, self._owner)
            native = runtime.snapshot()
            now = time.time_ns()
            if not reconciled(self.config, durable, native):
                self._protect("native_reconciliation_required")
                raise PaperUnavailable("native_reconciliation_required")
            if binding is not None:
                if now >= binding.expires_at_ns:
                    raise FixtureSuperseded("stale_request")
                if not matches_native_quote(native, binding.fixture):
                    raise FixtureSuperseded("fixture_superseded")
            mark = mark_book(self.config, durable, native, now)
            reference = store.observe_equity(durable, mark.equity, mark.observed_at_ms) if mark.fresh else None
            intent = OrderIntent(
                request.request_id,
                request.symbol,
                "BUY" if request.side == "buy" else "SELL",
                command.quantity,
                Decimal(request.limit_price),
                Decimal(1),
            )
            context = risk_context(
                self.config,
                durable,
                native,
                intent,
                now // 1_000_000,
                self._observations.consumed(request.symbol, Side.SELL),
                self._observations.consumed(request.symbol, Side.BUY),
                mark,
                reference,
                funding_rate=self._funding_rates.get(request.symbol, Decimal(0)),
            )
            decision = evaluate(intent, context, self.config.policy)
            plan = decision.approved_plan
            expires = now + 1 if plan is None else plan.expires_at_ms * 1_000_000
            evidence = AdmissionDecision(
                decision.approved,
                RiskCode.APPROVED if decision.approved else RiskCode.LIMIT,
                _digest(asdict(self.config.policy)),
                _digest(asdict(context)),
                now,
                expires,
                max(
                    next(item.ask for item in native.instruments if item.symbol == request.symbol),
                    Decimal(request.limit_price),
                ),
                decision.reasons,
            )
            try:
                record = store.decide(
                    self.config.session_id,
                    self._owner,
                    durable.generation,
                    command,
                    evidence,
                    decision_request_digest=None if binding is None else binding.request_digest,
                    decision_id=None if binding is None else binding.decision_id,
                    fixture_digest=None if binding is None else binding.fixture_digest,
                )
                if record.state != CommandState.READY:
                    return record
                current = store.snapshot(self.config.session_id, self._owner)
                if current.generation != durable.generation + 1 or time.time_ns() > expires:
                    self._protect("risk_context_expired")
                    raise PaperUnavailable("risk_context_expired")
                claimed, record = store.claim_dispatch(
                    self.config.session_id, self._owner, current.generation, record.id, time.time_ns()
                )
                if not claimed and store.snapshot(self.config.session_id, self._owner).protected:
                    self._protect("dispatch_authority_protected")
                    raise PaperUnavailable("dispatch_authority_protected")
                if claimed:
                    self._require_owner()
                    self._observations.register(record)
                    runtime.submit(
                        PaperOrder(
                            record.native_client_order_id,
                            intent.side,
                            command.quantity,
                            command.limit_price,
                            command.symbol,
                        )
                    )
                self._drain()
                return ledger.get(record.id)
            except LedgerConflict:
                raise
            except Exception:  # noqa: BLE001 - fail closed at native/persistence boundary
                self._protect("admission_or_dispatch_failed")
                raise PaperUnavailable("admission_or_dispatch_failed") from None

    def _required(self) -> tuple[AdmissionStore, CommandLedger, PaperRuntime]:
        if self._store is None or self._ledger is None or self._runtime is None:
            raise PaperUnavailable("paper_not_running")
        return self._store, self._ledger, self._runtime

    def _drain(self) -> None:
        store, ledger, runtime = self._required()
        try:
            self._observations.drain(store, ledger, runtime)
        except UnknownPaperOrder:
            self._protect("unknown_native_event")
            raise PaperUnavailable("unknown_native_event") from None

    def _record_risk_mark(self, native: PaperSnapshot) -> None:
        store, _, _ = self._required()
        sample = economic_sample(native)
        if sample == self._equity_sample:
            return
        durable = store.snapshot(self.config.session_id, self._owner)
        if durable.protected or not reconciled(self.config, durable, native):
            return
        mark = mark_book(self.config, durable, native, time.time_ns())
        if mark.fresh and store.observe_equity(durable, mark.equity, mark.observed_at_ms) is not None:
            self._equity_sample = sample

    def _protect(self, reason: str) -> None:
        self._state = "protected"
        if self._runtime is not None:
            try:
                self._runtime.protect()
            except Exception:  # noqa: BLE001 - persist protection even if native IPC failed
                self._state = "protected"
        if self._store is not None:
            try:
                self._snapshot = self._store.protect(self.config.session_id, self._owner, reason)
            except Exception:  # noqa: BLE001 - fail closed at native/persistence boundary
                self._state = "protected"  # Durability unavailable; memory remains frozen.
        if self._telemetry is not None:
            self._telemetry.observe_paper(None, self._pending)

    async def get(self, command_id: str) -> CommandRecord:
        def lookup() -> CommandRecord:
            with self._lock:
                if self._ledger is None:
                    raise PaperUnavailable("database_unavailable")
                if self._store is None:
                    raise PaperUnavailable("database_unavailable")
                try:
                    result = self._store.get(command_id, self.config.session_id, self._owner)
                except ValueError:
                    raise KeyError("unknown_command") from None
                except SQLAlchemyError:
                    self._protect("command_read_failed")
                    raise PaperUnavailable("command_read_failed") from None
                if result.command.account_ref != self.config.session_id:
                    raise KeyError("unknown_command")
                return result

        return await asyncio.to_thread(lookup)

    async def get_by_request(self, request_id: str) -> CommandRecord:
        return await paper_cycle_service.get_by_request(self, request_id)

    async def status(self) -> PaperStatus:
        return await asyncio.to_thread(self._locked_status)

    def _locked_status(self) -> PaperStatus:
        with self._lock:
            return self._status()

    def _status(self) -> PaperStatus:
        if self._store is not None:
            try:
                self._snapshot = self._store.snapshot(self.config.session_id, self._owner)
            except Exception:  # noqa: BLE001 - fixed error after freezing on failed observation
                self._protect("status_persistence_failed")
                raise PaperUnavailable("status_unavailable") from None
        if self._snapshot is not None and self._snapshot.protected and self._state not in {"protected", "stopped"}:
            self._protect("durable_session_protected")
        try:
            native = None if self._runtime is None else self._runtime.snapshot()
        except Exception:  # noqa: BLE001 - native status uncertainty is protected and redacted
            self._protect("native_status_unavailable")
            raise PaperUnavailable("native_status_unavailable") from None
        return PaperStatus(
            session_id=self.config.session_id,
            state=self._state,  # type: ignore[arg-type]
            ready=(
                self._state == "running"
                and self._snapshot is not None
                and not self._snapshot.protected
                and native is not None
                and native_running(native)
                and 0 <= time.time_ns() - native.market_timestamp_ns <= self.config.policy.snapshot_ttl_ms * MS
            ),
            native_process_alive=native is not None and native.process_alive,
            generation=0 if self._snapshot is None else self._snapshot.generation,
            pending_reservations=0 if self._snapshot is None else len(self._snapshot.reservations),
            order_observation_latency_ms=None if native is None else native.order_observation_latency_ms,
        )

    async def stop(self, *, emergency: bool = False) -> PaperStatus:
        await asyncio.to_thread(self._stop, emergency)
        return await self.status()

    def _stop(self, emergency: bool = False) -> None:
        with self._lock:
            if self._state == "stopped":
                return
            self._state = "stopping"
            failed = False
            if self._runtime is not None:
                try:
                    self._runtime.protect()
                    for order_id in self._runtime.snapshot().open_order_ids:
                        self._runtime.cancel(order_id)
                    self._drain()
                except Exception:  # noqa: BLE001 - shutdown must still reap native after cancellation/event failure
                    failed = True
                finally:
                    try:
                        native = self._runtime.stop()
                        self._drain()
                        failed = (
                            failed or native.process_alive or not native.loop_closed or not native.event_stream_complete
                        )
                    except Exception:  # noqa: BLE001 - failed native disposal stays protected
                        failed = True
            stop_reason = "emergency_stop_requires_new_session" if emergency else "session_stopped_requires_new_session"
            self._protect("native_stop_incomplete" if failed else stop_reason)
            if not failed:
                self._state = "stopped"

    async def close(self) -> None:
        try:
            if self._poll is not None:
                self._poll.cancel()
                await self._poll
            await asyncio.to_thread(self._stop)
        finally:
            if self._database is not None and self._owns_database:
                await asyncio.to_thread(self._database.close)
            self._database = None
