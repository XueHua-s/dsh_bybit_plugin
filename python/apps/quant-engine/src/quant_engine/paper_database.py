"""Open the compatible database and retain its execution owner until native shutdown."""

import fcntl
from contextlib import ExitStack, nullcontext
from decimal import Decimal

from quant_data.admission_contracts import AccountingModel, SessionSnapshot
from quant_data.admission_store import AdmissionStore
from quant_data.commands import Environment
from quant_data.cycle_receipt_store import CycleReceiptStore
from quant_data.migrations import revision_is_at_least
from quant_data.paper_trial_store import PaperTrialStore
from quant_data.postgres_owner import PAPER_OWNER_LOCK, PostgresOwner
from quant_data.postgres_runtime import postgres_service_engine
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session, sessionmaker

from .local_database_lock import open_database_lock
from .paper_config import PaperDatabaseTarget, PostgresPaperTarget


class PaperDatabase:
    def __init__(self, target: PaperDatabaseTarget) -> None:
        self._owner: PostgresOwner | None = None
        with ExitStack() as resources:
            engine: Engine
            if isinstance(target, PostgresPaperTarget):
                engine = postgres_service_engine(target.service)
                resources.callback(engine.dispose)
                self._owner = PostgresOwner.acquire(engine, PAPER_OWNER_LOCK)
                resources.callback(self._owner.close)
            else:
                path = target.resolve(strict=True)
                if not path.is_file():
                    raise ValueError("pre_migrated_isolated_database_required")
                lock = resources.enter_context(open_database_lock(path, "paper"))
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                engine = create_engine(
                    URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False}
                )
                resources.callback(engine.dispose)
            with engine.connect() as connection:
                if not revision_is_at_least(connection, "0021_paper_equity"):
                    raise ValueError("paper_schema_required")
            self.sessions: sessionmaker[Session] = sessionmaker(engine, expire_on_commit=False)
            self._resources = resources.pop_all()

    def require_owner(self, *, periodic: bool = False) -> None:
        if self._owner is not None:
            self._owner.require(periodic=periodic)

    def trial_journal(self, session_id: str) -> PaperTrialStore:
        """Bind research evidence to this paper database and its live ownership."""
        return PaperTrialStore(self.sessions, session_id, ownership=self._owner)

    def open_session(
        self, session_id: str, owner: str, policy_fingerprint: str, starting_balance: Decimal, opened_at_ms: int
    ) -> SessionSnapshot:
        scope = nullcontext(self.sessions) if self._owner is None else self._owner.bound_sessions()
        with scope as sessions:
            snapshot = AdmissionStore(sessions).open_session(
                Environment.INTERNAL_PAPER,
                session_id,
                session_id,
                owner,
                policy_fingerprint,
                starting_balance,
                AccountingModel.LINEAR_PERPETUAL,
                equity_opened_at_ms=opened_at_ms,
            )
            CycleReceiptStore(sessions).protect_inflight(session_id, owner)
            return snapshot

    def close(self) -> None:
        self._resources.close()
