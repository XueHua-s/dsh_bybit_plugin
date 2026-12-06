"""Durable Mainnet admission and the serialized final native queue handoff."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Context, localcontext

from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandRecord, Environment, InvalidTransition, OrderCommand, OrderType, identifier
from .ledger import CommandLedger, _record
from .mainnet_authorization import MainnetAuthorization
from .mainnet_authorization_contracts import MainnetActivationReceipt, digest_ref
from .mainnet_authorization_evidence import mainnet_managed_commands
from .mainnet_authorization_models import MainnetDispatchBinding
from .mainnet_native_dispatch import DispatchFence, discard_unsent_mainnet, handoff_mainnet
from .models import (
    AccountSession,
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
)
from .native_admission_record import NativeRiskRecord, persist_native_decision
from .native_recovery import require_resolved_dispatches
from .native_risk_book import NativeRiskBook, read_risk_book
from .reconciliation_contracts import ReconciliationEnvironment


@dataclass(frozen=True)
class MainnetRiskInput:
    grant: MainnetActivationReceipt
    book: NativeRiskBook
    observed_at_ns: int


class MainnetDispatchLedger:
    """Bind admission to the live grant and preserve one original order identity on uncertainty."""

    def __init__(self, sessions: sessionmaker[Session], authority: MainnetAuthorization) -> None:
        self._sessions = sessions
        self._authority = authority
        self._orders = CommandLedger(sessions)

    def existing(self, command: OrderCommand) -> CommandRecord | None:
        _require_entry(command)
        return self._orders.find(command)

    def observe(self, session_id: str, account_ref: str, request_id: str) -> CommandRecord | None:
        """Find the original Mainnet command in the owner scope without acquiring submission authority."""
        identifier(request_id, "request")
        with self._sessions() as session:
            account = session.get(AccountSession, session_id)
            if account is None or (account.environment, account.account_ref) != (
                Environment.MAINNET.value,
                account_ref,
            ):
                return None
            row = session.scalar(mainnet_managed_commands(account).where(ExecutionCommand.request_id == request_id))
            return None if row is None else _record(row)

    def risk_input(self, command: OrderCommand) -> MainnetRiskInput:
        _require_entry(command)
        with self._sessions.begin() as session:
            account, snapshot, grant, now = self._authority.lock_execution(session)
            _check_scope(command, account.account_ref, grant)
            require_resolved_dispatches(session, account)
            book = read_risk_book(session, account.account_ref, snapshot, environment=ReconciliationEnvironment.MAINNET)
            return MainnetRiskInput(grant, book, now)

    def claim(
        self,
        command: OrderCommand,
        source: MainnetRiskInput,
        decision: NativeRiskRecord,
    ) -> CommandRecord:
        _require_entry(command)
        digest_ref(decision.context_fingerprint)
        with self._sessions.begin() as session:
            account, snapshot, grant, now = self._authority.lock_execution(session)
            _check_scope(command, account.account_ref, grant)
            require_resolved_dispatches(session, account)
            if (
                source.grant.sequence != grant.sequence
                or (source.book.reconciliation.generation, source.book.reconciliation.revision)
                != (account.generation, snapshot.revision)
                or decision.policy_fingerprint != grant.preview.limits.risk_policy_digest
                or decision.evaluated_at_ns != source.observed_at_ns
                or decision.evaluated_at_ns > now
                or (decision.allowed and not now < decision.expires_at_ns <= grant.expires_at_ns)
            ):
                raise InvalidTransition("Mainnet admission evidence changed")
            current = read_risk_book(
                session, account.account_ref, snapshot, environment=ReconciliationEnvironment.MAINNET
            )
            if decision.book_version != source.book.version or current.version != source.book.version:
                raise InvalidTransition("Mainnet risk book changed")
            with localcontext(Context(prec=100)):
                approved_notional = command.quantity * decision.reservation_price
            if decision.allowed and approved_notional > grant.preview.limits.max_order_notional_usdt:
                raise InvalidTransition("Mainnet order exceeds the operator grant")
            record = persist_native_decision(session, account, command, decision)
            session.flush()
            session.add(MainnetDispatchBinding(command_id=record.id, grant_sequence=grant.sequence))
            return record

    def handoff(
        self,
        command_id: str,
        live_ready: Callable[[int, int, int], bool],
        send: Callable[[], None],
    ) -> CommandRecord:
        return handoff_mainnet(
            self._sessions, command_id, lambda session: self._valid_claim(session, command_id), live_ready, send
        )

    def _valid_claim(self, session: Session, command_id: str) -> DispatchFence:
        account, snapshot, grant, now = self._authority.lock_execution(session)
        row = session.get(ExecutionCommand, command_id)
        decision = session.get(NativeAdmissionDecision, command_id)
        reservation = session.get(ExecutionReservation, command_id)
        binding = session.get(MainnetDispatchBinding, command_id)
        if row is None or decision is None or reservation is None or binding is None:
            raise InvalidTransition("Mainnet dispatch has no durable claim")
        command = _record(row).command
        _require_entry(command)
        _check_scope(command, account.account_ref, grant)
        if (
            binding.grant_sequence != grant.sequence
            or decision.session_id != account.id
            or decision.account_generation != account.generation
            or decision.reconciliation_revision != snapshot.revision
            or decision.policy_fingerprint != grant.preview.limits.risk_policy_digest
            or not decision.allowed
            or not decision.evaluated_at_ns <= now < decision.expires_at_ns
            or reservation.session_id != account.id
            or reservation.account_generation != account.generation
            or reservation.reconciliation_revision != snapshot.revision
        ):
            raise InvalidTransition("Mainnet native dispatch evidence changed")
        return account, snapshot.revision, min(decision.expires_at_ns, grant.expires_at_ns)

    def discard_unsent(self, command_id: str) -> CommandRecord:
        return discard_unsent_mainnet(self._sessions, command_id, self._authority.lock_account)


def _require_entry(command: OrderCommand) -> None:
    if (
        command.environment is not Environment.MAINNET
        or command.order_type is not OrderType.LIMIT
        or not command.immediate_or_cancel
        or (command.reduce_only and command.expected_position_quantity is None)
    ):
        raise ValueError("Mainnet native strategy command requires a bounded IOC limit command")


def _check_scope(command: OrderCommand, account_ref: str, grant: MainnetActivationReceipt) -> None:
    if command.account_ref != account_ref or command.symbol not in grant.preview.limits.symbols:
        raise InvalidTransition("Mainnet order is outside the operator grant")
