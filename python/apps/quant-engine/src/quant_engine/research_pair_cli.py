"""Bind two-contract studies to the local research CLI."""

import argparse
from collections.abc import Callable
from pathlib import Path

from .bybit_operator_frame import parse_json_object
from .research_files import read_file

PAIR_ACTIONS = frozenset({"pair-capture", "pair-capture-schema", "pair-replay", "pair-replay-schema"})


def add_pair_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    capture = add_parser("pair-capture", help="seal two aligned public Testnet candle and funding series")
    capture.add_argument("--spec", required=True, type=Path)
    capture.add_argument("--output", required=True, type=Path)
    add_parser("pair-capture-schema", help="print the public two-contract capture JSON Schema")
    replay = add_parser("pair-replay", help="study a historical two-contract spread with native orders")
    replay.add_argument("--input", required=True, type=Path)
    add_parser("pair-replay-schema", help="print the two-contract replay input JSON Schema")


def pair_command(args: argparse.Namespace) -> dict[str, object]:
    from .research_pair import PairReplayInput, run_pair_study

    if args.action in {"pair-capture", "pair-capture-schema"}:
        from .research_pair_capture import PairCaptureSpec, capture_pair

        if args.action == "pair-capture-schema":
            return PairCaptureSpec.model_json_schema()
        spec = read_file(args.spec, 65_536)
        parse_json_object(spec)
        return capture_pair(PairCaptureSpec.model_validate_json(spec), args.output)
    if args.action == "pair-replay-schema":
        return PairReplayInput.model_json_schema()
    encoded = read_file(args.input, 8_388_608)
    parse_json_object(encoded)
    return run_pair_study(PairReplayInput.model_validate_json(encoded))
