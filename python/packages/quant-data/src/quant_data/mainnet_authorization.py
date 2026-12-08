"""Serialize operator previews, approvals and revocation for one Mainnet account."""

from collections.abc import Callable
from time import time_ns
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from .commands import InvalidTransition, LedgerConflict, identifier
from .mainnet_authorization_contracts import (
    NANOSECONDS,
    MainnetActivationLimits,
    MainnetActivationPreview,
    MainnetActivationReceipt,
    counter,
    digest_ref,
)
from .mainnet_authorization_events import (
    approval_digest,
    lock_mainnet_account,
    record_revocation,
    request_digest,
    require_unused_approval,
)
from .mainnet_authorization_evidence import MAINNET_EVIDENCE_MAX_AGE_NS, check_approval_risk, unmanaged_order_count
from .mainnet_authorization_models import MainnetAuthorizationEvent, MainnetReconciliationFacts
from .mainnet_emergency import require_emergency_resolved
from .models import AccountSession, NativeExecutionEvent, ReconciliationSnapshot

_BARRIERS = ("revoke", "invalidate")


class MainnetAuthorization:
    """Persist approvals from a trusted owner boundary. Receipts alone cannot dispatch."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        account_ref: str,
        limits: MainnetActivationLimits,
        *,
        clock_ns: Callable[[], int] = time_ns,
    ) -> None:
        if not isinstance(limits, MainnetActivationLimits):
            raise TypeError("typed Mainnet activation policy required")
        self._sessions = sessions
        self._session_id = identifier(session_id, "session")
        self._account_ref = identifier(account_ref, "account")
        self._limits = limits
        self._clock = clock_ns

    def prepare(self, request_id: str, duration_seconds: int) -> MainnetActivationPreview:
        """Capture a server-built, time-bounded approval for the current account facts."""
        request = request_digest(request_id)
        if not 0 < counter(duration_seconds) <= self._limits.max_duration_seconds:
            raise ValueError("Mainnet authorization duration exceeds policy")
        with self._sessions.begin() as session:
            account = self.lock_account(session)
            prior = self._request(session, "prepare", request)
            if prior is not None:
                preview = _preview(prior)
                if preview.duration_seconds != duration_seconds or preview.limits != self._limits:
                    raise LedgerConflict("Mainnet authorization request reused with different limits")
                return preview
            now = counter(self._clock())
            snapshot, facts = self._evidence(session, account, now)
            preview = MainnetActivationPreview(
                request,
                account.id,
                account.generation,
                snapshot.revision,
                digest_ref(account.config_fingerprint),
                facts,
                self._native_cursor(session),
                self._limits,
                duration_seconds,
                now,
            )
            counter(preview.approval_expires_at_ns)
            session.add(
                MainnetAuthorizationEvent(
                    session_id=account.id,
                    generation=account.generation,
                    kind="prepare",
                    request_digest=request,
                    preview_json=preview.canonical(),
                    reconciliation_revision=snapshot.revision,
                    occurred_at_ns=now,
                )
            )
            return preview

    def confirm(
        self, request_id: str, preview_digest: str, *, approved_once_ref: str, not_after_ns: int | None = None
    ) -> MainnetActivationReceipt:
        """Record an already-verified one-time operator decision. Never call with Agent-provided proof."""
        request = request_digest(request_id)
        approval = approval_digest(approved_once_ref)
        digest_ref(preview_digest)
        with self._sessions.begin() as session:
            account = self.lock_account(session)
            prepared = self._request(session, "prepare", request)
            if prepared is None:
                raise InvalidTransition("Mainnet activation was not prepared")
            preview = _preview(prepared)
            if preview.digest != preview_digest:
                raise LedgerConflict("Mainnet approval digest mismatch")
            prior = self._request(session, "grant", request)
            if prior is not None:
                if prior.approval_digest != approval:
                    raise LedgerConflict("Mainnet approval request was already consumed")
                return self._receipt(prior, preview)
            require_unused_approval(session, approval)
            now = counter(self._clock())
            if not preview.prepared_at_ns <= now < preview.approval_expires_at_ns:
                raise InvalidTransition("Mainnet approval window expired")
            if (
                preview.generation != account.generation
                or preview.account_config_digest != account.config_fingerprint
                or preview.limits != self._limits
                or self._latest_sequence(session, account.generation, (*_BARRIERS, "grant")) >= prepared.sequence
            ):
                raise InvalidTransition("Mainnet approval scope changed")
            snapshot, facts = self._evidence(session, account, now)
            if facts != preview.facts_digest or not self._unchanged_since(session, preview):
                raise InvalidTransition("Mainnet approval account facts changed")
            expires_at_ns = counter(now + preview.duration_seconds * NANOSECONDS)
            if not_after_ns is not None and expires_at_ns > counter(not_after_ns):
                raise InvalidTransition("Mainnet approval exceeds operator launch window")
            grant = MainnetAuthorizationEvent(
                session_id=account.id,
                generation=account.generation,
                kind="grant",
                request_digest=request,
                approval_digest=approval,
                reconciliation_revision=snapshot.revision,
                occurred_at_ns=now,
            )
            session.add(grant)
            session.flush()
            return self._receipt(grant, preview)

    def revoke(self, request_id: str) -> int:
        """Fence pending and confirmed decisions, including after a restart."""
        with self._sessions.begin() as session:
            account = self.lock_account(session)
            revocation, _ = record_revocation(session, account, request_id, counter(self._clock()))
            return revocation.sequence

    def current(self) -> MainnetActivationReceipt | None:
        """Observe a durably effective grant. The owner must also verify its live transport fence."""
        with self._sessions.begin() as session:
            account = self.lock_account(session)
            try:
                receipt, _ = self._active_evidence(session, account, counter(self._clock()))
            except InvalidTransition:
                return None
            return receipt

    def lock_execution(
        self, session: Session
    ) -> tuple[AccountSession, ReconciliationSnapshot, MainnetActivationReceipt, int]:
        """Revalidate the current grant while acquiring the account write fence."""
        account = self.lock_account(session)
        now = counter(self._clock())
        receipt, snapshot = self._active_evidence(session, account, now)
        return account, snapshot, receipt, now

    def _active_evidence(
        self, session: Session, account: AccountSession, now: int
    ) -> tuple[MainnetActivationReceipt, ReconciliationSnapshot]:
        barrier = self._latest_sequence(session, account.generation, _BARRIERS)
        grant = session.scalar(
            select(MainnetAuthorizationEvent)
            .where(
                MainnetAuthorizationEvent.session_id == account.id,
                MainnetAuthorizationEvent.generation == account.generation,
                MainnetAuthorizationEvent.kind == "grant",
                MainnetAuthorizationEvent.sequence > barrier,
            )
            .order_by(MainnetAuthorizationEvent.sequence.desc())
            .limit(1)
        )
        if grant is None or grant.request_digest is None:
            raise InvalidTransition("Mainnet execution grant inactive")
        prepared = self._request(session, "prepare", grant.request_digest)
        if prepared is None:
            raise InvalidTransition("Mainnet execution grant inactive")
        preview = _preview(prepared)
        receipt = self._receipt(grant, preview)
        if (
            not receipt.confirmed_at_ns <= now < receipt.expires_at_ns
            or preview.generation != account.generation
            or preview.account_config_digest != account.config_fingerprint
            or preview.limits != self._limits
        ):
            raise InvalidTransition("Mainnet execution grant inactive")
        snapshot, _ = self._evidence(session, account, now)
        return receipt, snapshot

    def lock_account(self, session: Session) -> AccountSession:
        return lock_mainnet_account(session, self._session_id, self._account_ref)

    def _evidence(self, session: Session, account: AccountSession, now: int) -> tuple[ReconciliationSnapshot, str]:
        evidence = session.execute(
            select(ReconciliationSnapshot, MainnetReconciliationFacts.digest)
            .join(
                MainnetReconciliationFacts,
                (MainnetReconciliationFacts.session_id == ReconciliationSnapshot.session_id)
                & (MainnetReconciliationFacts.revision == ReconciliationSnapshot.revision),
            )
            .where(
                ReconciliationSnapshot.session_id == account.id,
                ReconciliationSnapshot.generation == account.generation,
                ReconciliationSnapshot.revision == account.reconciliation_revision,
                ReconciliationSnapshot.complete == 1,
            )
        ).one_or_none()
        if evidence is None:
            raise InvalidTransition("complete Mainnet approval evidence required")
        snapshot, facts = evidence
        if facts is None or not 0 <= now - snapshot.observed_at_ns <= MAINNET_EVIDENCE_MAX_AGE_NS:
            raise InvalidTransition("fresh Mainnet approval evidence required")
        fenced = session.scalar(
            select(MainnetAuthorizationEvent.sequence)
            .where(
                MainnetAuthorizationEvent.session_id == account.id,
                MainnetAuthorizationEvent.generation == account.generation,
                MainnetAuthorizationEvent.kind == "invalidate",
                MainnetAuthorizationEvent.reconciliation_revision >= snapshot.revision,
            )
            .limit(1)
        )
        if fenced is not None:
            raise InvalidTransition("Mainnet approval needs post-protection evidence")
        require_emergency_resolved(session, account, snapshot)
        if unmanaged_order_count(session, account, snapshot):
            raise InvalidTransition("Mainnet unmanaged orders still require reconciliation")
        try:
            check_approval_risk(
                snapshot.wallet_json,
                snapshot.positions_json,
                snapshot.orders_json,
                self._limits.symbols,
                self._limits.minimum_available_margin_usdt,
            )
        except (TypeError, ValueError):
            raise InvalidTransition("Mainnet approval risk evidence unavailable") from None
        return snapshot, digest_ref(facts)

    def _unchanged_since(self, session: Session, preview: MainnetActivationPreview) -> bool:
        if self._native_cursor(session) != preview.native_event_cursor:
            return False
        changed = session.scalar(
            select(MainnetReconciliationFacts.revision)
            .where(
                MainnetReconciliationFacts.session_id == preview.session_id,
                MainnetReconciliationFacts.revision > preview.reconciliation_revision,
                or_(
                    MainnetReconciliationFacts.digest.is_(None),
                    MainnetReconciliationFacts.digest != preview.facts_digest,
                ),
            )
            .limit(1)
        )
        return changed is None

    def _native_cursor(self, session: Session) -> int:
        return (
            session.scalar(
                select(func.max(NativeExecutionEvent.id)).where(NativeExecutionEvent.session_id == self._session_id)
            )
            or 0
        )

    def _latest_sequence(self, session: Session, generation: int, kinds: tuple[str, ...]) -> int:
        return (
            session.scalar(
                select(func.max(MainnetAuthorizationEvent.sequence)).where(
                    MainnetAuthorizationEvent.session_id == self._session_id,
                    MainnetAuthorizationEvent.generation == generation,
                    MainnetAuthorizationEvent.kind.in_(kinds),
                )
            )
            or 0
        )

    def _request(
        self, session: Session, kind: Literal["prepare", "grant"], digest: str
    ) -> MainnetAuthorizationEvent | None:
        return session.scalar(
            select(MainnetAuthorizationEvent).where(
                MainnetAuthorizationEvent.session_id == self._session_id,
                MainnetAuthorizationEvent.kind == kind,
                MainnetAuthorizationEvent.request_digest == digest,
            )
        )

    @staticmethod
    def _receipt(event: MainnetAuthorizationEvent, preview: MainnetActivationPreview) -> MainnetActivationReceipt:
        return MainnetActivationReceipt(event.sequence, preview, event.reconciliation_revision, event.occurred_at_ns)


def _preview(row: MainnetAuthorizationEvent) -> MainnetActivationPreview:
    if row.preview_json is None:
        raise InvalidTransition("Mainnet authorization preview unavailable")
    preview = MainnetActivationPreview.parse(row.preview_json)
    if (
        preview.request_digest,
        preview.session_id,
        preview.generation,
        preview.reconciliation_revision,
        preview.prepared_at_ns,
    ) != (row.request_digest, row.session_id, row.generation, row.reconciliation_revision, row.occurred_at_ns):
        raise InvalidTransition("Mainnet authorization preview evidence differs")
    return preview
