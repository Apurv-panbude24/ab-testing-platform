# Design

## Problem
An A/B test result is only useful if the test itself worked. If visitors were not split as planned, the winner can be an accident, and nothing in the click rates shows it.

This happened for real. In June 2024 the maintainers of the Upworthy Research Archive reported likely broken randomisation in 22% of its A/B tests, between 25 June 2013 and 10 January 2014. They suspect a caching problem. Source: https://upworthy.natematias.com/2024-06-upworthy-archive-update.html

This project is a pipeline that loads experiment data every day, checks each test before anyone reads its result, and only then says whether to ship, not ship or keep running.

## Data
| Source | Content | Licence | Used for |
|---|---|---|---|
| Upworthy Research Archive, https://osf.io/jd64p/ | headline tests, January 2013 to April 2015, impressions and clicks per variant | CC BY 4.0 | trust checks, test results |
| ASOS Digital Experiments Dataset, https://osf.io/64jsb/ | 78 online experiments with statistics over time | CC BY 4.0 | the effect of looking at a test too early |

Limits
- Both are aggregates. There is no visitor-level data, so methods that need it (such as CUPED) are out of scope.
- Development uses Upworthy's exploratory file. The confirmatory file stays unopened until the rules are fixed, then it is used once.
- The archive's maintainers discourage confirmatory research on tests from the broken period. Here that period is only used to test the trust check.

## Flow
    OSF files -> ingest (Python, checksum) -> PostgreSQL raw -> dbt staging and marts
              -> statistics (Python) -> decisions table -> API and report
    Airflow runs the steps every day, replaying the archive by date. Docker starts everything.

## Decisions a test can get
1. `invalid`: the split does not match the plan (sample ratio mismatch). No result is shown.
2. `keep running`: not enough data for the effect we want to find.
3. `ship` or `do not ship`: with effect, confidence interval and correction for several variants.

## Milestones
| Day | Work |
|---|---|
| 1 | README, structure, data sources, download with checksum, first load into PostgreSQL |
| 2 | Statistics: sample ratio check, difference in click rate with interval, correction for many variants, power |
| 3 | dbt models and data-quality tests, trust check measured against the known broken period |
| 4 | Early stopping on the ASOS data, tests, CI, Docker images |
| 5 | Airflow, logging, alerts, error handling |
| 6 | API and report, diagram, final README, one-command start, walkthrough |

Results are written down only after the code has produced them.
