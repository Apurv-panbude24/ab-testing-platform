import socket

import pytest

from ab_testing_platform import cli
from ab_testing_platform.errors import IngestError
from ab_testing_platform.sources import ASOS, UPWORTHY


@pytest.fixture
def steps(monkeypatch):
    """Replace the network and the database, and record which steps ran."""
    done = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *error):
            pass

    monkeypatch.setattr(cli, "connect", Connection)
    monkeypatch.setattr(
        cli, "download", lambda source, data_dir: done.append(("download", source.name))
    )
    monkeypatch.setattr(
        cli, "load", lambda connection, source, path: done.append(("load", source.name, path))
    )
    return done


def test_download_only_downloads(steps, tmp_path):
    assert cli.main(["download", "--data-dir", str(tmp_path)]) == 0
    assert steps == [("download", "upworthy"), ("download", "asos")]


def test_load_only_loads(steps, tmp_path):
    assert cli.main(["load", "--data-dir", str(tmp_path)]) == 0
    assert steps == [
        ("load", "upworthy", tmp_path / UPWORTHY.filename),
        ("load", "asos", tmp_path / ASOS.filename),
    ]


def test_ingest_downloads_and_then_loads(steps):
    assert cli.main(["ingest"]) == 0
    assert [step[0] for step in steps] == ["download", "download", "load", "load"]


def test_an_expected_problem_is_one_line_without_a_stack_trace(monkeypatch, caplog, capsys):
    def fail(source, data_dir):
        raise IngestError("wrong checksum")

    monkeypatch.setattr(cli, "download", fail)

    assert cli.main(["download"]) == 1
    assert caplog.messages == ["wrong checksum"]
    assert "Traceback" not in capsys.readouterr().err


def test_a_database_that_is_down_is_an_expected_problem(monkeypatch, caplog):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    monkeypatch.setenv("POSTGRES_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_PORT", str(port))
    monkeypatch.setenv("POSTGRES_PASSWORD", "not-a-real-one")

    assert cli.main(["load"]) == 1
    assert "Is it running? Start it with: make up" in caplog.text


def test_a_missing_password_is_an_expected_problem(monkeypatch, caplog):
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    assert cli.main(["load"]) == 1
    assert "Copy .env.example to .env" in caplog.text


def test_a_folder_that_cannot_be_written_is_an_expected_problem(tmp_path, caplog):
    (tmp_path / "file").write_text("not a folder")

    assert cli.main(["download", "--data-dir", str(tmp_path / "file")]) == 1
    assert len(caplog.messages) == 1
