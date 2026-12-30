"""Connects to PostgreSQL with the settings from the environment."""

import os

import psycopg

from ab_testing_platform.errors import IngestError


def settings() -> dict[str, str]:
    password = os.environ.get("POSTGRES_PASSWORD")
    if not password:
        raise IngestError("POSTGRES_PASSWORD is not set. Copy .env.example to .env and set it.")
    return {
        "host": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "port": os.environ.get("POSTGRES_PORT", "5442"),
        "user": os.environ.get("POSTGRES_USER", "ab_testing"),
        "dbname": os.environ.get("POSTGRES_DB", "ab_testing"),
        "password": password,
    }


def connect(**overrides: str) -> psycopg.Connection:
    values = settings() | overrides
    try:
        return psycopg.connect(**values, connect_timeout=5)
    except psycopg.OperationalError as error:
        raise IngestError(
            f"Cannot connect to PostgreSQL at {values['host']}:{values['port']}. "
            f"Is it running? Start it with: make up. Details: {' '.join(str(error).split())}"
        ) from error
