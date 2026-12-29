# Which change decided the verdict?

[The trial](decision_pairs.py) makes 380 pairs of edits to an invented park.
For each pair it records the original, each edit alone, and the two edits
together. These four inputs must be distinct. The consequential edit alone
and the combined edit must give a finding. The other two runs must pass.
A broken fixture stops the trial.

Only the original and combined recordings go to the comparator. Half the
pairs run in reverse. The script declares a source phrase and reading
identity in advance. The phrase must identify one line in each listing.
A correct answer needs both verdicts, both source files and lines, and
the specified operation and reading on both sides. For example, reaching
the height expression but pointing at the wrong vertex counts as a wrong
reading. Cases with a wrong line count once, even if the value is wrong too.

| Rule | Consequential edit | Other edit |
| --- | --- | --- |
| Chute steepness | Raise one end beyond 700 mm/m | Lower the opposite end |
| Chute run | Exceed one of two height limits | Change the other height within its limit |
| Chute over sand | Raise the chute or reduce the sand | Partially offset the change |
| Wet chute | Multiply the wet height by three | Change a multiplier in a false guard and move the calculation |
| Clearance | Move the post closer | Extend the frame, with the same distance read twice in the callback |
| Bare chute | Move the chute north of its post | Extend the chute without adding a mark |
| Slide gap | Move one net too far away | Bring the other net closer |

Each family has 20 variations per language. Only the Python park has
the slide gap rule. These are variations of seven scenarios. They do not
estimate an error rate on arbitrary rules.

## Reproduce

Install the [checkout tools](../CONTRIBUTING.md) and TypeScript dependencies.
From the repository root, run

```sh
.venv/bin/python -m bench.decision_pairs --out target/decision-pairs-new
.venv/bin/python -m bench.decision_pairs --out target/decision-pairs-new --replay
```

The second command checks the fixtures again and writes the expected and
observed visits, raw timings and counts to `scores-replay.json`. Keep the
output directory private. To see a pair, run

```sh
pair=target/decision-pairs-new/py/gap-00
.venv/bin/lox difference "$pair/before.rec" "$pair/after.rec" --html "$pair/nets.html"
```

For the baseline, use a second checkout of `ef8419c` with its matching
native package and copy just `bench/decision_pairs.py` into it. Use
`target/decision-pairs` as the output directory there. Each revision
needs its own recordings, since the Rust quantity probe changed. The timed
runs here used the same scoring script with the baseline Python package
and native extension selected through `PYTHONPATH` for the first run.

## Results

Each row counts comparisons. “Wrong reading” means the lines matched but
the chosen operation, partner or place was wrong. A wrong line includes
a wrong file or line in either edition.

| Comparator | Language | Pairs | Correct | Wrong line | Wrong reading | Cannot tell | Median (s) | p95 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ef8419c | Python | 140 | 40 | 60 | 20 | 20 | 0.212 | 0.594 |
| ef8419c | Rust | 120 | 30 | 60 | 10 | 20 | 0.770 | 2.646 |
| ef8419c | TypeScript | 120 | 30 | 60 | 10 | 20 | 0.163 | 0.287 |
| ef8419c | All | 380 | 100 | 180 | 40 | 60 | 0.256 | 2.204 |
| 999e8ea | Python | 140 | 140 | 0 | 0 | 0 | 0.294 | 0.635 |
| 999e8ea | Rust | 120 | 120 | 0 | 0 | 0 | 1.420 | 4.679 |
| 999e8ea | TypeScript | 120 | 120 | 0 | 0 | 0 | 0.370 | 0.645 |
| 999e8ea | All | 380 | 380 | 0 | 0 | 0 | 0.422 | 3.640 |

We ran each saved pair once per revision, baseline first, on Linux
6.18.64 x86-64 on an Intel Xeon Platinum 8573C with a four-CPU quota
and 16 GiB of memory. Timings cover the comparison, including validation, replay and
map reduction. They exclude reading the files, building the modules,
capturing the inputs and rendering the page. The p95 uses nearest rank.
Builds and the repository checks finished before the timed runs.
The extra executions cost about 65% more time at both the median and
the p95. Ordinary judgements do not run these experiments.

The [single edits and controls](decisions.md) also ran again with fresh
builds. All 60 edits and nine controls matched. Replaying the earlier
recordings gave 68 matches and one abstention. The old Rust probe could
observe a multiplier but could not restore the value. Recording again
with the current build allows that test.

## Limits of the trial

A separate review tried changes that cancel, reorder endpoints, change
units and links together, or affect both the lengths and coverage of
searches. Those checks exposed mistakes during development. The
[regression tests](../tests/test_difference_counterfactuals.py) include
cases where no single line can be justified. A comparison that declines
to choose still needs investigation. The paired trials above have one
answer by construction.
