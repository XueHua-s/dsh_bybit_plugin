"""Shared Mainnet account write fence and operator journal primitives."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .commands import InvalidTransition, LedgerConflict, fingerprint, identifier
from .mainnet_authorization_models import MainnetAuthorizationEvent, MainnetEmergencyApproval, MainnetExitApproval
from .models import AccountSession


def lock_mainnet_account(session: Session, session_id: str, account_ref: str) -> AccountSession:
    account = session.scalar(
        update(AccountSession)
        .where(
            AccountSession.id == session_id,
            AccountSession.account_ref == account_ref,
            AccountSession.environment == "mainnet",
            AccountSession.category == "linear",
        )
        .values(generation=AccountSession.generation)
        .returning(AccountSession)
    )
    if account is None:
        raise InvalidTransition("Mainnet authorization account unavailable")
    return account


def approval_digest(reference: str) -> str:
    return fingerprint("mainnet-approval:" + identifier(reference, "approval reference"))


def require_unused_approval(session: Session, digest: str) -> None:
    if (
        session.scalar(
            select(MainnetAuthorizationEvent.sequence).where(MainnetAuthorizationEvent.approval_digest == digest)
        )
        is not None
        or session.scalar(
            select(MainnetExitApproval.revocation_sequence).where(MainnetExitApproval.approval_digest == digest)
        )
        is not None
        or session.scalar(
            select(MainnetEmergencyApproval.revocation_sequence).where(
                MainnetEmergencyApproval.approval_digest == digest
            )
        )
        is not None
    ):
        raise LedgerConflict("Mainnet operator approval was already consumed")


def record_revocation(
    session: Session, account: AccountSession, request_id: str, now_ns: int
) -> tuple[MainnetAuthorizationEvent, bool]:
    request = request_digest(request_id)
    prior = session.scalar(
        select(MainnetAuthorizationEvent).where(
            MainnetAuthorizationEvent.session_id == account.id,
            MainnetAuthorizationEvent.kind == "revoke",
            MainnetAuthorizationEvent.request_digest == request,
        )
    )
    if prior is not None:
        return prior, False
    revocation = MainnetAuthorizationEvent(
        session_id=account.id,
        generation=account.generation,
        kind="revoke",
        request_digest=request,
        reconciliation_revision=account.reconciliation_revision,
        occurred_at_ns=now_ns,
    )
    session.add(revocation)
    session.flush()
    return revocation, True


def request_digest(request_id: str) -> str:
    return fingerprint("mainnet-request:" + identifier(request_id, "request"))


def latest_mainnet_control(session: Session, account: AccountSession) -> MainnetAuthorizationEvent | None:
    return session.scalar(
        select(MainnetAuthorizationEvent)
        .where(
            MainnetAuthorizationEvent.session_id == account.id,
            MainnetAuthorizationEvent.generation == account.generation,
            MainnetAuthorizationEvent.kind.in_(("revoke", "grant", "invalidate")),
        )
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )
