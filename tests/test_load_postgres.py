"""The load step against a real PostgreSQL, in a separate test database."""

import dataclasses
import hashlib

import pytest

from ab_testing_platform.errors import IngestError
from ab_testing_platform.load import load

EXPECTED = [
    ("0", '<p>She said "yes, really"</p>', "10", "0.1"),
    ("1", "two\nlines", "20", "0.2"),
    ("2", "♥ plain", None, "10000000000.00000000000000000001"),
]


def rows(connection):
    return connection.execute(
        "SELECT source_index, text, clicks, rate FROM raw.sample ORDER BY source_index"
    ).fetchall()


def test_values_arrive_unchanged(connection, sample, sample_file):
    assert load(connection, sample, sample_file) == 3

    assert rows(connection) == EXPECTED


def test_adds_file_name_and_load_time(connection, sample, sample_file):
    load(connection, sample, sample_file)

    result = connection.execute(
        "SELECT DISTINCT source_file, loaded_at BETWEEN now() - interval '1 minute' AND now() "
        "FROM raw.sample"
    ).fetchall()
    assert result == [("sample.csv", True)]


def test_a_second_load_adds_nothing(connection, sample, sample_file):
    load(connection, sample, sample_file)
    load(connection, sample, sample_file)

    assert rows(connection) == EXPECTED


def test_a_rejected_load_keeps_the_previous_rows(connection, sample, sample_file, tmp_path):
    load(connection, sample, sample_file)
    content = b",text,clicks,rate\n0,only row,1,1\n"
    other_file = tmp_path / "other.csv"
    other_file.write_bytes(content)
    # The right checksum, but one row instead of the expected three.
    other = dataclasses.replace(sample, sha256=hashlib.sha256(content).hexdigest())

    with pytest.raises(IngestError, match="expected 3"):
        load(connection, other, other_file)

    assert rows(connection) == EXPECTED


def test_a_quoted_empty_value_stays_an_empty_string(connection, sample, tmp_path):
    content = b',text,clicks,rate\n0,"","",1\n'
    path = tmp_path / "quoted.csv"
    path.write_bytes(content)
    source = dataclasses.replace(
        sample, sha256=hashlib.sha256(content).hexdigest(), expected_rows=1
    )

    load(connection, source, path)

    assert rows(connection) == [("0", "", "", "1")]


def test_refuses_a_missing_or_changed_file(connection, sample, sample_file, tmp_path):
    with pytest.raises(IngestError, match="is missing"):
        load(connection, sample, tmp_path / "nothing.csv")

    sample_file.write_text("changed")
    with pytest.raises(IngestError, match="wrong checksum"):
        load(connection, sample, sample_file)
