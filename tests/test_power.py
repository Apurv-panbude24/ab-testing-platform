import numpy as np
import pytest

from ab_testing_platform.compare import Variant, compare
from ab_testing_platform.power import detectable_lift, impressions_needed


def test_sample_size_matches_a_published_example():
    # From 15% to 25% with 95% confidence and 80% power: 248 per group.
    # https://select-statistics.co.uk/calculators/sample-size-calculator-two-proportions/
    assert impressions_needed(rate=0.15, lift=10 / 15) == 248


# Expected values from statsmodels 0.14.2, rounded up: normal_sample_size_one_tail(
# diff, power, alpha / 2, std_null=s, std_alternative=s) with s² = p1(1 - p1) + p2(1 - p2).
@pytest.mark.parametrize(
    ("rate", "lift", "alpha", "power", "expected"),
    [
        (0.0152, 0.2, 0.05, 0.8, 27_922),
        (0.0152, 0.2, 0.05 / 6, 0.8, 43_079),
        (0.05, 0.1, 0.01, 0.9, 59_206),
    ],
)
def test_sample_size_matches_statsmodels(rate, lift, alpha, power, expected):
    assert impressions_needed(rate, lift, alpha, power) == expected


def test_the_promised_power_is_reached():
    # Simulated tests of the calculated size, judged by the real comparison. 2,000 tests:
    # the standard deviation of the share is 0.9 percentage points.
    size = impressions_needed(rate=0.015, lift=0.2)
    rng = np.random.default_rng(20270102)
    clicks = rng.binomial(size, [0.018, 0.015], size=(2_000, 2)).tolist()

    found = sum(compare(Variant(size, a), Variant(size, b)).low > 0 for a, b in clicks)

    assert 0.77 <= found / len(clicks) <= 0.83


def test_detectable_lift_undoes_the_sample_size():
    size = impressions_needed(rate=0.0152, lift=0.2)

    assert detectable_lift(rate=0.0152, impressions=size) == pytest.approx(0.2, abs=1e-4)


def test_more_impressions_find_smaller_lifts():
    assert detectable_lift(0.015, 100_000) < detectable_lift(0.015, 10_000)


def test_a_drop_can_be_planned_too():
    # From 25% down to 15% is the published example the other way round.
    assert impressions_needed(rate=0.25, lift=-0.4) == 248


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"rate": 0, "lift": 0.2}, "rate"),
        ({"rate": 1, "lift": 0.2}, "rate"),
        ({"rate": float("nan"), "lift": 0.2}, "rate"),
        ({"rate": 0.1, "lift": 0}, "lift"),
        ({"rate": 0.1, "lift": float("nan")}, "lift"),
        ({"rate": 0.6, "lift": 1}, "lift"),
        ({"rate": 0.1, "lift": -1}, "lift"),
        ({"rate": 0.1, "lift": 0.2, "alpha": 0}, "alpha"),
        ({"rate": 0.1, "lift": 0.2, "power": 1}, "power"),
        ({"rate": 0.1, "lift": 0.2, "power": 0.3}, "power"),
    ],
)
def test_rejects_invalid_plans(options, message):
    with pytest.raises(ValueError, match=message):
        impressions_needed(**options)


@pytest.mark.parametrize(("rate", "lift"), [(0.1, 1e-17), (1e-200, 0.2)])
def test_a_size_too_large_to_calculate_is_an_error(rate, lift):
    with pytest.raises(ValueError, match="too small"):
        impressions_needed(rate, lift)


def test_too_few_impressions_to_detect_anything():
    with pytest.raises(ValueError, match="too few"):
        detectable_lift(rate=0.5, impressions=5)
    with pytest.raises(ValueError, match="too few"):
        detectable_lift(rate=0.5, impressions=0)


def test_detectable_lift_checks_its_plan():
    with pytest.raises(ValueError, match="rate"):
        detectable_lift(rate=0, impressions=1_000)
    with pytest.raises(TypeError):
        detectable_lift(rate=0.1, impressions="1000")
