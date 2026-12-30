"""Command line: download the source files, load them into PostgreSQL, or both."""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from ab_testing_platform.database import connect
from ab_testing_platform.download import download
from ab_testing_platform.errors import IngestError
from ab_testing_platform.load import load
from ab_testing_platform.sources import SOURCES

log = logging.getLogger(__name__)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="ab-testing", description=__doc__)
    parser.add_argument(
        "command",
        choices=("download", "load", "ingest"),
        help="ingest runs download and then load",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/raw"),
        help="folder for the source files (default: %(default)s)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.command in ("download", "ingest"):
            for source in SOURCES:
                download(source, args.data_dir)
        if args.command in ("load", "ingest"):
            with connect() as connection:
                for source in SOURCES:
                    load(connection, source, args.data_dir / source.filename)
    except (IngestError, OSError) as error:
        log.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
