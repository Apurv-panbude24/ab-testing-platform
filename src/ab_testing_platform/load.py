"""Loads a source file into the `raw` schema and proves that it arrived complete.

PostgreSQL parses the file with COPY, Python's csv module parses it a second time, and the load is
committed only if both agree on rows, non-empty values and exact sums.
"""

import csv
import logging
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation
from pathlib import Path

import psycopg
from psycopg import sql

from ab_testing_platform.download import has_right_checksum
from ab_testing_platform.errors import IngestError
from ab_testing_platform.sources import Source

log = logging.getLogger(__name__)

SCHEMA = "raw"
CHUNK_BYTES = 1024 * 1024
# Enough digits that adding never rounds. PostgreSQL sums numeric values exactly.
EXACT = Context(prec=200)


@dataclass(frozen=True)
class Totals:
    rows: int
    filled: dict[str, int]
    sums: dict[str, Decimal]


def read_totals(source: Source, path: Path) -> Totals:
    """Count and add up the file with Python's csv parser."""
    rows = 0
    filled = dict.fromkeys(source.columns, 0)
    sums = dict.fromkeys(source.numeric_columns, Decimal(0))
    try:
        with path.open(encoding="utf-8", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = tuple(next(reader, ()))
            if header != source.header:
                raise IngestError(f"{source.name}: unexpected columns in {path.name}: {header}")
            for rows, fields in enumerate(reader, start=1):
                if len(fields) != len(header):
                    raise IngestError(
                        f"{source.name}: row {rows} has {len(fields)} fields, not {len(header)}"
                    )
                for column, value in zip(source.columns, fields, strict=True):
                    if value == "":
                        continue
                    filled[column] += 1
                    if column in sums:
                        sums[column] = EXACT.add(sums[column], _number(source, rows, column, value))
    except (csv.Error, UnicodeDecodeError) as error:
        raise IngestError(f"{source.name}: cannot read {path.name}: {error}") from error
    return Totals(rows, filled, sums)


def _number(source: Source, row: int, column: str, value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as error:
        raise IngestError(
            f"{source.name}: row {row}, column {column} is not a number: {value!r}"
        ) from error


def check_totals(source: Source, file: Totals, table: Totals) -> None:
    """Raise an error that names every difference between the file and the table."""
    problems = []
    if file.rows != source.expected_rows:
        problems.append(f"the file has {file.rows} rows, expected {source.expected_rows}")
    if table.rows != file.rows:
        problems.append(f"the table has {table.rows} rows, the file {file.rows}")
    for label, in_file, in_table in (
        ("non-empty values", file.filled, table.filled),
        ("sum", file.sums, table.sums),
    ):
        for column, value in in_file.items():
            if in_table[column] != value:
                problems.append(f"{column} {label}: table {in_table[column]}, file {value}")
    if problems:
        raise IngestError(f"{source.name}: load rejected, {'; '.join(problems)}")


def load(connection: psycopg.Connection, source: Source, path: Path) -> int:
    """Replace the source's table with the file's content and return the number of rows.

    Everything happens in one transaction. If anything fails, the previous rows stay.
    """
    if not path.is_file():
        raise IngestError(f"{source.name}: {path} is missing. Run the download first.")
    if not has_right_checksum(source, path):
        raise IngestError(f"{source.name}: {path} has a wrong checksum. Run the download again.")

    in_file = read_totals(source, path)
    try:
        with connection.transaction():
            _replace_rows(connection, source, path)
            check_totals(source, in_file, _table_totals(connection, source))
    except psycopg.Error as error:
        raise IngestError(f"{source.name}: load failed: {' '.join(str(error).split())}") from error
    log.info(
        "%s: %s rows in %s.%s, rows and sums match the file",
        source.name,
        f"{in_file.rows:,}",
        SCHEMA,
        source.table,
    )
    return in_file.rows


def _replace_rows(connection: psycopg.Connection, source: Source, path: Path) -> None:
    table = sql.Identifier(SCHEMA, source.table)
    names = sql.SQL(", ").join(map(sql.Identifier, source.columns))
    text_columns = sql.SQL(", ").join(
        sql.SQL("{} text").format(sql.Identifier(column)) for column in source.columns
    )
    connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(SCHEMA)))
    connection.execute(
        sql.SQL(
            "CREATE TABLE IF NOT EXISTS {} "
            "({}, source_file text NOT NULL, loaded_at timestamptz NOT NULL)"
        ).format(table, text_columns)
    )
    connection.execute(
        sql.SQL("CREATE TEMPORARY TABLE incoming ({}) ON COMMIT DROP").format(text_columns)
    )
    with (
        connection.cursor() as cursor,
        path.open("rb") as file,
        cursor.copy("COPY incoming FROM STDIN (FORMAT csv, HEADER, ENCODING 'UTF8')") as copy,
    ):
        while chunk := file.read(CHUNK_BYTES):
            copy.write(chunk)
    connection.execute(sql.SQL("TRUNCATE {}").format(table))
    connection.execute(
        sql.SQL(
            "INSERT INTO {} ({}, source_file, loaded_at) SELECT {}, %s, now() FROM incoming"
        ).format(table, names, names),
        [path.name],
    )


def _table_totals(connection: psycopg.Connection, source: Source) -> Totals:
    counts = [
        sql.SQL("count(nullif({}, ''))").format(sql.Identifier(column)) for column in source.columns
    ]
    sums = [
        sql.SQL("coalesce(sum(nullif({}, '')::numeric), 0)").format(sql.Identifier(column))
        for column in source.numeric_columns
    ]
    query = sql.SQL("SELECT count(*), {} FROM {}").format(
        sql.SQL(", ").join(counts + sums), sql.Identifier(SCHEMA, source.table)
    )
    rows, *values = connection.execute(query).fetchone()
    return Totals(
        rows,
        dict(zip(source.columns, values[: len(counts)], strict=True)),
        dict(zip(source.numeric_columns, values[len(counts) :], strict=True)),
    )
