import math

import numpy as np
import pytest

from ab_testing_platform.split import check_split


# Source of the expected p-values: https://lukasvermeer.nl/srm/docs/faq/
@pytest.mark.parametrize(
    ("impressions", "p_value", "status"),
    [
        ([502, 498], 0.8993431885613663, "ok"),
        ([600, 400], 2.5396285894708634e-10, "mismatch"),
    ],
)
def test_equal_split_matches_published_values(impressions, p_value, status):
    result = check_split(impressions)

    assert result.p_value == pytest.approx(p_value)
    assert result.status == status


def test_unequal_plan_matches_a_hand_calculation():
    # Planned 500, 250, 250: the statistic is 0 + 10²/250 + 10²/250 = 0.8. With three variants
    # (2 degrees of freedom) the chi-square p-value is exactly exp(-statistic / 2).
    result = check_split([500, 260, 240], shares=[0.5, 0.25, 0.25])

    assert result.p_value == pytest.approx(math.exp(-0.4))
    assert result.status == "ok"


def test_the_same_counts_depend_on_the_plan():
    assert check_split([9000, 1000]).status == "mismatch"
    assert check_split([9000, 1000], shares=[0.9, 0.1]).status == "ok"


@pytest.mark.parametrize("variants", [2, 4, 14])
def test_false_alarm_rate_on_correct_splits(variants):
    # 5,000 correctly split tests. At a limit of 5% about 250 false alarms are expected,
    # with a standard deviation of 15. The real limit would give 2 or 3, too few to measure.
    rng = np.random.default_rng(20270102)
    tests = rng.multinomial(3_500 * variants, [1 / variants] * variants, size=5_000)

    alarms = [check_split(test.tolist(), threshold=0.05).status == "mismatch" for test in tests]
    strict_alarms = [check_split(test.tolist()).status == "mismatch" for test in tests]

    assert 190 <= sum(alarms) <= 310
    assert sum(strict_alarms) <= 10


def test_finds_a_split_that_is_clearly_wrong():
    # One of four variants really gets 20% instead of 25% of the sessions.
    rng = np.random.default_rng(20270102)
    tests = rng.multinomial(14_000, [0.2, 0.8 / 3, 0.8 / 3, 0.8 / 3], size=200)

    assert all(check_split(test.tolist()).status == "mismatch" for test in tests)


def test_a_variant_without_impressions_is_a_mismatch():
    assert check_split([1000, 1000, 0]).status == "mismatch"


@pytest.mark.parametrize("impressions", [[0, 0], [0, 9], [4, 5]])
def test_too_little_data_gives_no_p_value(impressions):
    result = check_split(impressions)

    assert result.status == "too little data"
    assert result.p_value is None


def test_the_expected_count_decides_if_there_is_enough_data():
    # The smaller variant has 5 impressions but should have had 3.
    assert check_split([995, 5], shares=[0.997, 0.003]).status == "too little data"


def test_the_limit_lies_at_0_0005():
    # One more impression moves p from 0.000501 to 0.000465. Statistic 2 × 174² / 5000 = 12.1104
    # and 2 × 175² / 5000 = 12.25, with p = erfc(sqrt(statistic / 2)) for two variants.
    just_above = check_split([5174, 4826])
    just_below = check_split([5175, 4825])

    assert just_above.p_value == pytest.approx(math.erfc(math.sqrt(12.1104 / 2)))
    assert just_above.status == "ok"
    assert just_below.p_value == pytest.approx(math.erfc(math.sqrt(12.25 / 2)))
    assert just_below.status == "mismatch"


def test_five_expected_impressions_are_enough():
    assert check_split([5, 5]).p_value == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("impressions", "options", "message"),
    [
        ([], {}, "two variants"),
        ([100], {}, "two variants"),
        ([100, -1], {}, "negative"),
        ([100, 100], {"shares": [1.0]}, "one share per variant"),
        ([100, 100], {"shares": [0.5, 0.4]}, "add up to 1"),
        ([100, 100], {"shares": [1.0, 0.0]}, "above 0"),
        ([100, 100], {"shares": [float("nan"), 0.5]}, "above 0"),
        ([100, 100], {"threshold": 0}, "threshold"),
        ([100, 100], {"threshold": float("nan")}, "threshold"),
    ],
)
def test_rejects_invalid_input(impressions, options, message):
    with pytest.raises(ValueError, match=message):
        check_split(impressions, **options)


@pytest.mark.parametrize("value", ["100", 100.0, float("nan"), None])
def test_rejects_counts_that_are_not_whole_numbers(value):
    with pytest.raises(TypeError):
        check_split([value, 100])
