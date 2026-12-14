"""Run an operator-selected offline reinforcement learning study."""

import argparse
from hashlib import sha256
from pathlib import Path

from .bybit_operator_frame import parse_json_object
from .research_files import read_file
from .research_history import HistoricalInput, artifact_json
from .research_parquet import historical_bytes
from .research_rl import RLStudySpec, run_rl_study


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline Double Q-learning and native historical validation")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("schema", help="print the study configuration schema")
    study = commands.add_parser("study", help="run on a sealed historical input")
    study.add_argument("--input", type=Path, required=True)
    study.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "schema":
        print(artifact_json(RLStudySpec.model_json_schema()))
        return
    try:
        raw_settings = read_file(args.spec, 65_536)
        settings = RLStudySpec.model_validate(parse_json_object(raw_settings))
        raw_archive = historical_bytes(args.input)
        job = HistoricalInput.model_validate(parse_json_object(raw_archive))
        report = run_rl_study(job, settings, sha256(raw_archive).hexdigest())
    except (ArithmeticError, OSError, RuntimeError, ValueError):
        parser.error("rl_study_unavailable")
    print(artifact_json(report))
