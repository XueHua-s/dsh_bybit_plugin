"""Exercise a market-driven strategy abstention through the Testnet owner."""

import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import httpx
from quant_engine.bybit_owner_bootstrap import main
from quant_execution.bybit_account import BybitAccountBinding, BybitCredentialMaterial
from quant_execution.bybit_native_market import NativeStressMarket
from quant_execution.bybit_native_node import NativeTestnetRuntime
from sqlalchemy import text
from sqlalchemy.engine import Engine
from test_bybit_operator_order import _create_stream, _instrument, _OrderStrategy
from test_bybit_owner_process import _drain_until_shutdown, _native, _process, _until
from test_bybit_strategy_execution_process import _grant, _headers
from test_bybit_strategy_plan_process import _host_read, _provider
from test_bybit_strategy_transitions_process import _until_receipt
from test_paper_capability_process import free_port
from test_research_approval_process import _approved_policy


class _WideBookStrategy(_OrderStrategy):
    def stress_market(self, symbol: str, now_ns: int) -> NativeStressMarket:
        market = super().stress_market(symbol, now_ns)
        return replace(market, quote=replace(market.quote, bid=Decimal(9960)))


def _runtime(
    binding: BybitAccountBinding, credential: BybitCredentialMaterial, symbols: tuple[str, ...]
) -> NativeTestnetRuntime:
    return _native(binding, credential, symbols, strategy_factory=_WideBookStrategy, instrument=_instrument())


def test_unhealthy_market_records_abstention_without_creating_an_order(
    venue_storage: tuple[Path | str, Engine],
) -> None:
    database, engine = venue_storage
    policy = _approved_policy(database)
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bqmr-", dir=Path("/tmp").resolve()) as directory:
        observe = Path(directory) / "private" / "observe.sock"
        proposal = observe.with_name("proposal.sock")
        with (
            _process(
                database,
                "--native-symbol",
                "BTCUSDT",
                "--status-capability-socket",
                str(observe),
                "--status-port",
                str(port),
                "--strategy-proposal-socket",
                str(proposal),
                script=__file__,
                extra_frames=(("--strategy-policy-fd", policy), ("--strategy-execution-fd", _grant())),
            ) as owner,
            httpx.Client(base_url=origin, trust_env=False, timeout=3) as client,
        ):
            _until(
                owner,
                lambda row: row.get("native_node_state") == "connected" and row.get("equity_history_ready") is True,
            )
            with _drain_until_shutdown(owner) as captured:
                observed = _headers(observe, origin)
                body = {"request_id": "wide-book-regime", "symbols": ["BTCUSDT"], "entry_revision": 0}
                plan = client.post("/api/v1/strategies/select", json={"symbols": ["BTCUSDT"]}, headers=observed)
                assert plan.status_code == 200
                choice = plan.json()["choices"][0]
                assert choice["regime"] == "abnormal_liquidity" and choice["strategy_id"] is None
                assert choice["regime_evidence"]["spread_bps"] >= 30
                assert choice["reason"] == "regime_wide_spread" and not plan.json()["changes"]
                _host_read(origin, observe, "strategy-abstain")

                request = client.post(
                    "/api/v1/testnet/strategy-requests", json=body, headers=_headers(proposal, origin)
                )
                assert request.status_code == 202 and request.json()["outcome"] == "queued"
                receipt = _until_receipt(
                    client,
                    httpx.Headers(observed),
                    {"request_id": "wide-book-regime"},
                    lambda row: row["outcome"] == "refused",
                )
                assert receipt["reason"] == "strategy_no_eligible_transition" and receipt["command_id"] is None
                history = client.get("/api/v1/decisions", headers=observed)
                target = history.json()["transitions"][0]["initial"]["targets"][0]
                assert history.status_code == 200 and target["selection_reason"] == "regime_wide_spread"
            _, errors = captured.result()
            assert owner.returncode == 0 and not errors
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM execution_commands")) == 0
        assert db.scalar(text("SELECT count(*) FROM native_strategy_selections")) == 0


if __name__ == "__main__":
    main(provider_factory=_provider, stream_factory=_create_stream, native_factory=_runtime)
