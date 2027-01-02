"""How much data a comparison of two variants needs, or what a given amount can detect."""

import math
import operator

from scipy import optimize, stats


def _needed(rate: float, lift: float, alpha: float, power: float) -> float:
    """Impressions per variant, not rounded: (z_alpha/2 + z_power)² × variances / difference²."""
    other = rate * (1 + lift)
    variances = rate * (1 - rate) + other * (1 - other)
    z = float(stats.norm.isf(alpha / 2) + stats.norm.ppf(power))
    squared_difference = (other - rate) ** 2
    if squared_difference == 0:  # the two rates are too close for the computer to tell apart
        return math.inf
    return z**2 * variances / squared_difference


def check_levels(alpha: float, power: float) -> None:
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1.")
    if not 0.5 <= power < 1:
        raise ValueError("The power must be at least 0.5 and below 1.")


def _check_rate(rate: float) -> None:
    if not 0 < rate < 1:
        raise ValueError("The click rate must be between 0 and 1.")


def impressions_needed(rate: float, lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Impressions each of two variants needs to find a given change in click rate.

    `rate` is the usual click rate and `lift` the relative change: 0.2 means from 1.5% to 1.8%.
    `power` is the chance of a significant result if that change is real. With m comparisons, pass
    alpha / m. Assumes equally large variants and enough clicks for the normal approximation.
    """
    check_levels(alpha, power)
    _check_rate(rate)
    if not (lift != 0 and 0 < rate * (1 + lift) < 1):
        raise ValueError("The lift must not be 0 and must give a click rate between 0 and 1.")
    needed = _needed(rate, lift, alpha, power)
    if math.isinf(needed):
        raise ValueError("The difference is too small to calculate the impressions needed.")
    return math.ceil(needed)


def detectable_lift(
    rate: float, impressions: int, alpha: float = 0.05, power: float = 0.8
) -> float:
    """Smallest relative increase that the given impressions per variant can find.

    The reverse of `impressions_needed`, with the same assumptions: it searches for the lift that
    needs exactly this many impressions.
    """
    check_levels(alpha, power)
    _check_rate(rate)
    impressions = operator.index(impressions)
    largest = (1 - rate) / rate  # the lift that would reach a click rate of 100%
    if impressions < _needed(rate, largest, alpha, power):
        raise ValueError("There are too few impressions to detect any increase.")
    return float(
        optimize.brentq(lambda lift: _needed(rate, lift, alpha, power) - impressions, 1e-9, largest)
    )
