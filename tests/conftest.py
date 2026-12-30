import hashlib
import os
import socket

import psycopg
import pytest

from ab_testing_platform import database
from ab_testing_platform.sources import Source

TEST_DATABASE = "ab_testing_test"

# Doubled quotes, commas, HTML, a line break inside a field and an empty value.
SAMPLE_CSV = (
    ",text,clicks,rate\n"
    '0,"<p>She said ""yes, really""</p>",10,0.1\n'
    '1,"two\nlines",20,0.2\n'
    "2,♥ plain,,10000000000.00000000000000000001\n"
)


@pytest.fixture
def sample_file(tmp_path):
    path = tmp_path / "sample.csv"
    path.write_bytes(SAMPLE_CSV.encode())
    return path


@pytest.fixture
def sample():
    return Source(
        name="sample",
        url="http://127.0.0.1/sample",
        filename="sample.csv",
        size=len(SAMPLE_CSV.encode()),
        sha256=hashlib.sha256(SAMPLE_CSV.encode()).hexdigest(),
        table="sample",
        header=("", "text", "clicks", "rate"),
        numeric_columns=("source_index", "clicks", "rate"),
        expected_rows=3,
    )


@pytest.fixture(scope="session")
def test_database():
    """The name of a separate database, so that tests never touch the real raw tables."""
    if not os.environ.get("POSTGRES_PASSWORD"):
        pytest.skip("database test: no .env with POSTGRES_PASSWORD, see README")
    settings = database.settings()
    try:
        socket.create_connection((settings["host"], int(settings["port"])), timeout=2).close()
    except OSError:
        pytest.skip("database test: PostgreSQL is not running, start it with: make up")
    with psycopg.connect(**settings, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", [TEST_DATABASE]
        ).fetchone()
        if not exists:
            connection.execute(f"CREATE DATABASE {TEST_DATABASE}")
    return TEST_DATABASE


@pytest.fixture
def connection(test_database):
    with database.connect(dbname=test_database) as connection:
        connection.execute("DROP SCHEMA IF EXISTS raw CASCADE")
        connection.commit()
        yield connection
