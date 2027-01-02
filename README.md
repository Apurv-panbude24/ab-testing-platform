# ab-testing-platform

A pipeline that checks whether an A/B test can be trusted before anyone reads its result.

**Status:** day 2 of 6. Both files download and load into PostgreSQL, and tested Python functions
check a split, compare variants and decide. They are not connected to the database yet, see
[Milestones](#milestones).

## Problem

An A/B test result is only useful if the test itself worked. If visitors were not split as
planned, the winner can be an accident, and nothing in the click rates shows it.

This happened for real. In June 2024 the maintainers of the Upworthy Research Archive
[reported](https://upworthy.natematias.com/2024-06-upworthy-archive-update.html) likely broken
randomisation in 22% of its A/B tests, between 25 June 2013 and 10 January 2014.

## Plan

Load experiment data every day, check each test first, and only then say `ship`, `do not ship`
or `keep running`. A test whose split does not match the plan is marked `invalid` and gets no
result. The full design is in [docs/design.md](docs/design.md).

## Data

| Source | Content | Licence |
|---|---|---|
| [Upworthy Research Archive](https://osf.io/jd64p/), exploratory file | headline tests, January 2013 to April 2015, impressions and clicks per variant | CC BY 4.0 |
| [ASOS Digital Experiments Dataset](https://osf.io/64jsb/) | 78 online experiments with statistics over time | CC BY 4.0 |

The data is not in this repository. Both sources are aggregates without visitor-level data.

Citations:

- Matias, J. N., Munger, K., Le Quere, M. A., Ebersole, C. (2021). The Upworthy Research Archive,
  a time series of experiments in U.S. media. *Scientific Data*.
  [doi:10.1038/s41597-021-00934-7](https://doi.org/10.1038/s41597-021-00934-7)
- Liu, C. H. B., Cardoso, Â., Couturier, P., McCoy, E. J. Datasets for Online Controlled
  Experiments. [arXiv:2111.10198](https://arxiv.org/abs/2111.10198)

## Run it

You need [uv](https://docs.astral.sh/uv/), Docker and `make`.

```bash
cp .env.example .env    # then set POSTGRES_PASSWORD in .env
make up                 # start PostgreSQL 17 on 127.0.0.1:5442 and wait until it is ready
make ingest             # download both files, then load them
make test               # needs no internet; database tests are skipped if PostgreSQL is not running
make lint
make down               # stop PostgreSQL, the data stays in its Docker volume
```

The steps also run on their own:

```bash
uv run ab-testing download
uv run --env-file .env ab-testing load
```

### What `ingest` does

**Download.** Each file goes to a temporary file first and is kept only if its SHA-256 checksum is
right. A file that is already there with the right checksum is not downloaded again. Network errors
are tried three times.

**Load.** Each file fills one table: `raw.upworthy_packages` and `raw.asos_experiments`.

- Source columns are stored as text, so values stay as published. Types come with the dbt models.
  Empty values are `NULL`. The first Upworthy column has no name in the file and is called
  `source_index`.
- Two columns are added: `source_file` and `loaded_at`.
- **Safe to run again:** a load replaces all rows of its table in one transaction, so nothing is
  duplicated. If it fails, the previous rows stay.
- Before the commit, the table is compared with the file: number of rows, number of non-empty values
  per column, and the exact sum of every numeric column. Row counts alone can hide a parsing error.
  The file is read by a second parser for this, not by the one that filled the table.

On the real files, `raw.upworthy_packages` holds 22,666 rows with 81,024,151 impressions and
1,231,208 clicks, and `raw.asos_experiments` holds 24,153 rows from 78 experiments. A second run
gives the same row counts.

### Statistics

The functions take counts, not database rows. `decide` runs the whole check for one test:

```python
from ab_testing_platform.compare import Variant
from ab_testing_platform.decide import decide

decision = decide([Variant(10_000, 150), Variant(10_000, 250), Variant(10_000, 160)])
decision.verdict  # 'ship'
decision.winner  # 1, the second variant
decision.comparisons[0].result  # first minus second: difference, low, high, p_value

decide([Variant(10_000, 150), Variant(12_000, 400)]).verdict  # 'invalid', uneven split
decide([Variant(3_500, 50), Variant(3_500, 55)]).verdict  # 'keep running'
```

| Function | Answers | Method |
|---|---|---|
| `check_split` | Were visitors split as planned? | chi-square test, mismatch below p = 0.0005 |
| `compare` | How far apart are two click rates? | Agresti-Caffo interval, p-value from the same calculation |
| `compare_all` | Which variants differ? | every pair, Bonferroni correction within one test |
| `impressions_needed` | How much data does a given lift need? | normal approximation, 80% power |
| `detectable_lift` | Which lift can this much data find? | the reverse of `impressions_needed` |
| `decide` | `invalid`, `keep running`, `ship` or `do not ship`? | rules in [docs/design.md](docs/design.md) |

The tests compare the functions with published examples and with statsmodels, and measure false
alarms, interval coverage and power on simulated tests.

Know before use:

- **Equal split is an assumption** unless you pass `shares`. The Upworthy file does not hold the
  planned split. The sources support an equal one, but none confirms it for every test.
- **The smallest lift worth finding, 20%, is a judgement.** At a click rate of 1.5% it needs about
  28,000 impressions per variant, so small tests often end as `keep running`. Change it with `lift`.
- **80% power is per pair.** A winner has to beat every other variant, so with more than two the
  chance to find a true one is lower. In a simulation `decide` answered `ship` in 82% of the tests
  with 2 variants, 74% with 3, 65% with 4 and 55% with 6. Setup: 3,000 simulated tests each, one
  variant at a 1.8% click rate and the others at 1.5%, every variant with 5% more impressions than
  `impressions_needed` gives for 1.5%, a 20% lift and the corrected level, NumPy seed 20270102.
- **The calculated need is slightly too low when one variant is better**, because `decide` plans with
  the click rate of all variants together.
- **A result may be read only once.** `keep running` means more data is needed, but looking again
  after more data raises the rate of false winners above 5%. Upworthy's editors could watch a test and
  stop it, so that data has the same problem. Day 4 measures the effect of looking too early.
- The correction covers one test, not a list of winners from many tests.

Every decision with its reason and source is in the
[day 2 plan](docs/plans/2027-01-02-day-2-statistics.md).

### Layout

```
src/ab_testing_platform/sources.py    the two files: URL, size, checksum, columns
src/ab_testing_platform/download.py   download, retries, checksum
src/ab_testing_platform/load.py       load and comparison with the file
src/ab_testing_platform/database.py   connection settings from the environment
src/ab_testing_platform/cli.py        the ab-testing command
src/ab_testing_platform/split.py      check of the planned split
src/ab_testing_platform/compare.py    difference in click rate, all pairs, correction
src/ab_testing_platform/power.py      impressions needed, detectable lift
src/ab_testing_platform/decide.py     one decision per test
tests/                                database tests use a separate database, ab_testing_test
```

## Milestones

| Day | Work | Status |
|---|---|---|
| 1 | Data sources, download with checksum | done |
| 1 | First load into PostgreSQL | done |
| 2 | Statistics: sample ratio check, difference in click rate, correction for many variants, power | done |
| 3 | dbt models and data-quality tests, trust check against the known broken period | planned |
| 4 | Early stopping on the ASOS data, CI, Docker images | planned |
| 5 | Airflow, logging, alerts, error handling | planned |
| 6 | API and report, diagram, one-command start | planned |

## Licence

Code: [MIT](LICENSE). Data: CC BY 4.0, owned by the authors cited above.
