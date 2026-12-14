"""Publish and inspect a local research worker without treating telemetry as a ledger."""

import os
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time_ns
from typing import Annotated, Literal

import psutil
from pydantic import BaseModel, ConfigDict, Field

from .research_evaluation import Digest
from .research_files import read_file

WATCH_POLL_SECONDS = 60
_STALE_AFTER_MS = WATCH_POLL_SECONDS * 3 * 1000
_Clock = Annotated[int, Field(gt=0, le=2**53 - 1)]
_WindowTime = Annotated[int, Field(gt=0, le=2**63 - 1)]
_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]
type ScheduleWorkerPhase = Literal["waiting", "collecting", "reviewing", "retry", "stopped"]


class _Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1] = 1
    schedule_sha256: Digest
    pid: Annotated[int, Field(gt=0, le=2**31 - 1)]
    process_started_at_ms: _Clock
    observed_at_ms: _Clock
    phase: ScheduleWorkerPhase
    next_end_ms: _WindowTime
    ready_at_ms: _WindowTime
    rss_bytes: _Counter
    cpu_seconds: _Seconds


class ScheduleWorkerStatus:
    """A bounded observation of the process holding a schedule's existing write lock."""

    def __init__(self, directory: Path, schedule_sha256: str) -> None:
        metadata = directory.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.geteuid() or metadata.st_mode & 0o077:
            raise ValueError("scheduled_worker_status_directory_invalid")
        self._directory = directory.resolve(strict=True)
        self._schedule = schedule_sha256
        self._path = self._directory / f"model-review-{schedule_sha256}.json"
        self._process = psutil.Process()
        self._write_failed = False

    def record(self, phase: ScheduleWorkerPhase, next_end_ms: int, ready_at_ms: int) -> None:
        try:
            cpu = self._process.cpu_times()
            observation = _Observation(
                schedule_sha256=self._schedule,
                pid=self._process.pid,
                process_started_at_ms=_started_at_ms(self._process),
                observed_at_ms=_now_ms(),
                phase=phase,
                next_end_ms=next_end_ms,
                ready_at_ms=ready_at_ms,
                rss_bytes=self._process.memory_info().rss,
                cpu_seconds=cpu.user + cpu.system,
            )
            with NamedTemporaryFile(dir=self._directory, prefix=".model-review-", delete_on_close=False) as target:
                target.write(observation.model_dump_json().encode("ascii"))
                target.flush()
                os.replace(target.name, self._path)
        except (OSError, psutil.Error):
            if not self._write_failed:
                print("Research worker observation could not be written", file=sys.stderr, flush=True)
            self._write_failed = True
        else:
            self._write_failed = False

    def read(self) -> dict[str, object]:
        try:
            observation = _Observation.model_validate_json(read_file(self._path, 4096))
        except (OSError, ValueError):
            return {"state": "unavailable"}
        if observation.schedule_sha256 != self._schedule:
            return {"state": "unavailable"}
        age = _now_ms() - observation.observed_at_ms
        if observation.phase == "stopped":
            state = "stopped"
        elif not 0 <= age <= _STALE_AFTER_MS or not _same_process(observation):
            state = "stale"
        else:
            state = "retrying" if observation.phase == "retry" else "running"
        return {"state": state, **observation.model_dump(mode="json")}


def _now_ms() -> int:
    return time_ns() // 1_000_000


def _started_at_ms(process: psutil.Process) -> int:
    return int(process.create_time() * 1000)


def _same_process(observation: _Observation) -> bool:
    try:
        process = psutil.Process(observation.pid)
        return _started_at_ms(process) == observation.process_started_at_ms and process.status() not in {
            psutil.STATUS_ZOMBIE,
            psutil.STATUS_DEAD,
            psutil.STATUS_STOPPED,
        }
    except psutil.Error:
        return False
