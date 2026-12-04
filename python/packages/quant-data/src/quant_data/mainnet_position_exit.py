"""Prepare, approve and dispatch at most one signed Mainnet position reduction."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .commands import (
    CommandRecord,
    CommandState,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    OrderType,
    Side,
    fingerprint,
    identifier,
)
from .ledger import CommandLedger, _record, decode_order_command
from .mainnet_authorization_contracts import APPROVAL_WINDOW_NS, NANOSECONDS, counter, digest_ref
from .mainnet_authorization_events import (
    approval_digest,
    latest_mainnet_control,
    lock_mainnet_account,
    record_revocation,
    require_unused_approval,
)
from .mainnet_authorization_models import MainnetExitApproval, MainnetExitDispatch, MainnetExitDraft
from .mainnet_native_dispatch import DispatchFence, discard_unsent_mainnet, handoff_mainnet
from .models import (
    AccountSession,
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
    NativeExecutionEvent,
    ReconciliationSnapshot,
)
from .native_admission_record import NativeRiskRecord, persist_native_decision
from .native_entry_control import expire_unclaimed_entries, protect_entry
from .native_position_exit import journal_position_exit, require_position_exit
from .native_recovery import require_resolved_dispatches
from .native_risk_book import NativeRiskBook, read_risk_book
from .reconciliation_contracts import ReconciliationEnvironment, encode_reconciliation_json
from .reconciliation_store import ReconciliationStore

_EXECUTION_WINDOW_NS = 120 * NANOSECONDS
_TERMINAL = frozenset(
    {
        CommandState.RISK_REJECTED.value,
        CommandState.FILLED.value,
        CommandState.CANCELLED.value,
        CommandState.REJECTED.value,
    }
)


@dataclass(frozen=True)
class MainnetExitPreview:
    session_id: str
    generation: int
    revision: int
    control_sequence: int
    native_cursor: int
    position_digest: str
    policy_digest: str
    command: OrderCommand
    prepared_at_ns: int

    @property
    def approval_expires_at_ns(self) -> int:
        return self.prepared_at_ns + APPROVAL_WINDOW_NS

    @property
    def digest(self) -> str:
        return fingerprint(
            encode_reconciliation_json(
                {
                    "schema": "bybit-mainnet-exit-v1",
                    "session_id": self.session_id,
                    "generation": self.generation,
                    "revision": self.revision,
                    "control_sequence": self.control_sequence,
                    "native_cursor": self.native_cursor,
                    "position_digest": self.position_digest,
                    "policy_digest": self.policy_digest,
                    "command": self.command.canonical(),
                    "prepared_at_ns": self.prepared_at_ns,
                },
                "Mainnet exit preview",
            )
        )


@dataclass(frozen=True)
class MainnetExitPermit:
    sequence: int
    preview: MainnetExitPreview
    expires_at_ns: int


@dataclass(frozen=True)
class MainnetExitRiskInput:
    book: NativeRiskBook
    observed_at_ns: int


class MainnetPositionExit:
    """Bind a one-way signed position, one operator decision and one native command."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        account_ref: str,
        symbols: tuple[str, ...],
        policy_digest: str,
        *,
        clock_ns: Callable[[], int] = time_ns,
    ) -> None:
        self._sessions = sessions
        self._session_id = identifier(session_id, "session")
        self._account_ref = identifier(account_ref, "account")
        self._symbols = frozenset(symbols)
        self._policy_digest = digest_ref(policy_digest)
        self._clock = clock_ns
        self._commands = CommandLedger(sessions)

    def prepare(
        self,
        request_id: str,
        symbol: str,
        quantity: Decimal,
        price: Decimal,
        *,
        order_type: OrderType = OrderType.LIMIT,
        trigger_price: Decimal | None = None,
    ) -> MainnetExitPreview:
        identifier(request_id, "request")
        if symbol not in self._symbols:
            raise ValueError("Mainnet exit symbol outside policy")
        with self._sessions.begin() as session:
            account = self._lock(session)
            prior = self._draft(session, request_id)
            if prior is not None:
                preview = _preview(prior)
                command = preview.command
                if (
                    command.symbol,
                    command.quantity,
                    command.limit_price,
                    command.order_type,
                    command.trigger_price,
                ) != (
                    symbol,
                    quantity,
                    price,
                    order_type,
                    trigger_price,
                ) or preview.policy_digest != self._policy_digest:
                    raise LedgerConflict("Mainnet exit request reused with different terms")
                return preview
            _require_unused_order_id(session, account, request_id)
            now = counter(self._clock())
            snapshot = _snapshot(session, account, now)
            position, position_digest = _position(json.loads(snapshot.positions_json), symbol)
            command = OrderCommand(
                Environment.MAINNET,
                account.account_ref,
                request_id,
                symbol,
                Side.SELL if position["side"] == "BUY" else Side.BUY,
                order_type,
                quantity,
                price,
                reduce_only=True,
                immediate_or_cancel=order_type is OrderType.LIMIT,
                expected_position_quantity=Decimal(str(position["quantity"])),
                trigger_price=trigger_price,
            )
            require_resolved_dispatches(session, account)
            require_position_exit(_book(session, account, snapshot), command, now)
            head = latest_mainnet_control(session, account)
            row = MainnetExitDraft(
                session_id=account.id,
                request_id=request_id,
                generation=account.generation,
                revision=snapshot.revision,
                control_sequence=0 if head is None else head.sequence,
                native_cursor=_cursor(session, account),
                position_digest=position_digest,
                policy_digest=self._policy_digest,
                command_json=command.canonical(),
                prepared_at_ns=now,
            )
            session.add(row)
            return _preview(row)

    def confirm(self, request_id: str, preview_digest: str, proof_ref: str, launcher_cutoff: int) -> MainnetExitPermit:
        digest_ref(preview_digest)
        proof = approval_digest(proof_ref)
        with self._sessions.begin() as session:
            account = self._lock(session)
            draft = self._draft(session, request_id)
            if draft is None:
                raise InvalidTransition("Mainnet exit preview unavailable")
            preview = _preview(draft)
            if preview.digest != preview_digest:
                raise LedgerConflict("Mainnet exit approval digest mismatch")
            prior = session.scalar(select(MainnetExitApproval).where(MainnetExitApproval.draft_id == draft.id))
            if prior is not None:
                if prior.approval_digest != proof:
                    raise LedgerConflict("Mainnet exit request already used")
                return _permit(prior, preview)
            require_unused_approval(session, proof)
            _require_unused_order_id(session, account, request_id)
            now = counter(self._clock())
            head = latest_mainnet_control(session, account)
            if (
                not preview.prepared_at_ns <= now < min(preview.approval_expires_at_ns, counter(launcher_cutoff))
                or (0 if head is None else head.sequence) != preview.control_sequence
            ):
                raise InvalidTransition("Mainnet exit preview expired or superseded")
            snapshot = _snapshot(session, account, now)
            require_resolved_dispatches(session, account)
            self._verify(session, account, preview, _book(session, account, snapshot), now)
            revoke, created = record_revocation(session, account, "exit:" + fingerprint(request_id), now)
            if not created:
                raise LedgerConflict("Mainnet exit revocation already used")
            protect_entry(session, account, now, "mainnet_position_exit")
            expire_unclaimed_entries(session, account, now)
            approval = MainnetExitApproval(
                revocation_sequence=revoke.sequence,
                draft_id=draft.id,
                approval_digest=proof,
                expires_at_ns=min(counter(now + _EXECUTION_WINDOW_NS), launcher_cutoff),
            )
            session.add(approval)
            return _permit(approval, preview)

    def current(self) -> MainnetExitPermit | None:
        with self._sessions() as session:
            account = self._account(session)
            permit = self._active(session, account, counter(self._clock()))
            if permit is None:
                return None
            state = session.scalar(
                select(ExecutionCommand.state)
                .join(MainnetExitDispatch, MainnetExitDispatch.command_id == ExecutionCommand.id)
                .where(MainnetExitDispatch.approval_sequence == permit.sequence)
            )
            return None if state in _TERMINAL else permit

    def existing(self, permit: MainnetExitPermit) -> CommandRecord | None:
        return self._commands.find(permit.preview.command)

    def risk_input(self, permit: MainnetExitPermit) -> MainnetExitRiskInput:
        with self._sessions.begin() as session:
            account, book, now = self._checked(session, permit)
            _require_unused_order_id(session, account, permit.preview.command.request_id)
            require_resolved_dispatches(session, account)
            self._verify(session, account, permit.preview, book, now)
            return MainnetExitRiskInput(book, now)

    def claim(
        self, permit: MainnetExitPermit, source: MainnetExitRiskInput, decision: NativeRiskRecord
    ) -> CommandRecord:
        with self._sessions.begin() as session:
            account, book, now = self._checked(session, permit)
            _require_unused_order_id(session, account, permit.preview.command.request_id)
            require_resolved_dispatches(session, account)
            self._verify(session, account, permit.preview, book, now)
            if (
                book.version != source.book.version
                or decision.book_version != book.version
                or decision.policy_fingerprint != permit.preview.policy_digest
                or decision.evaluated_at_ns != source.observed_at_ns
                or decision.evaluated_at_ns > now
                or (decision.allowed and not now < decision.expires_at_ns <= permit.expires_at_ns)
            ):
                raise InvalidTransition("Mainnet position exit risk evidence changed")
            command = permit.preview.command
            record = persist_native_decision(session, account, command, decision)
            session.flush()
            session.add(MainnetExitDispatch(command_id=record.id, approval_sequence=permit.sequence))
            if decision.allowed:
                journal_position_exit(session, account, command, record.id, now)
            return record

    def handoff(
        self,
        permit: MainnetExitPermit,
        command_id: str,
        live_ready: Callable[[int, int, int], bool],
        send: Callable[[], None],
    ) -> CommandRecord:
        def validate(session: Session) -> DispatchFence:
            account, book, now = self._checked(session, permit)
            row = session.get(ExecutionCommand, command_id)
            link = session.get(MainnetExitDispatch, command_id)
            decision = session.get(NativeAdmissionDecision, command_id)
            reserved = session.get(ExecutionReservation, command_id)
            if (
                row is None
                or link is None
                or decision is None
                or reserved is None
                or link.approval_sequence != permit.sequence
                or _record(row).command != permit.preview.command
                or decision.session_id != account.id
                or not decision.allowed
                or decision.account_generation != account.generation
                or decision.reconciliation_revision != book.reconciliation.revision
                or decision.policy_fingerprint != permit.preview.policy_digest
                or not decision.evaluated_at_ns <= now < decision.expires_at_ns <= permit.expires_at_ns
            ):
                raise InvalidTransition("Mainnet position exit handoff scope changed")
            self._verify(session, account, permit.preview, book, now, own_command_id=command_id)
            return account, book.reconciliation.revision, decision.expires_at_ns

        return handoff_mainnet(self._sessions, command_id, validate, live_ready, send)

    def discard_unsent(self, command_id: str) -> CommandRecord:
        return discard_unsent_mainnet(self._sessions, command_id, self._lock)

    def _checked(self, session: Session, permit: MainnetExitPermit) -> tuple[AccountSession, NativeRiskBook, int]:
        account = self._lock(session)
        now = counter(self._clock())
        if self._active(session, account, now) != permit:
            raise InvalidTransition("Mainnet position exit authority changed")
        return account, _book(session, account, _snapshot(session, account, now)), now

    def _verify(
        self,
        session: Session,
        account: AccountSession,
        preview: MainnetExitPreview,
        book: NativeRiskBook,
        now: int,
        *,
        own_command_id: str | None = None,
    ) -> None:
        symbol = preview.command.symbol
        _, live_digest = _position(book.reconciliation.positions, symbol)
        if (
            preview.generation != account.generation
            or preview.policy_digest != self._policy_digest
            or preview.native_cursor != _cursor(session, account)
            or preview.position_digest != live_digest
        ):
            raise InvalidTransition("Mainnet signed position changed")
        intermediate = session.execute(
            select(ReconciliationSnapshot.positions_json, ReconciliationSnapshot.complete).where(
                ReconciliationSnapshot.session_id == account.id,
                ReconciliationSnapshot.revision > preview.revision,
                ReconciliationSnapshot.revision < book.reconciliation.revision,
            )
        )
        if any(
            not complete or _position(json.loads(positions), symbol)[1] != live_digest
            for positions, complete in intermediate
        ):
            raise InvalidTransition("Mainnet signed position changed between checks")
        require_position_exit(book, preview.command, now, own_command_id=own_command_id)

    def _active(self, session: Session, account: AccountSession, now: int) -> MainnetExitPermit | None:
        head = latest_mainnet_control(session, account)
        row = None if head is None else session.get(MainnetExitApproval, head.sequence)
        if row is None or head is None or not account.protected or not head.occurred_at_ns <= now < row.expires_at_ns:
            return None
        draft = session.get(MainnetExitDraft, row.draft_id)
        if draft is None or draft.policy_digest != self._policy_digest:
            return None
        return _permit(row, _preview(draft))

    def _draft(self, session: Session, request_id: str) -> MainnetExitDraft | None:
        return session.scalar(
            select(MainnetExitDraft).where(
                MainnetExitDraft.session_id == self._session_id,
                MainnetExitDraft.request_id == identifier(request_id, "request"),
            )
        )

    def _account(self, session: Session) -> AccountSession:
        account = session.get(AccountSession, self._session_id)
        if account is None or (account.environment, account.account_ref, account.category) != (
            "mainnet",
            self._account_ref,
            "linear",
        ):
            raise InvalidTransition("Mainnet exit account unavailable")
        return account

    def _lock(self, session: Session) -> AccountSession:
        return lock_mainnet_account(session, self._session_id, self._account_ref)


def _snapshot(session: Session, account: AccountSession, now_ns: int) -> ReconciliationSnapshot:
    return ReconciliationStore.require_current_snapshot(
        session,
        account.id,
        account.generation,
        account.reconciliation_revision,
        now_ns,
        environment=ReconciliationEnvironment.MAINNET,
    )


def _book(session: Session, account: AccountSession, snapshot: ReconciliationSnapshot) -> NativeRiskBook:
    return read_risk_book(session, account.account_ref, snapshot, environment=ReconciliationEnvironment.MAINNET)


def _position(positions: object, symbol: str) -> tuple[dict[str, object], str]:
    rows = (
        [row for row in positions if isinstance(row, dict) and row.get("symbol") == symbol]
        if isinstance(positions, list)
        else []
    )
    if len(rows) != 1 or rows[0].get("side") not in ("BUY", "SELL"):
        raise InvalidTransition("Mainnet exit needs one signed position")
    position = rows[0]
    scope = {
        key: position.get(key)
        for key in ("symbol", "side", "quantity", "position_index", "average_entry_price", "leverage")
    }
    return position, fingerprint(encode_reconciliation_json(scope, "Mainnet exit position"))


def _cursor(session: Session, account: AccountSession) -> int:
    events = select(func.max(NativeExecutionEvent.id)).where(NativeExecutionEvent.session_id == account.id)
    return session.scalar(events) or 0


def _preview(row: MainnetExitDraft) -> MainnetExitPreview:
    command = decode_order_command(row.command_json)
    if (
        command.exit_mode is None
        or command.environment is not Environment.MAINNET
        or command.request_id != row.request_id
    ):
        raise InvalidTransition("Mainnet exit stored preview invalid")
    return MainnetExitPreview(
        row.session_id,
        row.generation,
        row.revision,
        row.control_sequence,
        row.native_cursor,
        row.position_digest,
        row.policy_digest,
        command,
        row.prepared_at_ns,
    )


def _permit(row: MainnetExitApproval, preview: MainnetExitPreview) -> MainnetExitPermit:
    return MainnetExitPermit(row.revocation_sequence, preview, row.expires_at_ns)


def _require_unused_order_id(session: Session, account: AccountSession, request_id: str) -> None:
    if (
        session.scalar(
            select(ExecutionCommand.id).where(
                ExecutionCommand.environment == Environment.MAINNET.value,
                ExecutionCommand.account_ref == account.account_ref,
                ExecutionCommand.request_id == request_id,
            )
        )
        is not None
    ):
        raise LedgerConflict("Mainnet order request ID already used")
