"""The rules in docs/design.md, one test per rule and for their order."""

import pytest

from ab_testing_platform.compare import Variant
from ab_testing_platform.decide import decide


def test_ships_the_variant_that_beats_every_other_one():
    decision = decide([Variant(10_000, 150), Variant(10_000, 250), Variant(10_000, 160)])

    assert decision.verdict == "ship"
    assert decision.winner == 1
    assert len(decision.comparisons) == 3


def test_a_wrong_split_hides_the_result_even_with_a_clear_winner():
    decision = decide([Variant(10_000, 150), Variant(12_000, 400)])

    assert decision.verdict == "invalid"
    assert decision.winner is None
    assert decision.comparisons == ()
    assert decision.split.status == "mismatch"


def test_the_planned_split_is_used():
    variants = [Variant(90_000, 1_350), Variant(10_000, 250)]

    assert decide(variants).verdict == "invalid"
    assert decide(variants, shares=[0.9, 0.1]).verdict == "ship"


def test_keeps_running_without_a_winner_and_with_too_little_data():
    # At 1.5% a lift of 20% needs about 28,000 impressions per variant.
    decision = decide([Variant(3_500, 50), Variant(3_500, 55)])

    assert decision.verdict == "keep running"
    assert decision.winner is None
    assert 28_000 <= decision.impressions_needed <= 29_000


def test_does_not_ship_without_a_winner_and_with_enough_data():
    decision = decide([Variant(30_000, 450), Variant(30_000, 455)])

    assert decision.verdict == "do not ship"
    assert decision.winner is None


def test_more_variants_need_more_data():
    # 30,000 are enough for two variants, but four have six comparisons and need about 43,000.
    decision = decide([Variant(30_000, clicks) for clicks in (450, 455, 452, 448)])

    assert decision.verdict == "keep running"


def test_the_smallest_variant_decides_if_there_is_enough_data():
    variants = [Variant(90_000, 1_350), Variant(10_000, 150)]

    assert decide(variants, shares=[0.9, 0.1]).verdict == "keep running"


def test_two_equally_good_variants_are_no_winner():
    # Both beat the third, but not each other.
    decision = decide([Variant(50_000, 1_000), Variant(50_000, 1_005), Variant(50_000, 700)])

    assert decision.verdict == "do not ship"


def test_says_that_some_variants_differ_although_none_wins():
    enough = decide([Variant(50_000, 1_000), Variant(50_000, 1_005), Variant(50_000, 700)])
    too_little = decide([Variant(10_000, 200), Variant(10_000, 205), Variant(10_000, 120)])

    assert enough.verdict == "do not ship"
    assert "Some variants differ, but none beats all of them." in enough.reason
    assert "Enough data" in enough.reason
    assert too_little.verdict == "keep running"
    assert "Some variants differ, but none beats all of them." in too_little.reason
    assert "Too little data" in too_little.reason


def test_says_that_no_variants_differ():
    enough = decide([Variant(30_000, 450), Variant(30_000, 455)])
    too_little = decide([Variant(3_500, 50), Variant(3_500, 55)])

    assert enough.reason.startswith("No clear difference between any variants.")
    assert too_little.reason.startswith("No clear difference between any variants.")


def test_alpha_decides_what_counts_as_better():
    # p = 0.046 for this pair, see test_compare.py.
    variants = [Variant(3_500, 60), Variant(3_500, 40)]

    assert decide(variants).verdict == "ship"
    assert decide(variants, alpha=0.01).verdict == "keep running"


# Expected values from statsmodels 0.14.2 as in test_power.py, with alpha / 3 for three pairs.
@pytest.mark.parametrize(
    ("options", "expected"),
    [({}, 37_244), ({"alpha": 0.01}, 50_745), ({"power": 0.9}, 48_060)],
)
def test_alpha_and_power_set_the_impressions_needed(options, expected):
    decision = decide([Variant(10_000, 152)] * 3, **options)

    assert decision.impressions_needed == expected


def test_the_smallest_effect_can_be_changed():
    variants = [Variant(6_000, 90), Variant(6_000, 92)]

    assert decide(variants).verdict == "keep running"
    assert decide(variants, lift=0.5).verdict == "do not ship"


@pytest.mark.parametrize(
    ("variants", "shares"),
    [
        ([Variant(3, 1), Variant(4, 1)], None),  # too little data to check the split
        ([Variant(0, 0), Variant(0, 0)], None),  # no data at all
        ([Variant(1_000, 20), Variant(0, 0)], [0.994, 0.006]),  # split possible, no click rate
        ([Variant(3_000, 0), Variant(3_000, 0)], None),  # no clicks
        ([Variant(100, 100), Variant(100, 100)], None),  # only clicks
        ([Variant(1_000, 900), Variant(1_000, 900)], None),  # 20% more than 90% is impossible
    ],
)
def test_keeps_running_when_nothing_can_be_judged(variants, shares):
    decision = decide(variants, shares=shares)

    assert decision.verdict == "keep running"
    assert decision.impressions_needed is None


def test_one_variant_is_not_a_test():
    with pytest.raises(ValueError, match="two variants"):
        decide([Variant(1_000, 20)])


@pytest.mark.parametrize(
    "options",
    [
        {"lift": 0},
        {"lift": -0.2},
        {"lift": float("inf")},
        {"lift": float("nan")},
        {"alpha": 5},
        {"power": 1},
    ],
)
def test_rejects_invalid_rules_whatever_the_data(options):
    # Also when the answer would not need them: here the split is wrong.
    with pytest.raises(ValueError):
        decide([Variant(10_000, 150), Variant(12_000, 400)], **options)
