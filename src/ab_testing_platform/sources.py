"""The files this project loads, pinned to an exact version by size and checksum."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    filename: str
    size: int
    sha256: str
    table: str
    header: tuple[str, ...]
    numeric_columns: tuple[str, ...]
    expected_rows: int

    @property
    def columns(self) -> tuple[str, ...]:
        """Table column names. The Upworthy file leaves its first column, a row index, unnamed."""
        return tuple(name or "source_index" for name in self.header)


UPWORTHY = Source(
    name="upworthy",
    url="https://osf.io/download/3vqmp/",
    filename="upworthy-archive-exploratory-packages-03.12.2020.csv",
    size=14_260_949,
    sha256="8368313b060f4015a0c6fb34e6d788163cee29554144aba9390b14922eb9d8ce",
    table="upworthy_packages",
    header=(
        "",
        "created_at",
        "updated_at",
        "clickability_test_id",
        "excerpt",
        "headline",
        "lede",
        "slug",
        "eyecatcher_id",
        "impressions",
        "clicks",
        "significance",
        "first_place",
        "winner",
        "share_text",
        "square",
        "test_week",
    ),
    numeric_columns=("source_index", "impressions", "clicks", "significance", "test_week"),
    expected_rows=22_666,
)

ASOS = Source(
    name="asos",
    url="https://osf.io/download/hq8sc/",
    filename="asos_digital_experiments_dataset.csv",
    size=2_737_991,
    sha256="aa0cc3f8304fac545f232ec0bc363373f932919f6e72e28908958bc10651ce22",
    table="asos_experiments",
    header=(
        "experiment_id",
        "variant_id",
        "metric_id",
        "time_since_start",
        "count_c",
        "count_t",
        "mean_c",
        "mean_t",
        "variance_c",
        "variance_t",
    ),
    numeric_columns=(
        "variant_id",
        "metric_id",
        "time_since_start",
        "count_c",
        "count_t",
        "mean_c",
        "mean_t",
        "variance_c",
        "variance_t",
    ),
    expected_rows=24_153,
)

SOURCES = (UPWORTHY, ASOS)
