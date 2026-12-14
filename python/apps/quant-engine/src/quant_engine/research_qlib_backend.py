"""Bridge bounded Bybit candles and purged rows to the released Qlib APIs."""

import logging
from decimal import Decimal
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

import numpy as np
import pandas as pd

from .research_history import HistoricalInput
from .research_model_study import _Sample
from .research_ridge import FeatureVector

RELEASE = "0.9.7"
FACTOR_SOURCE = f"https://github.com/microsoft/qlib/blob/v{RELEASE}/qlib/contrib/data/loader.py"
MODEL_SOURCE = f"https://github.com/microsoft/qlib/blob/v{RELEASE}/qlib/contrib/model/linear.py"
_FREQUENCY = "60min"
_PERIOD = 5
_OPERATORS = ("ROC", "MA", "STD", "RSV", "SUMP")
_FACTORS = tuple(f"{name}{_PERIOD}" for name in _OPERATORS)
_PRECISION = 12


def factor_rows(job: HistoricalInput, indices: range) -> tuple[dict[str, str], tuple[FeatureVector, ...]]:
    try:
        if version("pyqlib") != RELEASE:
            raise ValueError("research_qlib_version_mismatch")
        qlib = import_module("qlib")
        loader = import_module("qlib.contrib.data.loader").Alpha158DL
        provider = import_module("qlib.data").D
    except (PackageNotFoundError, ImportError):
        raise ValueError("research_qlib_extra_required") from None

    fields, names = loader.get_feature_config({"rolling": {"windows": [_PERIOD], "include": list(_OPERATORS)}})
    if tuple(names) != _FACTORS:
        raise ValueError("research_qlib_factor_columns")

    candles = job.candles[: indices.stop]
    calendar = pd.DatetimeIndex(pd.to_datetime([row.start_ms for row in candles], unit="ms"))
    timestamps = calendar[indices.start : indices.stop]
    instruments = [job.symbol] * len(timestamps)
    expected = pd.MultiIndex.from_arrays([instruments, timestamps], names=["instrument", "datetime"])
    with TemporaryDirectory(prefix="bybit-qlib-") as path:
        root = Path(path)
        features = root / "features" / job.symbol.lower()
        features.mkdir(parents=True)
        (root / "calendars").mkdir()
        (root / "calendars" / f"{_FREQUENCY}.txt").write_text(
            "\n".join(calendar.strftime("%Y-%m-%d %H:%M:%S")) + "\n", encoding="ascii"
        )
        for name in ("close", "high", "low"):
            # The first float in Qlib's feature file is the starting calendar index.
            values = [0.0, *(float(getattr(row, name)) for row in candles)]
            np.asarray(values, dtype="<f4").tofile(features / f"{name}.{_FREQUENCY}.bin")
        qlib.init(
            provider_uri=str(root),
            kernels=1,
            dataset_cache=None,
            expression_cache=None,
            logging_level=logging.ERROR,
            exp_manager={
                "class": "MLflowExpManager",
                "module_path": "qlib.workflow.expm",
                "kwargs": {"uri": (root / "mlruns").as_uri(), "default_exp_name": "archive"},
            },
        )
        frame = provider.features(
            [job.symbol], fields, start_time=timestamps[0], end_time=timestamps[-1], freq=_FREQUENCY
        )
    if not isinstance(frame, pd.DataFrame) or tuple(frame.columns) != tuple(fields) or not frame.index.equals(expected):
        raise ValueError("research_qlib_factor_alignment")
    values = frame.to_numpy(dtype=float)
    if not bool(np.isfinite(values).all()):
        raise ValueError("research_qlib_non_finite_factors")
    return dict(zip(names, fields, strict=True)), tuple(_numbers(row) for row in values)


def _numbers(values: list[float] | np.ndarray) -> tuple[Decimal, ...]:
    return tuple(Decimal(str(round(float(value), _PRECISION))) for value in values)


def _feature_frame(symbol: str, rows: tuple[_Sample, ...]) -> pd.DataFrame:
    times = pd.to_datetime([row.entry_ms for row in rows], unit="ms")
    index = pd.MultiIndex.from_arrays([times, [symbol] * len(rows)], names=["datetime", "instrument"])
    return pd.DataFrame([row.inputs for row in rows], index=index, columns=list(_FACTORS), dtype=float)


def fit_predict(
    symbol: str, train: tuple[_Sample, ...], observations: tuple[_Sample, ...], penalty: Decimal
) -> tuple[dict[str, object], tuple[Decimal, ...]]:
    """Fit with train-only labels and predict from a feature-only Qlib dataset."""
    dataset = import_module("qlib.data.dataset").DatasetH
    handler = import_module("qlib.data.dataset.handler").DataHandlerLP
    linear = import_module("qlib.contrib.model.linear").LinearModel
    training = _feature_frame(symbol, train)
    evaluation = _feature_frame(symbol, observations)
    scaler = import_module("sklearn.preprocessing").StandardScaler()
    train_scaled = pd.DataFrame(scaler.fit_transform(training), index=training.index, columns=training.columns)
    test_scaled = pd.DataFrame(scaler.transform(evaluation), index=evaluation.index, columns=evaluation.columns)
    labels = pd.DataFrame({"return_bps": [float(row.label_bps) for row in train]}, index=training.index)
    train_times = training.index.get_level_values("datetime")
    test_times = evaluation.index.get_level_values("datetime")
    train_frame = pd.concat({"feature": train_scaled, "label": labels}, axis=1)
    test_frame = pd.concat({"feature": test_scaled}, axis=1)
    train_set = dataset(handler.from_df(train_frame), segments={"train": (train_times[0], train_times[-1])})
    test_set = dataset(handler.from_df(test_frame), segments={"test": (test_times[0], test_times[-1])})
    # Qlib/sklearn uses summed squared error. Study penalties use mean squared error.
    alpha = penalty * len(train)
    model = linear(estimator="ridge", alpha=float(alpha), fit_intercept=True, include_valid=False)
    model.fit(train_set)
    forecasts = model.predict(test_set)
    if not isinstance(forecasts, pd.Series) or not forecasts.index.equals(evaluation.index):
        raise ValueError("research_qlib_prediction_alignment")
    predictions = _numbers(forecasts.to_numpy(dtype=float))
    if any(not value.is_finite() for value in predictions):
        raise ValueError("research_qlib_non_finite_prediction")
    return {
        "penalty": penalty,
        "qlib_alpha": alpha,
        "mean": _numbers(cast("np.ndarray", scaler.mean_)),
        "scale": _numbers(cast("np.ndarray", scaler.scale_)),
        "coefficients": _numbers(model.coef_),
        "intercept": Decimal(str(round(float(model.intercept_), _PRECISION))),
    }, predictions
