"""Reproduce installed-default evidence before an immutable executable approval."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from quant_data.paper_trial_store import PaperTrialStore
from sqlalchemy.orm import Session, sessionmaker

from .bybit_database import open_bybit_database
from .research_candidate_review import positive_paper_fills
from .research_economics import native_economics
from .research_evaluation import EvaluationReport
from .research_history import HistoricalReplay
from .research_strategy_api import load_strategy_datasets


@contextmanager
def paper_review_journal(
    target: Path | str | None,
    session: str | None,
    sessions: sessionmaker[Session],
) -> Iterator[PaperTrialStore | None]:
    """Read prospective proof from the approval ledger or an explicit research ledger."""
    if session is None:
        yield None
    elif target is None:
        yield PaperTrialStore(sessions, session)
    else:
        with open_bybit_database(target) as source:
            yield PaperTrialStore(sessionmaker(source.engine), session)


def verify_default_archive(report: EvaluationReport, archive: Path) -> None:
    """Bind approval to native measurements, rather than a caller's claimed controls."""
    ((job, _),) = load_strategy_datasets([archive])
    replay = HistoricalReplay(job, report.strategy_id)
    if report.dataset_version != job.dataset_version:
        raise ValueError("strategy_economics_archive_mismatch")
    actual = native_economics(job, [window for window, _ in replay.measure_partitions()])
    if actual != report.economics:
        raise ValueError("strategy_economics_native_replay_mismatch")


def verify_default_paper(report: EvaluationReport, digest: str, journal: PaperTrialStore) -> None:
    """Verify the sealed prospective journal and its approved native simulated fills."""
    status, evidence, paper = journal.status(), journal.evidence(), report.paper
    rows = evidence["events"]
    source_digest = sha256(report.model_copy(update={"paper": None}).canonical_json().encode("ascii")).hexdigest()
    if (
        paper is None
        or status.get("state") != "complete"
        or status.get("evaluation_sha256") != digest
        or status.get("source_evaluation_sha256") != source_digest
        or evidence.get("paper_evidence_sha256") != paper.artifact_sha256
        or status.get("paper_evidence_sha256") != paper.artifact_sha256
        or not isinstance(rows, list)
        or not rows
        or rows[0][0] != "started"
    ):
        raise ValueError("strategy_paper_journal_mismatch")
    binding = json.loads(rows[0][2])
    for key in ("symbol", "strategy_id", "version", "implementation_sha256", "defaults_sha256"):
        if binding.get(key) != getattr(report, key):
            raise ValueError("strategy_paper_scope_mismatch")
    fills = positive_paper_fills(rows)
    samples = [json.loads(row[2]) for row in rows if row[0] == "sample"]
    cash = Decimal(binding["starting_balance"])
    equities = [cash, *(Decimal(sample["equity"]) for sample in samples)]
    peak, drawdown = cash, Decimal(0)
    for equity in equities:
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
    if (
        len(fills) != paper.trades
        or not journal.candidate_fills(fills)
        or len(samples) != paper.samples
        or paper.net_return != float(equities[-1] / cash - 1)
        or paper.max_drawdown != float(drawdown)
        or paper.start_ms != int(samples[0]["quote"]["timestamp_ns"]) // 1_000_000
        or paper.end_ms != int(samples[-1]["quote"]["timestamp_ns"]) // 1_000_000
    ):
        raise ValueError("strategy_paper_native_fills_mismatch")
