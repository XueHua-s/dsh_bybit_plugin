"""Serialize control changes and the final native handoff on the selected database."""

import fcntl
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep

from quant_data.commands import InvalidTransition
from quant_data.native_entry_control import EntryControlState, NativeEntryControl
from quant_data.postgres_owner import VENUE_ENTRY_LOCK, OwnerUnavailable, PostgresOwner
from sqlalchemy.engine import Engine

from .local_database_lock import open_database_lock


@dataclass(frozen=True)
class EntryWindow:
    control: NativeEntryControl
    owner: PostgresOwner | None = None

    def require(self) -> None:
        if self.owner is not None:
            self.owner.require()


class BybitEntryGate:
    def __init__(self, database: Path | Engine, control: NativeEntryControl) -> None:
        self._database = database
        self.control = control

    @contextmanager
    def serialized(self, *, wait_seconds: float = 0) -> Iterator[EntryWindow]:
        if not isinstance(self._database, Path):
            try:
                owner = PostgresOwner.acquire(self._database, VENUE_ENTRY_LOCK, wait_seconds=wait_seconds)
            except OwnerUnavailable:
                raise InvalidTransition("entry control lock busy") from None
            with closing(owner), owner.bound_sessions() as sessions:
                yield EntryWindow(self.control.with_sessions(sessions), owner)
            return
        with open_database_lock(self._database, "bybit-entry") as lock:
            deadline = monotonic() + wait_seconds
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if monotonic() >= deadline:
                        raise InvalidTransition("entry control lock busy") from None
                    sleep(0.02)
            yield EntryWindow(self.control)

    @contextmanager
    def opening_window(self, authorized: EntryControlState) -> Iterator[EntryWindow]:
        with self.serialized() as window:
            if authorized.frozen or window.control.state() != authorized:
                raise InvalidTransition("entry control changed since authorization")
            yield window

    @contextmanager
    def stop_window(self, authorized: EntryControlState) -> Iterator[EntryWindow]:
        with self.serialized() as window:
            if authorized.mode != "stop" or window.control.state() != authorized:
                raise InvalidTransition("stop authorization changed")
            yield window
