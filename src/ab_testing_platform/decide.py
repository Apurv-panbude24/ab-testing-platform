"""Turns the counts of one test into a decision. The rules are explained in docs/design.md."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from ab_testing_platform.compare import Comparison, Variant, compare_all
from ab_testing_platform.power import check_levels, impressions_needed
from ab_testing_platform.split import SplitCheck, check_split

# Smallest relative effect worth finding. A judgement: about 3 more clicks per 1,000 impressions
# at the average click rate of the Upworthy archive (1.5%).
SMALLEST_LIFT = 0.2


@dataclass(frozen=True)
class Decision:
    verdict: Literal["invalid", "keep running", "ship", "do not ship"]
    reason: str
    split: SplitCheck
    comparisons: tuple[Comparison, ...] = ()
    winner: int | None = None  # position in the list of variants, only for "ship"
    impressions_needed: int | None = None  # per variant, None if it was not calculated


def decide(
    variants: Sequence[Variant],
    shares: Sequence[float] | None = None,
    lift: float = SMALLEST_LIFT,
    alpha: float = 0.05,
    power: float = 0.8,
) -> Decision:
    """Check the split first, then look for one variant that beats every other one.

    Without such a winner, the sample size decides between "do not ship" (enough data for the
    smallest lift worth finding) and "keep running". Assumes that the result is read once: asking
    again and again while a test runs finds false winners more often than alpha.
    """
    check_levels(alpha, power)
    if not 0 < lift < math.inf:
        raise ValueError("The smallest lift worth finding must be a finite number above 0.")

    split = check_split([variant.impressions for variant in variants], shares)
    if split.status == "mismatch":
        return Decision("invalid", "The split does not match the plan.", split)
    if split.status == "too little data":
        return Decision("keep running", "Too little data to check the split.", split)
    if any(variant.impressions == 0 for variant in variants):
        return Decision("keep running", "A variant has no impressions yet.", split)

    comparisons = tuple(compare_all(variants, alpha))
    winner = _winner(len(variants), comparisons)
    if winner is not None:
        reason = "One variant is better than every other one."
        return Decision("ship", reason, split, comparisons, winner)

    if any(pair.result.low > 0 or pair.result.high < 0 for pair in comparisons):
        finding = "Some variants differ, but none beats all of them."
    else:
        finding = "No clear difference between any variants."

    clicks = sum(variant.clicks for variant in variants)
    rate = clicks / sum(variant.impressions for variant in variants)
    if not 0 < rate * (1 + lift) < 1:
        reason = f"{finding} The smallest lift cannot be planned from this click rate."
        return Decision("keep running", reason, split, comparisons)

    needed = impressions_needed(rate, lift, alpha / len(comparisons), power)
    if min(variant.impressions for variant in variants) < needed:
        reason = f"{finding} Too little data for the smallest lift worth finding."
        return Decision("keep running", reason, split, comparisons, impressions_needed=needed)
    reason = f"{finding} Enough data for the smallest lift worth finding."
    return Decision("do not ship", reason, split, comparisons, impressions_needed=needed)


def _winner(variants: int, comparisons: Sequence[Comparison]) -> int | None:
    """The variant that wins all of its comparisons. There can be only one."""
    wins = [0] * variants
    for pair in comparisons:
        if pair.result.low > 0:
            wins[pair.first] += 1
        elif pair.result.high < 0:
            wins[pair.second] += 1
    return wins.index(variants - 1) if variants - 1 in wins else None
