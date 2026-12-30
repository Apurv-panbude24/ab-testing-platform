"""What the load step decides without a database: reading the file and comparing the totals."""

import dataclasses
from decimal import Decimal

import pytest

from ab_testing_platform.errors import IngestError
from ab_testing_platform.load import Totals, check_totals, read_totals


def test_counts_rows_not_lines(sample, sample_file):
    totals = read_totals(sample, sample_file)

    assert totals.rows == 3
    assert totals.filled == {"source_index": 3, "text": 3, "clicks": 2, "rate": 3}


def test_sums_are_exact(sample, sample_file):
    totals = read_totals(sample, sample_file)

    # 0.1 + 0.2 is not 0.3 in floating point, and 30 digits do not fit a default Decimal.
    assert totals.sums == {
        "source_index": Decimal(3),
        "clicks": Decimal(30),
        "rate": Decimal("10000000000.30000000000000000001"),
    }


def test_refuses_other_columns(sample, sample_file):
    renamed = dataclasses.replace(sample, header=("", "text", "views", "rate"))

    with pytest.raises(IngestError, match="columns"):
        read_totals(renamed, sample_file)


def test_refuses_a_row_with_a_missing_field(sample, tmp_path):
    path = tmp_path / "short.csv"
    path.write_text(",text,clicks,rate\n0,a,1,0.5\n1,b,2\n")

    with pytest.raises(IngestError, match="row 2 has 3 fields"):
        read_totals(sample, path)


def test_refuses_text_in_a_numeric_column(sample, tmp_path):
    path = tmp_path / "text.csv"
    path.write_text(",text,clicks,rate\n0,a,many,0.5\n")

    with pytest.raises(IngestError, match="row 1, column clicks"):
        read_totals(sample, path)


TOTALS = Totals(rows=3, filled={"clicks": 2}, sums={"clicks": Decimal(30)})


def test_equal_totals_pass(sample):
    check_totals(sample, TOTALS, dataclasses.replace(TOTALS, sums={"clicks": Decimal("30.0")}))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"rows": 2}, "rows"),
        ({"filled": {"clicks": 3}}, "clicks"),
        ({"sums": {"clicks": Decimal(31)}}, "clicks"),
    ],
)
def test_different_totals_fail(sample, change, message):
    with pytest.raises(IngestError, match=message):
        check_totals(sample, TOTALS, dataclasses.replace(TOTALS, **change))


def test_an_unexpected_number_of_rows_fails(sample):
    with pytest.raises(IngestError, match="expected 4"):
        check_totals(dataclasses.replace(sample, expected_rows=4), TOTALS, TOTALS)
