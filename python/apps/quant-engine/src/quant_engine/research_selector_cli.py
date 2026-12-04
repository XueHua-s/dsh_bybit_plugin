"""Account-free, offline selector comparison commands on sealed local inputs."""

import argparse
from collections.abc import Callable
from pathlib import Path

from .bybit_operator_frame import parse_json_object
from .research_files import read_file
from .research_history import HistoricalInput
from .research_parquet import historical_bytes
from .research_selector_spec import MAX_STUDY_INPUTS, FrozenSelectorStudy, SelectorStudySpec, freeze_selector_study
from .research_selector_study import run_selector_study

SELECTOR_STUDY_ACTIONS = frozenset({"selector-study-schema", "selector-study-freeze", "selector-study-replay"})


def add_selector_study_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    add_parser("selector-study-schema", help="print the offline research-only selector study declaration schema")
    freeze = add_parser("selector-study-freeze", help="seal a complete retrospective selector comparison")
    freeze.add_argument("--spec", required=True, type=Path)
    freeze.add_argument("--output", required=True, type=Path)
    replay = add_parser("selector-study-replay", help="replay the deployed selector offline without account authority")
    replay.add_argument("--study", required=True, type=Path)
    for parser in (freeze, replay):
        parser.add_argument("--input", required=True, action="append", type=Path)


def selector_study_command(args: argparse.Namespace) -> dict[str, object]:
    if args.action == "selector-study-schema":
        return SelectorStudySpec.model_json_schema()
    if not 1 <= len(args.input) <= MAX_STUDY_INPUTS:
        raise ValueError("selector_study_input_count_invalid")
    jobs = [HistoricalInput.model_validate(parse_json_object(historical_bytes(path))) for path in args.input]
    if args.action == "selector-study-freeze":
        spec = SelectorStudySpec.model_validate(parse_json_object(read_file(args.spec, 131_072)))
        return freeze_selector_study(spec, jobs, args.output)
    frozen = FrozenSelectorStudy.model_validate(parse_json_object(read_file(args.study, 131_072)))
    return run_selector_study(frozen, jobs)
