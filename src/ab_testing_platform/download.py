"""Downloads a source file and keeps it only if its checksum is right."""

import hashlib
import logging
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from pathlib import Path

from ab_testing_platform.errors import IngestError
from ab_testing_platform.sources import Source

log = logging.getLogger(__name__)

ATTEMPTS = 3
TIMEOUT_SECONDS = 30
CHUNK_BYTES = 1024 * 1024
TEMPORARY_STATUS = {408, 429, 500, 502, 503, 504}


class _ConnectionCut(Exception):
    pass


def has_right_checksum(source: Source, path: Path) -> bool:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == source.sha256


def download(source: Source, data_dir: Path) -> Path:
    """Return the path of the checked file, downloading it only if needed."""
    target = data_dir / source.filename
    if target.is_file():
        if has_right_checksum(source, target):
            log.info("%s: already downloaded, checksum is right", source.name)
            return target
        log.warning("%s: the local file has a wrong checksum, downloading it again", source.name)

    data_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    try:
        _fetch_with_retries(source, partial)
        if not has_right_checksum(source, partial):
            raise IngestError(
                f"{source.name}: wrong checksum for {source.url}. The file at the source is not "
                "the version this project was built on. Nothing was saved."
            )
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    log.info("%s: downloaded %s bytes, checksum is right", source.name, f"{source.size:,}")
    return target


def _fetch_with_retries(source: Source, partial: Path) -> None:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            _fetch(source, partial)
            return
        except urllib.error.HTTPError as error:
            if error.code not in TEMPORARY_STATUS:
                raise IngestError(f"{source.name}: {source.url} answered {error}") from error
            problem = error
        except (
            urllib.error.URLError,
            HTTPException,
            ConnectionError,
            TimeoutError,
            _ConnectionCut,
        ) as error:
            problem = error
        log.warning("%s: attempt %d of %d failed: %s", source.name, attempt, ATTEMPTS, problem)
        if attempt < ATTEMPTS:
            time.sleep(2**attempt)
    raise IngestError(f"{source.name}: download failed after {ATTEMPTS} attempts: {problem}")


def _fetch(source: Source, partial: Path) -> None:
    request = urllib.request.Request(source.url, headers={"User-Agent": "ab-testing-platform"})
    received = 0
    with (
        urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response,
        partial.open("wb") as file,
    ):
        # A file that is too long is wrong anyway, so stop there instead of filling the disk.
        while received <= source.size and (chunk := response.read(CHUNK_BYTES)):
            file.write(chunk)
            received += len(chunk)
    if received < source.size:
        raise _ConnectionCut(f"got {received:,} of {source.size:,} bytes")
