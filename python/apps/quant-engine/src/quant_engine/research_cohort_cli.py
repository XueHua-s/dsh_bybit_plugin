"""Commands for freezing and replaying a prospective multi-symbol cohort."""

import argparse
from collections.abc import Callable
from pathlib import Path

from .bybit_operator_frame import parse_json_object
from .instrument_catalog import InstrumentCatalog
from .research_cohort import (
    MAX_COHORT_MEMBERS,
    CohortArchive,
    CohortEvidenceError,
    CohortStudySpec,
    FrozenCohort,
    collect_cohort,
    freeze_cohort,
    replay_cohort,
)
from .research_files import read_file
from .research_history import HistoricalInput
from .research_parquet import historical_bytes
from .research_venue_archive import MAX_ARCHIVE_BYTES

COHORT_ACTIONS = frozenset({"cohort-schema", "cohort-freeze", "cohort-collect", "cohort-replay"})
_MAX_PLAN_BYTES = 256 * 1024


def add_cohort_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    add_parser("cohort-schema", help="print the prospective cohort spec JSON Schema")
    freeze = add_parser("cohort-freeze", help="seal an observed Testnet roster and fixed study spec")
    freeze.add_argument("--spec", type=Path, required=True)
    freeze.add_argument("--output", type=Path, required=True)
    collect = add_parser("cohort-collect", help="seal all public market archives after the planned close")
    collect.add_argument("--cohort", type=Path, required=True)
    collect.add_argument("--output", type=Path, required=True)
    replay = add_parser("cohort-replay", help="compare the complete frozen cohort offline in Nautilus")
    replay.add_argument("--cohort", type=Path, required=True)
    data = replay.add_mutually_exclusive_group(required=True)
    data.add_argument("--archive", type=Path, help="sealed JSON from cohort-collect")
    data.add_argument("--input", action="append", type=Path, help="one verified historical JSON or Parquet per member")


def cohort_command(args: argparse.Namespace) -> dict[str, object]:
    if args.action == "cohort-schema":
        return CohortStudySpec.model_json_schema()
    if args.action == "cohort-freeze":
        spec = CohortStudySpec.model_validate(parse_json_object(read_file(args.spec, _MAX_PLAN_BYTES)))
        return freeze_cohort(spec, args.output, InstrumentCatalog())
    cohort = FrozenCohort.model_validate(parse_json_object(read_file(args.cohort, _MAX_PLAN_BYTES)))
    if args.action == "cohort-collect":
        return collect_cohort(cohort, args.output)
    if args.archive is not None:
        archive = CohortArchive.model_validate(parse_json_object(read_file(args.archive, MAX_ARCHIVE_BYTES)))
        if archive.cohort_sha256 != cohort.artifact_sha256:
            raise CohortEvidenceError("cohort_archive_scope_mismatch")
        return replay_cohort(cohort, archive.series)
    if not 1 <= len(args.input) <= MAX_COHORT_MEMBERS:
        raise CohortEvidenceError("cohort_members_incomplete_or_substituted")
    return replay_cohort(
        cohort, [HistoricalInput.model_validate(parse_json_object(historical_bytes(path))) for path in args.input]
    )
