"""Configure, own and inspect one periodic model-review worker."""

import argparse
import fcntl
import signal
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from threading import Event

from quant_data.model_evidence_store import ModelEvidenceStore
from quant_data.postgres_owner import PostgresOwner
from sqlalchemy.engine import Engine

from .bybit_operator_frame import parse_json_object
from .local_database_lock import open_database_lock
from .research_files import read_file
from .research_model_schedule import ModelReviewSchedule, ModelScheduleSpec
from .research_model_schedule_status import ScheduleWorkerStatus
from .research_parquet import historical_bytes
from .research_testnet_feedback import TestnetFeedbackObserver


def add_model_schedule_commands(
    add_parser: Callable[..., argparse.ArgumentParser],
    add_storage: Callable[[argparse.ArgumentParser], None],
) -> None:
    add_parser("model-schedule-schema", help="print the periodic model review JSON Schema")
    schedule = add_parser("model-schedule", help="run or inspect a scheduled Testnet model review")
    add_storage(schedule)
    schedule.add_argument("--spec", type=Path, required=True)
    schedule.add_argument("--template", type=Path, help="exact training archive for the registered model")
    schedule.add_argument("--status-directory", type=Path, help="owner-private directory for watch process status")
    schedule.add_argument("--testnet-observation-socket", type=Path, help="private Testnet owner observation socket")
    schedule.add_argument(
        "--testnet-observation-origin", default="http://127.0.0.1:8767", help="Testnet loopback owner URL"
    )
    mode = schedule.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true", help="process due windows until interrupted")
    mode.add_argument("--status", action="store_true", help="read the next due window from retained evidence")
    mode.add_argument("--input-at", type=int, help="export the exact archived input at this UTC end in milliseconds")
    mode.add_argument("--review-at", type=int, help="read the recorded review receipt at this UTC end in milliseconds")


def model_schedule_command(
    args: argparse.Namespace,
    database: Path | Engine,
    store: ModelEvidenceStore,
    emit: Callable[[dict[str, object]], None],
) -> dict[str, object] | bytes:
    spec = ModelScheduleSpec.model_validate(parse_json_object(read_file(args.spec, 65_536)))
    key = spec.digest()
    status = None
    if args.status_directory is not None:
        if not (args.watch or args.status):
            raise ValueError("scheduled_worker_status_requires_watch_or_status")
        status = ScheduleWorkerStatus(args.status_directory, key)
    if args.input_at is not None:
        return store.scheduled_input(key, args.input_at)
    if args.review_at is not None:
        return asdict(store.scheduled_review(key, args.review_at))
    if args.status:
        progress = ModelReviewSchedule(spec, store).status()
        if status is not None:
            progress["worker"] = status.read()
        return progress
    if args.template is None:
        raise ValueError("scheduled_model_template_required")
    template = historical_bytes(args.template)
    observer = None
    if args.testnet_observation_socket is not None:
        observer = TestnetFeedbackObserver(args.testnet_observation_socket, args.testnet_observation_origin)
    stop = Event()

    def halt(_signal: int, _frame: object) -> None:
        stop.set()

    with ExitStack() as resources:
        owner = None
        if isinstance(database, Path):
            lock = resources.enter_context(open_database_lock(database, f"model-review-{key}"))
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            # Reserve a lock namespace for model schedules and keep 56 bits of policy identity.
            owner = PostgresOwner.acquire(database, (0x60000000 | int(key[:7], 16), int(key[7:14], 16)))
            resources.callback(owner.close)
        schedule = ModelReviewSchedule(
            spec, store, ownership=owner, read_testnet_feedback=None if observer is None else observer.read
        )
        signals = {signum: signal.signal(signum, halt) for signum in (signal.SIGINT, signal.SIGTERM)}
        try:
            return schedule.execute(
                template,
                watch=args.watch,
                stop=stop,
                emit=emit,
                report_progress=None if status is None else status.record,
            )
        finally:
            for signum, handler in signals.items():
                signal.signal(signum, handler)
