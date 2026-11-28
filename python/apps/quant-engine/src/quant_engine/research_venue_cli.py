"""Capture authenticated local venue observations and replay them offline."""

import argparse
from collections.abc import Callable
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from .local_capability import MARKET_CAPABILITY_SESSION, read_local_capability
from .market_venue_api import VenueEvidenceResponse
from .research_evaluation import OpaqueRef, TestnetSymbol
from .research_passive_archive import load_passive_archive
from .research_passive_capture import capture_passive_tape
from .research_passive_replay import PassiveReplaySpec, load_passive_spec, run_passive_study
from .research_venue_archive import (
    MAX_OBSERVATIONS,
    MIN_OBSERVATIONS,
    Interval,
    VenueArchive,
    VenueArchiveSample,
    load_venue_archive,
    write_venue_archive,
)
from .research_venue_replay import VenueReplaySpec, load_venue_spec, run_venue_replay

VENUE_ACTIONS = frozenset(
    {
        "venue-capture",
        "venue-replay",
        "venue-replay-schema",
        "passive-capture",
        "passive-inspect",
        "passive-replay",
        "passive-replay-schema",
    }
)
_MAX_RESPONSE_BYTES = 262_144


def add_venue_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    capture = add_parser("venue-capture", help="record a sealed public market-event window")
    capture.add_argument("--origin", default="http://127.0.0.1:8765")
    capture.add_argument("--capability-socket", type=Path, required=True)
    capture.add_argument("--symbol", required=True)
    capture.add_argument("--dataset-version", required=True)
    capture.add_argument("--interval-ms", type=int, default=2000)
    capture.add_argument("--samples", type=int, required=True)
    capture.add_argument("--output", type=Path, required=True)
    replay = add_parser("venue-replay", help="compare installed venue rules on one sealed capture")
    replay.add_argument("--archive", type=Path, required=True)
    replay.add_argument("--spec", type=Path, required=True)
    add_parser("venue-replay-schema", help="print the venue replay settings JSON Schema")
    passive = add_parser(
        "passive-capture", help="record a continuous public Testnet level-50 order book and trade tape"
    )
    passive.add_argument("--symbol", required=True)
    passive.add_argument("--dataset-version", required=True)
    passive.add_argument("--duration-sec", type=int, required=True)
    passive.add_argument("--output", type=Path, required=True)
    inspect = add_parser("passive-inspect", help="validate and identify a sealed order book and trade tape")
    inspect.add_argument("--archive", type=Path, required=True)
    native = add_parser("passive-replay", help="run a post-only grid or market-making policy offline")
    native.add_argument("--archive", type=Path, required=True)
    native.add_argument("--spec", type=Path, required=True)
    add_parser("passive-replay-schema", help="print the passive order replay settings JSON Schema")


def _read_sample(host: str, port: int, token: str, symbol: str) -> VenueEvidenceResponse:
    with closing(HTTPConnection(host, port, timeout=2)) as client:
        client.request("GET", f"/api/v1/market/{symbol}/venue-evidence", headers={"Authorization": f"Bearer {token}"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("venue_archive_engine_unavailable")
        raw = response.read(_MAX_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_RESPONSE_BYTES or token.encode("ascii") in raw:
            raise ValueError("venue_archive_engine_response_invalid")
    data = VenueEvidenceResponse.model_validate_json(raw)
    if data.symbol != symbol or data.observation_started_ms is None:
        raise ValueError("venue_archive_engine_scope_invalid")
    return data


def _capture(args: argparse.Namespace) -> dict[str, object]:
    symbol = TypeAdapter(TestnetSymbol).validate_python(args.symbol)
    label = TypeAdapter(OpaqueRef).validate_python(args.dataset_version)
    interval = TypeAdapter(Interval).validate_python(args.interval_ms, strict=True)
    if not MIN_OBSERVATIONS <= args.samples <= MAX_OBSERVATIONS:
        raise ValueError("venue_archive_count_invalid")
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("venue_archive_output_already_exists")
    token = read_local_capability(args.capability_socket, args.origin, MARKET_CAPABILITY_SESSION, "market")
    url = urlsplit(args.origin)
    host, port = url.hostname, url.port
    if host is None or port is None:
        raise ValueError("venue_archive_origin_invalid")
    first = _read_sample(host, port, token, symbol)
    start = first.observation_started_ms
    implementation = first.implementation_sha256
    if start is None:
        raise ValueError("venue_archive_observation_start_missing")
    samples = [VenueArchiveSample.from_response(first)]
    started = monotonic()
    for index in range(1, args.samples):
        delay = started + index * interval / 1000 - monotonic()
        if delay > 0:
            sleep(delay)
        response = _read_sample(host, port, token, symbol)
        if response.observation_started_ms != start or response.implementation_sha256 != implementation:
            raise ValueError("venue_archive_observation_scope_changed")
        samples.append(VenueArchiveSample.from_response(response))
    archive = VenueArchive(
        dataset_version=label,
        symbol=symbol,
        source="bybit_testnet_public",
        observation_started_ms=start,
        interval_ms=interval,
        capture_implementation_sha256=implementation,
        samples=tuple(samples),
    )
    return archive.identity(write_venue_archive(archive, args.output))


def venue_command(args: argparse.Namespace) -> dict[str, object]:
    if args.action == "passive-capture":
        return capture_passive_tape(args.symbol, args.dataset_version, args.duration_sec, args.output)
    if args.action == "passive-inspect":
        tape, digest = load_passive_archive(args.archive)
        return tape.identity(digest)
    if args.action == "passive-replay-schema":
        return PassiveReplaySpec.model_json_schema()
    if args.action == "passive-replay":
        tape, digest = load_passive_archive(args.archive)
        return run_passive_study(tape, digest, load_passive_spec(args.spec))
    if args.action == "venue-replay-schema":
        return VenueReplaySpec.model_json_schema()
    if args.action == "venue-capture":
        return _capture(args)
    archive, digest = load_venue_archive(args.archive)
    return run_venue_replay(archive, digest, load_venue_spec(args.spec))
