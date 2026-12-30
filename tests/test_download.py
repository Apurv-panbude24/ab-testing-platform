import hashlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ab_testing_platform.download import download
from ab_testing_platform.errors import IngestError
from ab_testing_platform.sources import Source

CONTENT = b"id,clicks\n1,10\n2,20\n"


@pytest.fixture
def server():
    """A local web server that gives the queued (status, body) answers, then CONTENT."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.requests += 1
            status, body = self.server.answers.pop(0) if self.server.answers else (200, CONTENT)
            self.send_response(status)
            self.send_header("Content-Length", str(len(CONTENT)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.requests, http.answers = 0, []
    thread = threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield http
    http.shutdown()
    http.server_close()
    thread.join()


@pytest.fixture
def source(server):
    return Source(
        name="sample",
        url=f"http://127.0.0.1:{server.server_port}/sample",
        filename="sample.csv",
        size=len(CONTENT),
        sha256=hashlib.sha256(CONTENT).hexdigest(),
        table="sample",
        header=("id", "clicks"),
        numeric_columns=("id", "clicks"),
        expected_rows=2,
    )


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def test_saves_the_file(source, tmp_path):
    path = download(source, tmp_path / "raw")

    assert path == tmp_path / "raw" / "sample.csv"
    assert path.read_bytes() == CONTENT
    assert list(path.parent.iterdir()) == [path]


def test_does_not_fetch_a_file_that_is_already_there(source, server, tmp_path):
    download(source, tmp_path)
    download(source, tmp_path)

    assert server.requests == 1


def test_replaces_a_damaged_local_file(source, tmp_path):
    (tmp_path / "sample.csv").write_bytes(b"damaged")

    assert download(source, tmp_path).read_bytes() == CONTENT


@pytest.mark.parametrize("body", [CONTENT.replace(b"20", b"21"), CONTENT + b"3,30\n"])
def test_wrong_content_fails_and_leaves_nothing_behind(source, server, tmp_path, body):
    # No length header, so the client reads until the connection closes.
    server.answers = [(200, body)]
    server.RequestHandlerClass.send_header = lambda self, *header: None

    with pytest.raises(IngestError, match="checksum"):
        download(source, tmp_path)

    assert list(tmp_path.iterdir()) == []
    assert server.requests == 1


@pytest.mark.parametrize("answer", [(503, b""), (429, b""), (200, CONTENT[:5])])
def test_tries_again_after_a_temporary_problem(source, server, tmp_path, answer):
    server.answers = [answer, answer]

    assert download(source, tmp_path).read_bytes() == CONTENT
    assert server.requests == 3


def test_gives_up_after_three_attempts(source, server, tmp_path):
    server.answers = [(503, b"")] * 5

    with pytest.raises(IngestError, match="after 3 attempts"):
        download(source, tmp_path)

    assert server.requests == 3
    assert list(tmp_path.iterdir()) == []


def test_does_not_retry_a_missing_file(source, server, tmp_path):
    server.answers = [(404, b"")]

    with pytest.raises(IngestError, match="404"):
        download(source, tmp_path)

    assert server.requests == 1
