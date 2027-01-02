"""Compares the click rates of variants: difference, confidence interval and p-value."""

import math
import operator
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from scipy import stats

# Every pair is compared, so the work grows with the square. Real tests have up to 14 variants.
MAX_VARIANTS = 100


@dataclass(frozen=True)
class Variant:
    """What one variant collected. Every impression has at most one click."""

    impressions: int
    clicks: int

    def __post_init__(self) -> None:
        impressions = operator.index(self.impressions)  # TypeError unless whole numbers
        clicks = operator.index(self.clicks)
        if impressions < 0 or clicks < 0:
            raise ValueError("Impressions and clicks cannot be negative.")
        if clicks > impressions:
            raise ValueError("A variant has more clicks than impressions.")

    @property
    def rate(self) -> float:
        if self.impressions == 0:
            raise ValueError("A variant without impressions has no click rate.")
        return self.clicks / self.impressions


@dataclass(frozen=True)
class Difference:
    """First minus second variant, as a fraction: 0.01 is one percentage point."""

    difference: float
    low: float
    high: float
    p_value: float


@dataclass(frozen=True)
class Comparison:
    """The result for one pair. `first` and `second` are positions in the list of variants."""

    first: int
    second: int
    result: Difference


def compare(first: Variant, second: Variant, alpha: float = 0.05) -> Difference:
    """Difference in click rate with its (1 - alpha) confidence interval and two-sided p-value.

    Uses the Agresti-Caffo method: add one click and one impression without a click to each
    variant, then apply the usual normal formula. That keeps the result usable with few or no
    clicks. Interval and p-value share one standard error, so the p-value is below alpha exactly
    when the interval excludes zero. Assumes independent impressions and one look at the result.
    """
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1.")
    difference = first.rate - second.rate

    first_n, second_n = first.impressions + 2, second.impressions + 2
    first_rate, second_rate = (first.clicks + 1) / first_n, (second.clicks + 1) / second_n
    centre = first_rate - second_rate
    standard_error = math.sqrt(
        first_rate * (1 - first_rate) / first_n + second_rate * (1 - second_rate) / second_n
    )
    margin = stats.norm.isf(alpha / 2) * standard_error

    return Difference(
        difference=difference,
        low=float(max(centre - margin, -1)),
        high=float(min(centre + margin, 1)),
        p_value=float(2 * stats.norm.sf(abs(centre) / standard_error)),
    )


def compare_all(variants: Sequence[Variant], alpha: float = 0.05) -> list[Comparison]:
    """Compare every variant with every other one, corrected for the number of comparisons.

    Bonferroni correction: with m comparisons, each interval uses alpha / m and each p-value is
    multiplied by m. This aims to keep the chance of any false difference in the whole test at or
    below alpha. It rests on a normal approximation, so the chance can be higher when variants are
    very unequal in size and have few clicks. A corrected p-value is below alpha exactly when its
    interval excludes zero.
    """
    if len(variants) < 2:
        raise ValueError("A comparison needs at least two variants.")
    if len(variants) > MAX_VARIANTS:
        raise ValueError(f"A comparison can have at most {MAX_VARIANTS} variants.")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1.")
    pairs = list(combinations(range(len(variants)), 2))

    comparisons = []
    for first, second in pairs:
        result = compare(variants[first], variants[second], alpha / len(pairs))
        corrected = replace(result, p_value=min(1.0, result.p_value * len(pairs)))
        comparisons.append(Comparison(first, second, corrected))
    return comparisons
