# Day 2: statistics

**Goal:** tested functions that take counts and answer four questions: was the split right, which
variants differ, how is testing many variants paid for, and how much data is needed.

**Spec:** [docs/design.md](../design.md), day 2 only. No database access, no stored decisions.

**Stack:** day 1, plus SciPy. SciPy provides the chi-square test, the normal distribution and a root
finder. It is the standard library for this in Python, and it brings NumPy, used here in tests only.

All numbers below were fixed before any function ran on the real data.

## Decisions

### Planned split: equal shares, supported but not confirmed per test

The file has no column for the planned split. What the sources say:

- The [archive paper](https://doi.org/10.1038/s41597-021-00934-7) says the website picked the package
  for each browser session at random with Ruby's "RandomSample method". It never says "equal".
- It cites the Ruby 1.9.3 Array documentation. There,
  [`Array#sample`](https://ruby-doc.org/core-1.9.3/Array.html#method-i-sample) takes a random number
  times the length of the list, so every element has the same chance.
- A [later paper on the archive](https://arxiv.org/abs/2406.02611) says Upworthy assigned traffic
  "with equal probability" during the test phase. It says so twice (sections 2 and 4), without citing a
  source for it.

So an equal split follows from the method, as long as each package was in the list once. No source
confirms that for every test. Equal is the default, and any other split can be passed in.

### Split check: chi-square test, `invalid` below p = 0.0005

- 0.0005 is the limit Microsoft's experimentation team
  [publishes](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/)
  for this check.
- With 4,873 correctly split tests it would reject about 2 or 3 by chance (4,873 × 0.0005 = 2.4). The
  usual 0.05 would reject about 244, and 0.01 about 49.
- A fixed limit is used instead of a correction across all tests, because then the answer for one
  test does not change when other tests are loaded.
- The chi-square test is an approximation that needs enough data. If a variant should have had fewer
  than 5 impressions, the check gives no p-value and says `too little data`.

### Comparisons: every variant with every other one

- Nobody named a control, and there was none: the paper says writers and editors "did not have a
  concept of a control group". Picking the first row as control would be arbitrary.
- Comparing only the best variant with the rest would ignore that the best was picked by looking at
  the data. Comparing all pairs covers that.
- The family is one test: k variants give k(k-1)/2 comparisons. The chance of any false difference
  within one test is at most 5%.
- Across tests nothing is corrected, because each test leads to its own decision. A list of winners
  over thousands of tests would still hold false ones and needs its own correction.

### Interval and p-value: one calculation, so they cannot disagree

- Difference in click rate with the Agresti-Caffo interval (*The American Statistician*, 2000):
  add one click and one impression without a click to each variant, then use the usual normal formula.
  Without this, two variants with zero clicks get a standard error of zero and no usable answer.
- The p-value comes from the same adjusted difference and standard error as the interval.
- Correction: Bonferroni. Intervals use 5% / m, p-values are multiplied by m. So a corrected p-value
  is below 5% exactly when its interval excludes zero.
- Holm's method finds more, but has no matching simple intervals, so the two could contradict each
  other. Tukey's method is slightly sharper (limit 2.57 instead of 2.64 for 4 variants), which is not
  worth a harder explanation.
- The reported difference is the observed one. The interval is centred on the adjusted difference,
  so it is not exactly symmetric around the reported one.

### Smallest effect worth finding: 20% relative

- Relative, because click rates differ between tests. Half a percentage point is a third more clicks
  at a rate of 1.5% and almost nothing at 20%.
- 20% is a judgement, no source sets it. At the archive's published average (8,182,674 clicks from
  538,272,878 impressions, 1.52%) it means about 3 more clicks per 1,000 impressions.
- It is strict. At that rate it needs about 28,000 impressions per variant for two variants and
  43,000 for four, while the published average is about 3,600 per variant. Many tests will
  therefore end as `keep running`. That is an honest answer, not a reason to choose a larger effect:
  the paper says Upworthy did no power analysis.
- Power is 80%, per pair. The chance that one variant beats all others is lower.

### A small `decide` function

The limits above only make sense together, and the order of the checks matters, so it is code and not
only text. In this order:

1. `invalid`: the split check fails. No comparisons are returned.
2. `keep running`: too little data to check the split, or a variant without impressions.
3. `ship`: one variant is significantly better than every other one.
4. `do not ship`: no such variant, and every variant has the impressions needed for a 20% effect.
5. `keep running`: no such variant, and not enough impressions, or a click rate from which a 20% lift
   cannot be planned (no clicks at all, or a rate so high that 20% more would pass 100%).

A clear winner ships before the needed impressions are reached, because its interval already includes
the uncertainty of a small test. This only holds if the result is read once. Upworthy's editors could
watch a test and stop it, so real error rates are higher than 5%. Day 4 measures this effect.

## Edge cases

| Case | Result |
|---|---|
| Zero clicks in one or both variants | a normal result |
| Zero impressions | allowed in the split check, `ValueError` for a click rate |
| Clicks above impressions, negative counts | `ValueError` |
| Counts that are text, decimals or NaN | `TypeError` |
| One variant | `ValueError` |
| Fewer than 5 expected impressions | split check says `too little data` |
| Shares that do not add up to 1, or a wrong number of them | `ValueError` |
| Rates, levels or power outside 0 to 1, a lift that gives a rate of 1 or more | `ValueError` |
| Too few impressions to detect any effect | `ValueError` |

## Files

| File | Job |
|---|---|
| `src/ab_testing_platform/split.py` | `check_split(impressions, shares=None, threshold=0.0005) -> SplitCheck` |
| `src/ab_testing_platform/compare.py` | `Variant`, `compare(first, second, alpha=0.05) -> Difference`, `compare_all(variants, alpha=0.05) -> list[Comparison]` |
| `src/ab_testing_platform/power.py` | `impressions_needed(rate, lift, alpha=0.05, power=0.8) -> int`, `detectable_lift(rate, impressions, alpha=0.05, power=0.8) -> float` |
| `src/ab_testing_platform/decide.py` | `decide(variants, shares=None, ...) -> Decision` |

## Tasks

Each task starts with its failing test and ends with a commit.

1. **Split check.** Known values from the SRM FAQ by Lukas Vermeer; false-alarm rate on simulated
   correct splits; a wrong split is found; unequal plans; edge cases.
2. **Two variants.** Known values from the NIST Dataplot manual and statsmodels; how often the
   interval holds the true difference in simulations; edge cases.
3. **All pairs.** Known values from statsmodels; interval and p-value always agree; false-alarm rate
   per test on simulated tests without a difference.
4. **Power.** Known value from a published calculator; power reached in a simulation that uses the
   real comparison; both functions undo each other; edge cases.
5. **Decision.** One test per rule and for the order of the rules.
6. **README and design.** Then a read-only run on the real data to see that nothing fails.

## Changes after review

The thresholds, the 20% lift and the decision rules did not change. They were fixed before the
functions ran on the real data.

| Change | Why |
|---|---|
| The reason of `do not ship` and `keep running` says if some variants differ | Two good variants can both beat a third. "No winner" alone hid that. |
| `decide` refuses an infinite lift | It gave `keep running` instead of an error. |
| `compare_all` takes at most 100 variants | The number of pairs grows with the square. The data has at most 14 variants. |
| A difference too small to plan for is a `ValueError` | It ended in an unclear `OverflowError`. |
| The message about more clicks than impressions has no numbers | The error does not need to repeat the data. |
| More tests for the 0.0005 limit, alpha, power and the lower end of the interval | Deliberate mistakes there were not caught. |
| The docs explain power with several variants and looking again | 80% power holds for one pair, and a second look raises the rate of false winners. |

Known limit: if the plan is very uneven, a clearly wrong split can come out as `too little data`. With
planned shares of 99.95% and 0.05%, 4,000 and 4,000 impressions give that answer, because the small
variant should have had only 4.
