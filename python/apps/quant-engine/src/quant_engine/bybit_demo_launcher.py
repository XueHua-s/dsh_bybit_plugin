"""CLI boundary for the separately scoped Demo owner and optional protective control."""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from contextlib import nullcontext
from functools import partial
from pathlib import Path

from quant_execution.bybit_http_provider import BybitDemoReconciliationReader
from quant_execution.bybit_native_node import create_demo_runtime
from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding
from quant_execution.bybit_read_transport import ReadTransport, UrllibReadTransport

from .bybit_demo_owner import DemoRuntimeFactory, serve_demo
from .bybit_operator_cancel import OperatorCancel
from .bybit_operator_exit import OperatorExit
from .bybit_operator_order import OperatorOrder
from .bybit_private_frame import read_private_frame, read_profile_credential
from .market_data import Connector
from .native_process_output import sanitized_native_output
from .operator_telemetry import add_telemetry_argument, runtime_telemetry
from .telemetry_adapters import MeasureVenueReads, owner_publisher


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: ReadTransport | None = None,
    connector: Connector | None = None,
    lock_directory: Path | None = None,
    runtime_factory: DemoRuntimeFactory = create_demo_runtime,
) -> None:
    parser = argparse.ArgumentParser(description="Run the protected Bybit Demo reconciliation owner")
    database = parser.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service")
    parser.add_argument("--session", required=True)
    parser.add_argument("--profile-ref", required=True)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--expected-uid", required=True)
    parser.add_argument("--expected-parent-uid")
    parser.add_argument("--credentials-fd", type=int, required=True)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--approved-order-fd", type=int, help="private launcher approval for one IOC limit order")
    actions.add_argument("--approved-cancel-fd", type=int, help="private launcher approval to cancel one managed order")
    actions.add_argument("--approved-exit-fd", type=int, help="private launcher approval for one position exit")
    parser.add_argument("--native-symbol")
    parser.add_argument("--entry-control-socket", type=Path, help="separate same-user freeze/stop capability")
    parser.add_argument("--stop-symbol", action="append", default=[], help="managed-order cancellation scope only")
    parser.add_argument("--status-capability-socket", type=Path, required=True)
    parser.add_argument("--status-port", type=int, default=8769)
    parser.add_argument("--reconcile-interval", type=float, default=5)
    add_telemetry_argument(parser)
    args = parser.parse_args(argv)
    target: Path | str = args.database if args.database is not None else args.postgres_service
    action = next(
        (fd for fd in (args.approved_order_fd, args.approved_cancel_fd, args.approved_exit_fd) if fd is not None), None
    )
    output = (
        sanitized_native_output() if action is not None or args.stop_symbol else nullcontext((sys.stdout, sys.stderr))
    )
    with (
        output as (status, errors),
        runtime_telemetry(
            args.telemetry_port, "demo_owner", diagnostics=errors, order_scope=(target, args.session)
        ) as telemetry,
    ):
        try:
            endpoint = BybitRestEndpoint.DEMO
            profile = ProfileBinding(
                args.profile_ref, args.expected_uid, args.expected_parent_uid, "demo", "linear", endpoint.value
            )
            credential = read_profile_credential(args.credentials_fd, profile.profile_ref, environment="demo")
            order = None
            cancel = None
            position_exit = None
            if (action is None) != (args.native_symbol is None) or action == args.credentials_fd:
                raise ValueError("Demo native action requires its own pipe and instrument")
            if args.approved_order_fd is not None:
                order = OperatorOrder.parse(
                    read_private_frame(args.approved_order_fd, 16384),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=(args.native_symbol,),
                    environment="demo",
                )
            elif args.approved_cancel_fd is not None:
                cancel = OperatorCancel.parse(
                    read_private_frame(args.approved_cancel_fd, 4096),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    environment="demo",
                )
            elif args.approved_exit_fd is not None:
                position_exit = OperatorExit.parse(
                    read_private_frame(args.approved_exit_fd, 4096),
                    session_id=args.session,
                    account_ref=args.account_ref,
                    profile_ref=profile.profile_ref,
                    symbols=(args.native_symbol,),
                    environment="demo",
                )
            source = UrllibReadTransport(endpoint=endpoint) if transport is None else transport
            reader = BybitDemoReconciliationReader(
                credential,
                source if telemetry is None else MeasureVenueReads(source, telemetry),
                demo_fee_ceiling=None if order is None else order.demo_fee_ceiling,
            )
            asyncio.run(
                serve_demo(
                    target,
                    profile,
                    args.session,
                    args.account_ref,
                    reader,
                    args.status_capability_socket,
                    args.status_port,
                    interval=args.reconcile_interval,
                    publish=owner_publisher(partial(print, file=status, flush=True), telemetry),
                    telemetry=telemetry,
                    connector=connector,
                    lock_directory=lock_directory,
                    order=order,
                    cancel=cancel,
                    cancel_symbol=None if cancel is None else args.native_symbol,
                    position_exit=position_exit,
                    entry_control_socket=args.entry_control_socket,
                    stop_symbols=tuple(args.stop_symbol),
                    runtime_factory=runtime_factory,
                )
            )
        except Exception:  # noqa: BLE001 - secure CLI boundary, including credential/transport errors
            print("Demo reconciliation worker failed", file=errors, flush=True)
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
