"""Read operator-selected, bounded research artifacts without following a final symlink."""

import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_file(path: Path, maximum_bytes: int) -> bytes:
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("strategy_evaluation_file_required")
        data = source.read(maximum_bytes + 1)
    if len(data) > maximum_bytes:
        raise ValueError("strategy_evaluation_size")
    return data


def publish_file_once(destination: Path, encoded: bytes) -> None:
    """Publish an owner-private artifact atomically at an unused name."""
    with NamedTemporaryFile(dir=destination.parent, prefix=".research-archive-", delete=False) as staging:
        staged = Path(staging.name)
        try:
            staging.write(encoded)
            staging.flush()
            os.fsync(staging.fileno())
            os.link(staged, destination, follow_symlinks=False)
        finally:
            staged.unlink()
