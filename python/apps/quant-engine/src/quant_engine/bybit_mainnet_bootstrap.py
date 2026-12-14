"""Operator preflight for Bybit Mainnet USDT perpetuals using signed GET requests."""

import argparse
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Never

from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
from quant_execution.bybit_preflight import BybitRestEndpoint, PreflightStatus, ProfileBinding
from quant_execution.bybit_proxy import mainnet_proxy_url
from quant_execution.bybit_read_transport import ReadTransport, UrllibReadTransport

from .bybit_private_frame import read_profile_credential
from .operator_telemetry import add_telemetry_argument


class _OperatorArguments(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        # Argument errors may contain pasted values. Keep operator output fixed.
        self.exit(2, "Invalid Mainnet preflight arguments. Use --help.\n")


def add_mainnet_binding_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile-ref", required=True)
    parser.add_argument("--expected-uid", required=True, help="independently configured subaccount UID")
    parser.add_argument("--expected-parent-uid")
    parser.add_argument("--symbol", action="append", required=True, help="reviewed USDT perpetual, repeatable")
    parser.add_argument("--proxy-url", type=mainnet_proxy_url, help="local HTTP CONNECT proxy for Bybit")


def add_mainnet_owner_arguments(parser: argparse.ArgumentParser) -> None:
    database = parser.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service")
    parser.add_argument("--session", required=True)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--reconcile-interval", type=float, default=5)
    parser.add_argument("--status-capability-socket", type=Path)
    parser.add_argument("--status-port", type=int)
    parser.add_argument("--control-capability-socket", type=Path)
    parser.add_argument(
        "--manual-approval-symbol",
        action="append",
        help="one observed contract for manual control without order or proposal sockets",
    )
    parser.add_argument("--order-capability-socket", type=Path)
    parser.add_argument("--proposal-capability-socket", type=Path)
    add_telemetry_argument(parser)


def mainnet_arguments(description: str | None) -> argparse.ArgumentParser:
    parser = _OperatorArguments(description=description)
    add_mainnet_binding_arguments(parser)
    parser.add_argument("--credentials-fd", type=int, required=True, help="inherited Mainnet-only credential pipe")
    return parser


def mainnet_inputs(
    args: argparse.Namespace, transport: ReadTransport | None, clock_ms: Callable[[], int] | None
) -> tuple[ProfileBinding, BybitMainnetReconciliationReader, tuple[str, ...]]:
    endpoint = BybitRestEndpoint.MAINNET
    profile = ProfileBinding(
        args.profile_ref, args.expected_uid, args.expected_parent_uid, "mainnet", "linear", endpoint.value
    )
    if any(
        uid is not None and (not uid.isascii() or len(uid) > 32)
        for uid in (profile.expected_uid, profile.expected_parent_uid)
    ):
        raise ValueError("invalid Mainnet account identity")
    resolver = read_profile_credential(args.credentials_fd, profile.profile_ref, environment="mainnet")
    client = UrllibReadTransport(endpoint=endpoint, proxy_url=args.proxy_url) if transport is None else transport
    return profile, BybitMainnetReconciliationReader(resolver, client, clock_ms), tuple(sorted(args.symbol))


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: ReadTransport | None = None,
    clock_ms: Callable[[], int] | None = None,
) -> None:
    args = mainnet_arguments(__doc__).parse_args(argv)
    try:
        profile, reader, symbols = mainnet_inputs(args, transport, clock_ms)
        result = reader.preflight(profile, symbols)
    except Exception:  # noqa: BLE001 - operator startup and credential failures must have fixed diagnostics
        print(
            '{"environment":"mainnet","status":"denied","reason_codes":["preflight_configuration_invalid"],'
            '"order_submission_allowed":false}'
        )
        raise SystemExit(1) from None
    print(json.dumps(asdict(result), default=str, separators=(",", ":")))
    if result.status is not PreflightStatus.ELIGIBLE_FOR_RECONCILIATION:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
