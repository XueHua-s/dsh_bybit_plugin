"""Capture unsigned margin evidence and run a separate offline study."""

import argparse
from hashlib import sha256
from pathlib import Path

from .bybit_operator_frame import parse_json_object
from .research_files import publish_file_once, read_file
from .research_history import HistoricalInput, _decimal, artifact_json
from .research_margin import MarginEvidence, capture_margin_evidence, replay_margin_scenario
from .research_parquet import historical_bytes


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture or replay an offline USDT margin scenario")
    commands = parser.add_subparsers(dest="action", required=True)
    capture = commands.add_parser("capture", help="archive unsigned Testnet mark prices and current tiers")
    capture.add_argument("--input", type=Path, required=True)
    capture.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("replay", help="compare a one-times baseline and the requested leverage")
    replay.add_argument("--input", type=Path, required=True)
    replay.add_argument("--margin-evidence", type=Path, required=True)
    replay.add_argument("--strategy-id", required=True)
    replay.add_argument("--leverage", type=_decimal, required=True)
    args = parser.parse_args()
    try:
        archive = historical_bytes(args.input)
        dataset_sha256 = sha256(archive).hexdigest()
        job = HistoricalInput.model_validate(parse_json_object(archive))
        if args.action == "capture":
            snapshot = capture_margin_evidence(job, dataset_sha256)
            publish_file_once(args.output, (artifact_json(snapshot.model_dump(mode="json")) + "\n").encode())
            print(artifact_json({"mark_count": len(snapshot.mark_opens), "tier_count": len(snapshot.tiers)}))
            return
        document = read_file(args.margin_evidence, 1_048_576)
        evidence = MarginEvidence.model_validate(parse_json_object(document))
        report = replay_margin_scenario(
            job, evidence, dataset_sha256, sha256(document).hexdigest(), args.strategy_id, args.leverage
        )
    except (ArithmeticError, OSError, RuntimeError, ValueError):
        parser.error("historical_margin_study_unavailable")
    print(artifact_json(report))
