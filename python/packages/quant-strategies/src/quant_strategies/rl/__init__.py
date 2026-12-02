"""Deterministic tabular Double Q-learning for offline exposure targets."""

from collections.abc import Sequence
from dataclasses import dataclass
from random import Random

TARGETS = (0.0, 0.25, 0.5)
_ACTIONS = range(len(TARGETS))
_MARKET_STATES = 9


@dataclass(frozen=True, slots=True)
class TrainingStep:
    market_state: int
    open_return: float
    funding_rate: float


@dataclass(frozen=True, slots=True)
class FitSettings:
    learning_rate: float
    discount: float
    exploration: float
    passes: int
    seed: int
    budget_fraction: float
    one_way_cost: float


@dataclass(frozen=True, slots=True)
class DoubleQPolicy:
    first: tuple[tuple[float, ...], ...]
    second: tuple[tuple[float, ...], ...]

    def targets(self, market_states: Sequence[int]) -> tuple[float, ...]:
        previous = 0
        targets = []
        for market_state in market_states:
            state = _state_index(market_state, previous)
            previous = _max_action(
                [left + right for left, right in zip(self.first[state], self.second[state], strict=True)]
            )
            targets.append(TARGETS[previous])
        return tuple(targets)


def _max_action(row: Sequence[float]) -> int:
    return max(_ACTIONS, key=row.__getitem__)


def _state_index(market_state: int, previous: int) -> int:
    return len(TARGETS) * market_state + previous


def fit_double_q(steps: Sequence[TrainingStep], settings: FitSettings) -> DoubleQPolicy:
    """Learn the next requested exposure with separate action selection and valuation."""
    rng = Random(settings.seed)
    count = _MARKET_STATES * len(TARGETS)
    first, second = ([[0.0] * len(TARGETS) for _ in range(count)] for _ in range(2))
    for _ in range(settings.passes):
        previous = 0
        for index, step in enumerate(steps):
            state = _state_index(step.market_state, previous)
            combined = [left + right for left, right in zip(first[state], second[state], strict=True)]
            action = rng.choice(_ACTIONS) if rng.random() < settings.exploration else _max_action(combined)
            before, after = TARGETS[previous], TARGETS[action]
            reward = settings.budget_fraction * (
                after * step.open_return - before * step.funding_rate - abs(after - before) * settings.one_way_cost
            )
            own, other = (first, second) if rng.random() < 0.5 else (second, first)
            if index + 1 < len(steps):
                following = _state_index(steps[index + 1].market_state, action)
                reward += settings.discount * other[following][_max_action(own[following])]
            current = own[state][action]
            own[state][action] = current + settings.learning_rate * (reward - current)
            previous = action
    return DoubleQPolicy(tuple(map(tuple, first)), tuple(map(tuple, second)))
