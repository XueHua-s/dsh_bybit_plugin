"""Read the most recent Mainnet position exit approval and execution outcome."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandState, decimal_text
from .mainnet_authorization_models import MainnetExitApproval, MainnetExitDispatch, MainnetExitDraft
from .mainnet_position_exit import _preview
from .models import AccountSession, ExecutionCommand


@dataclass(frozen=True)
class MainnetExitProgress:
    sequence: int
    request_id: str
    symbol: str
    expires_at_ns: int
    command_state: CommandState | None
    filled_quantity: str | None


def latest_position_exit(
    sessions: sessionmaker[Session], session_id: str, account_ref: str
) -> MainnetExitProgress | None:
    with sessions() as session:
        found = session.execute(
            select(MainnetExitApproval, MainnetExitDraft, ExecutionCommand)
            .select_from(MainnetExitApproval)
            .join(MainnetExitDraft, MainnetExitDraft.id == MainnetExitApproval.draft_id)
            .join(AccountSession, AccountSession.id == MainnetExitDraft.session_id)
            .outerjoin(
                MainnetExitDispatch, MainnetExitDispatch.approval_sequence == MainnetExitApproval.revocation_sequence
            )
            .outerjoin(ExecutionCommand, ExecutionCommand.id == MainnetExitDispatch.command_id)
            .where(
                AccountSession.id == session_id,
                AccountSession.environment == "mainnet",
                AccountSession.account_ref == account_ref,
            )
            .order_by(MainnetExitApproval.revocation_sequence.desc())
            .limit(1)
        ).one_or_none()
        if found is None:
            return None
        approval, draft, command = found
        return MainnetExitProgress(
            approval.revocation_sequence,
            draft.request_id,
            _preview(draft).command.symbol,
            approval.expires_at_ns,
            None if command is None else CommandState(command.state),
            None if command is None else decimal_text(Decimal(command.cumulative_filled)),
        )
