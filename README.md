# ab-testing-platform

A pipeline that checks whether an A/B test can be trusted before anyone reads its result.

**Status:** day 1 of 6 is in progress. The table under [Milestones](#milestones) says what exists.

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

## Milestones

| Day | Work | Status |
|---|---|---|
| 1 | Data sources, download with checksum, first load into PostgreSQL | in progress |
| 2 | Statistics: sample ratio check, difference in click rate, correction for many variants, power | planned |
| 3 | dbt models and data-quality tests, trust check against the known broken period | planned |
| 4 | Early stopping on the ASOS data, CI, Docker images | planned |
| 5 | Airflow, logging, alerts, error handling | planned |
| 6 | API and report, diagram, one-command start | planned |

## Licence

Code: [MIT](LICENSE). Data: CC BY 4.0, owned by the authors cited above.
