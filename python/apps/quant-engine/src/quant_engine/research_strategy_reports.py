"""Project native replay measurements onto the local strategy report contract."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files

from .bybit_operator_frame import require_object
from .research_history import artifact_digest
from .research_strategy_models import StrategyMetric, StrategyReplay, StrategyWindow


@dataclass(frozen=True, slots=True)
class StrategyMeasurement:
    replay: StrategyReplay
    assumptions: dict[str, object]
    native_trace: dict[str, object]


def measure_replay(report: dict[str, object], *, market_events: bool = False) -> StrategyMeasurement:
    windows = report["windows"]
    if not isinstance(windows, list):
        raise TypeError("strategy_replay_windows_missing")
    projected = []
    for item in windows:
        window = require_object(item)
        metrics = require_object(window["metrics"])
        if market_events:
            window = dict(window)
            metrics = metrics | {"executable_samples": window.pop("executable_samples")}
            if window["phase"] == "development":
                window["phase"] = "backtest"
            window.update(train_start_ms=None, train_end_ms=None)
        projected.append(
            StrategyWindow.model_validate(
                {
                    **window,
                    "metrics": tuple(
                        StrategyMetric.model_validate({"name": k, "value": v}) for k, v in metrics.items()
                    ),
                }
            )
        )
    source = files("quant_engine")
    metrics_code_sha256 = artifact_digest(
        {
            name: sha256(source.joinpath(name).read_bytes()).hexdigest()
            for name in ("research_metrics.py", "research_trade_performance.py")
        }
    )
    selected = StrategyReplay.model_fields.keys() - {"windows", "metrics_code_sha256"}
    replay = StrategyReplay.model_validate(
        {
            **{key: report[key] for key in selected},
            "metrics_code_sha256": metrics_code_sha256,
            "windows": tuple(projected),
        }
    )
    return StrategyMeasurement(
        replay,
        require_object(report["assumptions"]),
        require_object(report["native_trace" if market_events else "final_trace"]),
    )
