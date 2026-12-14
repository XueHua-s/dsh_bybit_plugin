"""Advanced research strategies that combine signals or require an isolated schedule."""

from collections.abc import Callable, Mapping
from math import fsum
from typing import Final

from .models import MarketSnapshot, Signal

DCA: Final = "dca"
ENSEMBLE: Final = "ensemble"
ENSEMBLE_COMPONENTS: Final = (
    ("trend_weight", "trend_strength"),
    ("momentum_weight", "multi_timeframe_momentum"),
    ("reversion_weight", "zscore_reversion"),
)
ADVANCED_PARAMETERS: Final[dict[str, dict[str, tuple[int | float, int | float, int | float]]]] = {
    DCA: {"interval_hours": (12, 1, 168), "installments": (6, 2, 128)},
    ENSEMBLE: {
        "trend_weight": (0.4, 0.0, 1.0),
        "momentum_weight": (0.4, 0.0, 1.0),
        "reversion_weight": (0.2, 0.0, 1.0),
        "min_agreement": (0.6, 0.5, 1.0),
    },
}


def ensemble_weight(settings: Mapping[str, int | float]) -> float:
    return fsum(settings[key] for key, _ in ENSEMBLE_COMPONENTS)


def ensemble_signal(
    snapshot: MarketSnapshot, settings: Mapping[str, int | float], evaluate: Callable[[str, MarketSnapshot], Signal]
) -> Signal:
    total = ensemble_weight(settings)
    votes: list[tuple[str, float, float]] = []
    for name, strategy in ENSEMBLE_COMPONENTS:
        if settings[name] == 0:
            continue
        signal = evaluate(strategy, snapshot)
        if not signal.ready:
            return Signal(ENSEMBLE, 0.0, False, f"ensemble_component_unavailable:{strategy}")
        votes.append((strategy, float(settings[name]), signal.target_exposure))
    positive = fsum(weight for _, weight, target in votes if target > 0)
    negative = fsum(weight for _, weight, target in votes if target < 0)
    blended = fsum((weight / total) * target for _, weight, target in votes)
    agreement = (positive if blended > 0 else negative if blended < 0 else 0.0) / total
    features = tuple((strategy, target) for strategy, _, target in votes) + (("agreement", agreement),)
    if positive == negative or agreement < settings["min_agreement"]:
        return Signal(ENSEMBLE, 0.0, True, "ensemble_no_agreement", features)
    exposure = max(-1.0, min(1.0, blended)) * float(settings["max_exposure"])
    return Signal(ENSEMBLE, exposure, True, "ensemble_weighted_consensus", features)
