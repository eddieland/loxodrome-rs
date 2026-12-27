# Renaming two frames shortened a rope by a metre

One post carried a net and a slide. Both had an end equally close to it. `post.rope` followed the first one in ID order.
The same drawing needed **19 m** under one set of names and **18 m** under another. Try the reduced case yourself.

```bash
uv run lox fuzz tests/park/rules/post_rope.py --seed 1
```

Case 3 prints both answers and an `Example` expecting the original answer under the new names. Decide how to resolve
the tie. Add any printed imports, paste the example beside yours and run `lox try`. Review proposed gap reasons.
For a stop, the example tentatively expects a pass. Keep the exact rows with `--json` too. Drawings in metres
cannot always reproduce grid rounding, a bad row or an absent column.

## Try your own rule

```bash
lox fuzz rules/tree_load.py
lox fuzz . --seed 42 --cases 200 --seconds 60
lox fuzz rules/tree_load.py --against earlier.wasm
lox fuzz rules/tree_load.py --against 'cmd:python old.py' --tolerance-mm 2
```

Run from the folder where imports begin. Give a rule in `rules/`, its folder, the folder with `schema.toml` or the schema itself.
A folder takes one file per stem, preferring Python, then Rust, then TypeScript. The wheel builds Python. Use a checkout
for Rust, TypeScript and building custom measurements. A compiled rule elsewhere takes `--schema path/to/schema.toml`.
Only run trusted sources and commands. Fuzzing can run even when an example fails.

The default is **64 maps per rule, seed 1, 19 seconds for the whole command** including builds. Allow more for cold builds.
Exit 0 means the requested run finished without a witness, 1 means a witness, 2 means setup failed or the run was incomplete.
Keep the same schema, modules, settings, options and seed to replay the stream. Case numbers start at zero.
Reduction tries deleting rows and their links, fields, list entries and vertices, then simplifying values. It repeats until
no such step keeps the failure or time runs out. This is a local minimum.

A small generator in the shared engine uses the compiler's reads, the checked piece plan's dependencies and both versions'
settings. One fixed-width random stream per case works for all three languages without installing Hypothesis or fast-check.
It tries both sides of the reach and limits, equality, exception selectors, choices, explicit none, omitted values,
unknown heights, repeated and empty links, touching and crossing shapes, endpoints, coincidences and the date line. Every ordinary map
must pass schema validation. `--faulty` damages one subject per map and checks for stops, repeatability and any reference.

## Read a failure

`--skip ids` drops one check. Repeat the option or scope it to one rule with `--skip post.rope=ids`.

| Check | What would explain a difference |
| --- | --- |
| Stop | A valid rule must finish. Check declared reach and the allowed step budget. Stops always count, including intentional traps in test fixtures. |
| `repeat` | A second judgement in reverse order on the same instance exposes retained state. A rule's answers must survive this. |
| `rows` | Reversing the tables preserves explicit link order. An input that uses row order to mean priority needs an explicit priority field. |
| `ids` | A tied nearest neighbour or a reverse link can use lexical order. Literal IDs in exceptions stay fixed. A different missing neighbour named in the same gap is ignored. |
| `pieces` | Checked workers receive a complete snapshot and reply in reverse order. Missing evidence can explain a difference in production. A hole here is a failure. Check `split` for actual multi-piece maps. |
| `edit` | The host warms its cache, replaces a row and compares with a fresh load. An edit history may matter to a different application. Snapshot rules must agree. |
| `omit` | Withholding a field or height may create a gap. A finding and a pass must never swap. A rule explicitly testing data completeness may intend this. Counts of wholly absent columns have no per-row verdict. |

Moving a drawing can change rounding or bearings. Reversing a line exchanges its ends and may reverse a slope.
Neither is assumed safe. The report lists untried checks, unmatched exception selectors and unseen sides of compiled
`if` and `br_if` instructions. A separate copy records these on original cases. Locations can include compiler checks.
Optimised-away conditions are invisible. Consider an example for each missed side.

## Compare versions

Use one rule ID and schema. For example, add `--against tests/park/rules/post_rope.rs` to the first command.
Both get the same map. Comparison preserves duplicate keys and checks measured values, gaps and absent columns.
A command receives one JSON [row map](../README.md#a-map) on stdin per invocation and has up to three seconds.
It returns just findings on stdout, either an array or an object containing `findings`.

```json
[{"key":"post.rope/t3_1","measured":18000,"unit":"mm"}]
```

Omitting the unit uses the main limit's unit. Only lengths get a tolerance. A failed command or malformed output
makes the run incomplete. To accept a deliberate change, copy the exact reported differences into a JSON array
and pass `--differences intended.json`. A different value on the same key still fails.

```json
[{"key":"post.rope/t3_1","actual":[["mm",18000]],"expected":[["mm",19000]]}]
```

## What the park caught

`uv run python tests/fuzz_faults.py` makes private copies, checks the clean controls and times ten separate CLI runs
per mode, including startup and reduction, excluding compilation and controls. With seed 1 the reference run caught
**10/10 in 5.159 s**. Without it **5/10 in 7.034 s** exposed short reach, first neighbour only, an unknown height
treated as none, row order and retained state. The reference also exposed the wrong side of a limit, a unit error,
a missing exception, the wrong line end and a pair counted twice.

Of 61 park sources, `slide_early.ts` deliberately fails to build. The other 60 ran on 3,123 maps in total with
seed 1 and extra time for builds and `post.counts`. The 45 clean runs and 15 witnesses break down as follows.

* Five stops came from the overflow, empty-list and resource fixtures (`post.doubles`, `post.stops`, `post.fills`).
  The sixth deliberate failure, `post.keeps`, gave two answers on one post.
* In all three languages IDs changed the rope measurement, swapped the pins in `post.passage` and switched
  `post.clear` between a finding and a missing-link gap on tied frames. All 34 comparisons with Python agreed
  over 64 maps each, rerunning these three rules with `--skip ids`.

The initial runs reached all 21 exception entries and 977 of 1,786 compiled branch outcomes. The instrumented
`post.counts` copy exhausted its budget on 27 maps. Its unmodified module completed all 64.
