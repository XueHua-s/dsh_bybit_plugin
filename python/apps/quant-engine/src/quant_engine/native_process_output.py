"""Isolate native diagnostics from public structured owner output."""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Condition, Thread
from typing import TextIO


@contextmanager
def sanitized_native_output() -> Iterator[tuple[TextIO, TextIO]]:
    """Keep native Rust/Cython diagnostics off the operator's status streams."""
    with (
        os.fdopen(os.dup(1), "w", encoding="utf-8") as status,
        os.fdopen(os.dup(2), "w", encoding="utf-8") as errors,
        open(os.devnull, "wb") as sink,
    ):
        try:
            os.dup2(sink.fileno(), 1)
            os.dup2(sink.fileno(), 2)
            yield status, errors
        finally:
            os.dup2(status.fileno(), 1)
            os.dup2(errors.fileno(), 2)


@contextmanager
def threaded_status_output(output: TextIO) -> Iterator[Callable[[str], None]]:
    """Keep the latest pending status when an operator's output consumer stalls."""
    descriptor = os.dup(output.fileno())
    updated = Condition()
    pending: bytes | None = None
    closing = False

    def write() -> None:
        nonlocal pending
        try:
            while True:
                with updated:
                    while pending is None and not closing:
                        updated.wait()
                    if pending is None:
                        return
                    remaining = memoryview(pending)
                    pending = None
                while remaining:
                    written = os.write(descriptor, remaining)
                    if written == 0:
                        return
                    remaining = remaining[written:]
        except OSError:
            # The control loop and protected shutdown remain available after an output failure.
            return
        finally:
            os.close(descriptor)

    def publish(line: str) -> None:
        nonlocal pending
        with updated:
            pending = (line + "\n").encode("utf-8")
            updated.notify()

    # The writer owns its descriptor and uses raw writes so blocked output cannot hold a Python I/O lock at exit.
    writer = Thread(target=write, name="mainnet-status-output", daemon=True)
    try:
        writer.start()
    except RuntimeError:
        os.close(descriptor)
        raise
    try:
        yield publish
    finally:
        with updated:
            closing = True
            updated.notify()
        writer.join(timeout=0.5)
