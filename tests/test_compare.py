import numpy as np
import pytest

from ab_testing_platform.compare import Variant, compare


def test_interval_matches_a_published_value():
    # 8 of 40 against 11 of 30. Interval from the NIST Dataplot manual, Agresti-Caffo method:
    # https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/diffprop.htm
    result = compare(Variant(impressions=40, clicks=8), Variant(impressions=30, clicks=11))

    assert result.low == pytest.approx(-0.36936, abs=1e-5)
    assert result.high == pytest.approx(0.04794, abs=1e-5)


# Expected values from statsmodels 0.14.2, method="agresti-caffo", compare="diff":
# confint_proportions_2indep(clicks1, n1, clicks2, n2) and test_proportions_2indep(...).pvalue.
@pytest.mark.parametrize(
    ("first", "second", "low", "high", "p_value"),
    [
        # Aspirin trial with a low rate in large groups, like click rates.
        ((11034, 189), (11037, 104), 0.004676767699662665, 0.010732535524948643, 6.12421108e-07),
        ((3500, 60), (3500, 40), 0.00010153676394254046, 0.01132050778203119, 0.04599479141),
        ((3000, 0), (3000, 12), -0.006435265471272107, -0.0015594047485813244, 0.00131063451),
        ((3000, 0), (3000, 0), -0.0009231665390002988, 0.0009231665390002988, 1.0),
    ],
)
def test_matches_statsmodels(first, second, low, high, p_value):
    result = compare(Variant(*first), Variant(*second))

    assert result.low == pytest.approx(low)
    assert result.high == pytest.approx(high)
    assert result.p_value == pytest.approx(p_value)


def test_reports_the_observed_difference():
    # 3% minus 2%.
    result = compare(Variant(1000, 30), Variant(1000, 20))

    assert result.difference == pytest.approx(0.01)


def test_swapping_the_variants_only_changes_the_sign():
    one_way = compare(Variant(1000, 30), Variant(2000, 20))
    other_way = compare(Variant(2000, 20), Variant(1000, 30))

    assert other_way.difference == pytest.approx(-one_way.difference)
    assert (other_way.low, other_way.high) == pytest.approx((-one_way.high, -one_way.low))
    assert other_way.p_value == pytest.approx(one_way.p_value)


def test_interval_contains_the_true_difference_in_95_percent_of_cases():
    # True rates 1.5% and 1.8%, about the size seen in headline tests. 4,000 simulated tests:
    # the standard deviation of the share is 0.35 percentage points.
    rng = np.random.default_rng(20270102)
    clicks = rng.binomial(3_500, [0.015, 0.018], size=(4_000, 2)).tolist()

    results = [compare(Variant(3_500, a), Variant(3_500, b)) for a, b in clicks]
    share = sum(result.low <= -0.003 <= result.high for result in results) / len(results)

    assert 0.94 <= share <= 0.965


def test_interval_stays_between_minus_one_and_one():
    result = compare(Variant(1, 1), Variant(1, 0))

    assert -1 <= result.low <= result.high <= 1


@pytest.mark.parametrize(
    ("impressions", "clicks", "message"),
    [(-1, 0, "negative"), (10, -1, "negative"), (10, 11, "more clicks"), (0, 1, "more clicks")],
)
def test_rejects_impossible_counts(impressions, clicks, message):
    with pytest.raises(ValueError, match=message):
        Variant(impressions, clicks)


@pytest.mark.parametrize("value", ["5", 5.0, float("nan"), None])
def test_rejects_counts_that_are_not_whole_numbers(value):
    with pytest.raises(TypeError):
        Variant(10, value)
    with pytest.raises(TypeError):
        Variant(value, 0)


def test_a_variant_without_impressions_has_no_click_rate():
    with pytest.raises(ValueError, match="without impressions"):
        compare(Variant(0, 0), Variant(100, 5))


@pytest.mark.parametrize("alpha", [0, 1, 5, float("nan")])
def test_rejects_an_impossible_alpha(alpha):
    with pytest.raises(ValueError, match="alpha"):
        compare(Variant(100, 5), Variant(100, 5), alpha=alpha)
