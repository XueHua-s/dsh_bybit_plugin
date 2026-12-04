"""Isolate native diagnostics from public structured owner output."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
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
