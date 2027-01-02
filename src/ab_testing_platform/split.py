"""Checks whether visitors were split between the variants as planned (sample ratio mismatch)."""

import math
import operator
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from scipy import stats

# The limit Microsoft's experimentation team publishes. Stricter than 5%, because thousands of
# tests are checked: with 4,873 correct splits, 2 or 3 are rejected by chance instead of 244.
SPLIT_THRESHOLD = 0.0005

# Below this the chi-square test is not reliable (a common rule of thumb).
MIN_EXPECTED = 5


@dataclass(frozen=True)
class SplitCheck:
    status: Literal["ok", "mismatch", "too little data"]
    p_value: float | None  # None only for "too little data"


def check_split(
    impressions: Sequence[int],
    shares: Sequence[float] | None = None,
    threshold: float = SPLIT_THRESHOLD,
) -> SplitCheck:
    """Compare the impressions of each variant with the planned split, by a chi-square test.

    `shares` is the planned share of each variant and adds up to 1. Without it, an equal split is
    assumed. The p-value is the chance of a split at least this uneven if the plan was followed.
    Assumes that every impression was assigned on its own, not in groups.
    """
    counts = [operator.index(count) for count in impressions]  # TypeError unless whole numbers
    if len(counts) < 2:
        raise ValueError("A split needs at least two variants.")
    if min(counts) < 0:
        raise ValueError("Impressions cannot be negative.")
    if not 0 < threshold < 1:
        raise ValueError("The threshold must be between 0 and 1.")

    if shares is None:
        shares = [1 / len(counts)] * len(counts)
    if len(shares) != len(counts):
        raise ValueError("The plan needs one share per variant.")
    if not all(share > 0 for share in shares):
        raise ValueError("Every planned share must be above 0.")
    if not math.isclose(sum(shares), 1):
        raise ValueError("The planned shares must add up to 1.")

    total = sum(counts)
    expected = [total * share for share in shares]
    if min(expected) < MIN_EXPECTED:
        return SplitCheck("too little data", None)

    p_value = float(stats.chisquare(counts, expected).pvalue)
    return SplitCheck("mismatch" if p_value < threshold else "ok", p_value)
