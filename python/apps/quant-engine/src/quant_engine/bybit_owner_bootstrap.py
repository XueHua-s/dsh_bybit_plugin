"""Operator CLI for Testnet reconciliation and optional native connectivity."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable
from contextlib import nullcontext
from functools import partial
from pathlib import Path

from quant_execution.bybit_http_provider import BybitReadOnlyProvider, UrllibReadTransport
from quant_execution.bybit_native_node import create_native_runtime

from .bybit_operator_cancel import OperatorCancel
from .bybit_operator_exit import OperatorExit
from .bybit_operator_order import OperatorOrder
from .bybit_owner import NativeFactory, StreamFactory, serve
from .bybit_owner_supervisor import DEFAULT_NATIVE_RESTARTS, MAX_NATIVE_RESTARTS
from .bybit_private_frame import ProfileCredential, read_private_frame, read_profile_credential
from .bybit_private_stream import BybitPrivateStream
from .bybit_profiles import TrustedBybitProfile
from .bybit_status_server import TestnetStatusBinding
from .bybit_strategy_grant import StrategyGrant
from .bybit_strategy_policy import TestnetStrategyPolicy
from .native_process_output import sanitized_native_output
from .operator_telemetry import RuntimeTelemetry, add_telemetry_argument, runtime_telemetry
from .telemetry_adapters import MeasureVenueReads, owner_publisher

_MAX_ORDER_BYTES = 4096
_MAX_STRATEGY_POLICY_BYTES = 16_384


def _provider(resolver: ProfileCredential, telemetry: RuntimeTelemetry | None = None) -> BybitReadOnlyProvider:
    transport = UrllibReadTransport()
    return BybitReadOnlyProvider(resolver, transport if telemetry is None else MeasureVenueReads(transport, telemetry))


def main(
    *,
    provider_factory: Callable[[ProfileCredential], BybitReadOnlyProvider] = _provider,
    stream_factory: StreamFactory = BybitPrivateStream,
    native_factory: NativeFactory = create_native_runtime,
) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    database = parser.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service", help="libpq service for the migrated Testnet ledger")
    parser.add_argument("--session", required=True)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--profile-ref", required=True)
    parser.add_argument("--expected-uid", required=True)
    parser.add_argument("--expected-parent-uid")
    parser.add_argument("--credentials-fd", required=True, type=int)
    parser.add_argument("--status-capability-socket", type=Path)
    parser.add_argument("--entry-control-socket", type=Path, help="private Testnet freeze and stop capability")
    parser.add_argument("--status-port", type=int)
    parser.add_argument("--strategy-policy-fd", type=int, help="private launcher roster for advisory Testnet planning")
    parser.add_argument("--strategy-proposal-socket", type=Path)
    feedback_store = parser.add_mutually_exclusive_group()
    feedback_store.add_argument("--strategy-feedback-database", type=Path)
    feedback_store.add_argument("--strategy-feedback-postgres-service", help="read-only scheduled research source")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--strategy-execution-fd", type=int, help="private launcher grant for bounded Testnet entries")
    action.add_argument("--approved-order-fd", type=int, help="private launcher authorization for one IOC limit order")
    action.add_argument(
        "--approved-cancel-fd", type=int, help="private launcher authorization for one order cancellation"
    )
    action.add_argument("--approved-exit-fd", type=int, help="private launcher authorization for one position exit")
    parser.add_argument("--reconcile-interval", type=float, default=5)
    parser.add_argument(
        "--native-restart-limit",
        type=int,
        choices=range(MAX_NATIVE_RESTARTS + 1),
        default=DEFAULT_NATIVE_RESTARTS,
        help="maximum protected Nautilus restarts in this launch",
    )
    parser.add_argument(
        "--native-symbol",
        action="append",
        default=[],
        help="connect the native node for this Testnet linear symbol (repeatable)",
    )
    add_telemetry_argument(parser)
    args = parser.parse_args()
    database_target = args.postgres_service if args.postgres_service is not None else args.database

    output = sanitized_native_output() if args.native_symbol else nullcontext((sys.stdout, sys.stderr))
    with (
        output as (status, errors),
        runtime_telemetry(
            args.telemetry_port, "testnet_owner", diagnostics=errors, order_scope=(database_target, args.session)
        ) as telemetry,
    ):
        try:
            resolver = read_profile_credential(args.credentials_fd, args.profile_ref, environment="testnet")
            oauth_uid = resolver.approved_oauth_uid
            if oauth_uid is not None and (oauth_uid != args.expected_uid or args.strategy_execution_fd is not None):
                raise ValueError("Testnet OAuth approval requires the selected UID and an operator action")
            profile = TrustedBybitProfile(
                args.profile_ref,
                args.expected_uid,
                args.expected_parent_uid,
                accept_testnet_oauth_scopes=oauth_uid is not None,
            )
            symbols = tuple(args.native_symbol)
            order = None
            cancel = None
            position_exit = None
            if (
                args.status_port is not None or args.entry_control_socket is not None
            ) and args.status_capability_socket is None:
                raise ValueError("Testnet status requires a private capability socket")
            if (args.strategy_execution_fd is None) != (args.strategy_proposal_socket is None):
                raise ValueError("strategy execution requires a separate proposal socket and pipe")
            status_binding = (
                None
                if args.status_capability_socket is None
                else TestnetStatusBinding(
                    args.status_capability_socket,
                    8767 if args.status_port is None else args.status_port,
                    args.strategy_proposal_socket,
                    args.entry_control_socket,
                )
            )
            strategy_policy = None
            if args.strategy_policy_fd is not None:
                if (
                    not symbols
                    or status_binding is None
                    or args.strategy_policy_fd
                    in (
                        args.credentials_fd,
                        args.approved_order_fd,
                        args.approved_cancel_fd,
                        args.approved_exit_fd,
                        args.strategy_execution_fd,
                    )
                ):
                    raise ValueError("strategy roster requires native status scope and its own pipe")
                strategy_policy = TestnetStrategyPolicy.from_launcher(
                    read_private_frame(args.strategy_policy_fd, _MAX_STRATEGY_POLICY_BYTES),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    native_symbols=symbols,
                )
            strategy_grant = None
            if args.strategy_execution_fd is not None:
                if strategy_policy is None or args.strategy_execution_fd == args.credentials_fd:
                    raise ValueError("strategy execution requires a roster and its own pipe")
                strategy_grant = StrategyGrant.parse(
                    read_private_frame(args.strategy_execution_fd, _MAX_STRATEGY_POLICY_BYTES),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    roster=strategy_policy.symbols,
                )
            if args.approved_order_fd is not None:
                if not symbols or args.approved_order_fd == args.credentials_fd:
                    raise ValueError("operator order requires native scope and its own pipe")
                order = OperatorOrder.parse(
                    read_private_frame(args.approved_order_fd, _MAX_ORDER_BYTES),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=symbols,
                )
            elif args.approved_cancel_fd is not None:
                if not symbols or args.approved_cancel_fd == args.credentials_fd:
                    raise ValueError("operator cancel requires native scope and its own pipe")
                cancel = OperatorCancel.parse(
                    read_private_frame(args.approved_cancel_fd, _MAX_ORDER_BYTES),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                )
            elif args.approved_exit_fd is not None:
                if not symbols or args.approved_exit_fd == args.credentials_fd:
                    raise ValueError("operator exit requires native scope and its own pipe")
                position_exit = OperatorExit.parse(
                    read_private_frame(args.approved_exit_fd, _MAX_ORDER_BYTES),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=symbols,
                )
            asyncio.run(
                serve(
                    database_target,
                    profile,
                    args.session,
                    args.account_ref,
                    _provider(resolver, telemetry) if provider_factory is _provider else provider_factory(resolver),
                    publish=owner_publisher(partial(print, file=status, flush=True), telemetry),
                    interval=args.reconcile_interval,
                    stream_factory=stream_factory,
                    native_symbols=symbols,
                    native_factory=native_factory,
                    operator_order=order,
                    operator_cancel=cancel,
                    operator_exit=position_exit,
                    status_binding=status_binding,
                    strategy_policy=strategy_policy,
                    strategy_grant=strategy_grant,
                    strategy_feedback_database=args.strategy_feedback_postgres_service
                    or args.strategy_feedback_database,
                    native_restart_limit=args.native_restart_limit,
                )
            )
        except Exception:  # noqa: BLE001 - CLI failures must not disclose credentials, payloads or paths
            if telemetry is not None:
                telemetry.observe_owner({"ready": False, "strategy_runtime": "failed"})
            print("Testnet reconciliation worker failed", file=errors, flush=True)
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
