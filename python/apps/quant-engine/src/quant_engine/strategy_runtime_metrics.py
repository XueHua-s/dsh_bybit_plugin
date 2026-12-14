"""Publish only fixed labels for the native Testnet strategy controller."""

from collections.abc import Callable, Mapping

from opentelemetry.metrics import CallbackOptions, Meter, Observation
from quant_data.native_strategy_store import ACTIVE_STRATEGY_PHASES

from .bybit_strategy_status import STRATEGY_READINESS

_PHASES = (*ACTIVE_STRATEGY_PHASES, "idle", "unavailable")


class StrategyRuntimeMetrics:
    def __init__(self, meter: Meter, read_phase: Callable[[int], str | None]) -> None:
        self._sample: tuple[str, int | None] = "starting", None
        self._read_phase = read_phase
        meter.create_observable_gauge("bybit_quant.strategy.runtime.readiness", [self._readiness], unit="1")
        meter.create_observable_gauge("bybit_quant.strategy.runtime.phase", [self._phase], unit="1")

    def observe(self, owner_status: Mapping[str, object]) -> None:
        lifecycle = owner_status.get("state")
        if lifecycle == "native_recovering":
            self._sample = "recovering", None
            return
        if lifecycle == "stopped":
            self._sample = "stopped", None
            return
        readiness = owner_status.get("strategy_runtime")
        if isinstance(readiness, str) and readiness in STRATEGY_READINESS:
            generation = owner_status.get("generation")
            self._sample = readiness, generation if type(generation) is int and generation >= 0 else None

    def _readiness(self, _options: CallbackOptions) -> tuple[Observation, ...]:
        readiness, _ = self._sample
        return tuple(Observation(int(label == readiness), {"state": label}) for label in STRATEGY_READINESS)

    def _phase(self, _options: CallbackOptions) -> tuple[Observation, ...]:
        _, generation = self._sample
        observed = None if generation is None else self._read_phase(generation)
        phase = observed if observed in _PHASES else "unavailable"
        return tuple(Observation(int(label == phase), {"phase": label}) for label in _PHASES)
