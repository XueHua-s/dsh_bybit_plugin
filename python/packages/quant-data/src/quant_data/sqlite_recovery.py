"""Restore a verified offline SQLite backup to a new recovery database."""

import argparse
import os
import re
import shutil
import tempfile
from pathlib import Path

from .sqlite_snapshot import assert_integrity, reject_sidecars, sha256


def restore_sqlite(backup: Path, destination: Path, expected_sha256: str) -> Path:
    """Publish a complete recovery copy without replacing any existing file."""
    if re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256) is None:
        raise ValueError("backup checksum must be a 64-digit SHA-256")
    source = backup.expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("SQLite backup must be a regular file")

    destination = destination.expanduser()
    target = destination.parent.resolve(strict=True) / destination.name
    if os.path.lexists(target):
        raise FileExistsError("choose a new recovery database path")
    reject_sidecars(source)
    reject_sidecars(target)

    with tempfile.TemporaryDirectory(prefix=".sqlite-restore-", dir=target.parent) as working:
        with tempfile.NamedTemporaryFile(dir=working, delete=False) as output, source.open("rb") as input_file:
            shutil.copyfileobj(input_file, output)
            output.flush()
            os.fsync(output.fileno())
            staged = Path(output.name)
        if sha256(staged) != expected_sha256.lower():
            raise ValueError("SQLite backup checksum mismatch")
        assert_integrity(staged)
        reject_sidecars(source)
        reject_sidecars(target)
        os.link(staged, target)
        return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="offline SQLite backup file")
    parser.add_argument("destination", type=Path, help="new recovery database path")
    parser.add_argument("--sha256", required=True, help="backup checksum from the migration receipt")
    args = parser.parse_args()
    try:
        recovered = restore_sqlite(args.backup, args.destination, args.sha256)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"SQLite recovery failed: {error}\n")
    print(f"Restored {recovered} sha256={args.sha256.lower()}")


if __name__ == "__main__":
    main()
