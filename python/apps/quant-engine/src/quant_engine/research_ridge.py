"""Deterministic ridge regression with training-only feature standardization."""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

type FeatureVector = tuple[Decimal, ...]

_ZERO = Decimal(0)
_ONE = Decimal(1)
_PRECISION = 34


@dataclass(frozen=True, slots=True)
class RidgeFit:
    mean: FeatureVector
    scale: FeatureVector
    intercept: Decimal
    coefficients: FeatureVector

    def predict(self, row: FeatureVector) -> Decimal:
        with localcontext(prec=_PRECISION, rounding=ROUND_HALF_EVEN):
            return self.intercept + sum(
                (
                    weight * (value - average) / scale
                    for weight, value, average, scale in zip(self.coefficients, row, self.mean, self.scale, strict=True)
                ),
                _ZERO,
            )


def _solve(matrix: list[list[Decimal]], outcome: list[Decimal]) -> FeatureVector:
    system = [row + [target] for row, target in zip(matrix, outcome, strict=True)]
    size = len(system)
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(system[row][column]))
        system[column], system[pivot] = system[pivot], system[column]
        divisor = system[column][column]
        if not divisor:
            raise ValueError("ridge_singular_system")
        system[column] = [value / divisor for value in system[column]]
        for index in range(column + 1, size):
            multiple = system[index][column]
            system[index] = [
                value - multiple * normalized for value, normalized in zip(system[index], system[column], strict=True)
            ]
    result = [_ZERO] * size
    for index in reversed(range(size)):
        remaining = sum((system[index][j] * result[j] for j in range(index + 1, size)), _ZERO)
        result[index] = system[index][-1] - remaining
    return tuple(result)


def fit_ridge(rows: tuple[FeatureVector, ...], labels: tuple[Decimal, ...], penalty: Decimal) -> RidgeFit:
    if not rows or not rows[0] or len(rows) != len(labels) or not penalty.is_finite() or penalty <= 0:
        raise ValueError("ridge_training_input_invalid")
    with localcontext(prec=_PRECISION, rounding=ROUND_HALF_EVEN):
        columns = tuple(zip(*rows, strict=True))
        count = len(rows)
        means = tuple(sum(column, _ZERO) / count for column in columns)
        scales = tuple(
            (sum(((value - mean) ** 2 for value in column), _ZERO) / count).sqrt() or _ONE
            for column, mean in zip(columns, means, strict=True)
        )
        standardized = tuple(
            tuple((value - mean) / scale for value in column)
            for column, mean, scale in zip(columns, means, scales, strict=True)
        )
        intercept = sum(labels, _ZERO) / count
        gram = [
            [
                sum((x * y for x, y in zip(left, right, strict=True)), _ZERO) / count + (penalty if i == j else _ZERO)
                for j, right in enumerate(standardized)
            ]
            for i, left in enumerate(standardized)
        ]
        outcome = [
            sum((x * (label - intercept) for x, label in zip(column, labels, strict=True)), _ZERO) / count
            for column in standardized
        ]
        return RidgeFit(means, scales, intercept, _solve(gram, outcome))
