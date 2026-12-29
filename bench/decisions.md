# Can a reader find the edit?

We made twenty changes to an invented park, each in Python, Rust and
TypeScript. We also renamed a local, moved a line and reversed the pit
rows without changing any verdict. See [the cases](decisions.py) and
[how to compare a pair](../docs/first-difference.md).

For one consequential edit alongside a harmless one, see the
[paired trials](decision-pairs.md).

## Reproduce

From a checkout with the build tools, run

```sh
uv run --locked python -m bench.decisions --out target/decision-final
uv run --locked python -m bench.decisions --out target/decision-final --replay
```

The first builds eight editions per language, each once, then captures
two runs per case. The second uses the saved recordings. Both write
the exact commands, machine, samples, planned answers and observed
lines to `scores.json` or `scores-replay.json`. The test selects expected
sites from the deliberately edited source by a unique phrase. It checks
the file and line on **both** sides as well as both verdicts. Controls
must return `same`. The comparator never receives the expected sites.

| Cases | Edit |
| --- | --- |
| 1–3 | Tighten the tether limit, exclude equality, compare at full precision |
| 4–6 | Read height before a guard, point at a missing pit, lose the last height |
| 7–9 | Raise the chute end, reduce pit depth, run water |
| 10–12 | Omit the wet flag, depth or link |
| 13–14 | Record a null depth, move the pit outside the landing |
| 15–17 | Move either tether endpoint, relax the limit |
| 18–20 | Choose another pit, cross the exact boundary, change a multiplier |

The first Rust build lost the source of the multiplier. LLVM had changed
multiplication by two into addition and placed the instruction on the
return line. The comparator declined that case. The recording build now
sends the actual operands, result and Rust caller from the quantity
method. The final build found both lines and answers for 20/20 edits
in each language. All nine controls stayed quiet.

## Time and cost

Linux 6.18.64 x86-64, Intel Xeon Platinum 8573C, four CPU quota, 16 GiB,
Python 3.12.14, Node 24.22.3, rustc 1.103.0-nightly (6f5af70d5).
Each pair below is median / p95, nearest rank for p95. Wall times in
seconds include concurrent builds. Each language reused its Cargo output
in a private tree. The first Rust compile includes the cold build.

| Work per language | n | Python | Rust | TypeScript |
| --- | ---: | ---: | ---: | ---: |
| Build both modules | 8 | 0.169 / 0.236 | 8.895 / 165.445 | 0.867 / 2.100 |
| Capture after compilation | 46 | 0.055 / 0.095 | 0.498 / 0.942 | 0.098 / 0.144 |
| Compare including reduction | 23 | 0.260 / 0.573 | 2.037 / 4.590 | 0.549 / 1.033 |
| Generate HTML | 23 | 0.0012 / 0.0020 | 0.0016 / 0.0111 | 0.0014 / 0.0195 |

Compilation and repeated judgement dominate these small examples.
On the final replay after the guard and geometry checks, comparison
including reduction took 0.431 / 0.671 s in Python, 3.055 / 5.568 s in
Rust and 0.573 / 1.285 s in TypeScript (23 turns each). Across all 69
comparisons this was 0.623 / 5.233 s, up from 0.572 / 4.417 s in the
first measurement. The build load also varied. We cannot attribute
that increase solely to the added checks.

The first command excludes file I/O around the timed stages. This
measures the comparison code in process. A separate CLI invocation
includes startup and the cost of reading and verifying the recordings.

## Six blind readers

Each fresh helper saw just one language and one format, without the
change list, the task description or the answer key. The controls were
excluded. Each reader got the same shuffled order, one pair at a time.
The page group saw the offline page as rendered by Chromium at 1250 by
940 CSS pixels with the full page captured. They could consult the HTML.
The report group saw the two ordinary JSON reports with passing keys.
Both groups were asked what specifically changed, the consequence and
what to mend or check. An explicit statement that evidence was missing
was allowed.

To repeat, use a private directory of trials per session. Run
`python -m bench.decisions` once to make the default trial directory.
Have one reader run `python -m bench.decision_reader py reports` and
another run `python -m bench.decision_reader py page`. Repeat the same
command with the answer as a single quoted final argument to see the
next case. Use `rs` and `ts` for the others. Keep the scores and source
of the experiment away from the readers.

One reviewer scored each answer against the edit list. Credit required
the changed input or rule and direction, the effect on the judgement
and a relevant repair or check. A specific correct explanation qualified
even if tentative. Listing several possible causes or only naming the
new distance did not identify which endpoint moved. The reports supported
good diagnoses of missing links and equality. They often lacked the
old reading or the changed field. See [case scores and times](decision-readings.json).

| Reader | Reports correct | Reports seconds | Page correct | Page seconds |
| --- | ---: | ---: | ---: | ---: |
| Python | 8/20 | 3.03 / 3.90 | 20/20 | 3.68 / 4.21 |
| Rust | 8/20 | 3.48 / 3.67 | 20/20 | 3.39 / 3.87 |
| TypeScript | 8/20 | 3.00 / 3.57 | 20/20 | 3.50 / 4.24 |
| Pooled | 24/60 | 3.21 / 3.90 | 60/60 | 3.50 / 4.21 |

The page took longer overall. Elapsed time covers tool delivery, model
response and submission. The screenshots were prepared in advance.
These are agent trials with one reader per cell and repeated examples
of two rules. They do not measure human reading speed. The readers used
development pages. Later changes clarify guard and null labels and show
additional rows needed for links.

## With recording off

Use two clean trees with their own release extensions, the same Python
version and the same toolchains. The reference tree for this run was
`e55fac8`. In each tree run

```sh
make measures
mkdir -p target/before
make foreign-plain rule=tests/park/rules/post_room.rs profiling=target/before
```

Then from the new tree run

```sh
uv run --locked python -m bench.decision_cost /workspace/baseline
```

The script opens 100,000 passing pits, keeps one judge per checkout on
one CPU, alternates which goes first and times `Judge.all` without
recording passes. After four warmups per checkout, 30 turns each gave
311.75 / 406.47 ms CPU on the reference and 304.50 / 403.69 ms CPU on
the branch. Builds ran alongside. This cannot resolve a small slowdown.
The normal judge installs no decision probes. The three ordinary
`post.room` modules and their JSON reports matched byte for byte.

Files cost space too. In the timed run each recording contained the
original input and two modules. Across 46 recordings per language the
median / p95 sizes in bytes were 41,904 / 42,947 for Python,
3,001,998 / 3,002,696 for Rust and 40,978 / 41,985 for TypeScript.
Count the files under `target/decision-final/evidence/LANGUAGE/*/*.rec`.
The Rust line information is particularly expensive.

## Check all the park bytes

The custom measurement module embeds the build path in a Rust panic
location. Building in two different directories first produced different
digests for that input, which then changed the rules using it. To hold
the input fixed, build in the same absolute directory for both revisions
or remap that prefix when building the reference module. These were
the reference commands here, from the reference tree after `make measures`.

```sh
cargo rustc --locked --lib --profile rule --target wasm32-unknown-unknown \
  -p park-measures -- --remap-path-prefix=/workspace/baseline/target=/workspace/loxodrome-rs/target
cargo run -q --locked -p loxodrome-schema -- measures tests/park/schema.toml \
  measures/lib.rs target/wasm32-unknown-unknown/rule/park_measures.wasm \
  tests/park/measures/park-measures.wasm
cmp tests/park/measures/park-measures.wasm /workspace/loxodrome-rs/tests/park/measures/park-measures.wasm
```

Run the [byte check](decision_bytes.py) in each clean tree with its own
extension, the same command path and installed TypeScript dependencies.
Build rules after matching the measurement bytes. The script can reuse
the ordinary Rust modules from `make test-native`. If changing inputs,
start with fresh build directories. For each module compare the original
Wasm and the ordinary report with pass recording on `tests/park/results.json`.
The script keeps stops because the park includes deliberately faulty rules.

```sh
/workspace/loxodrome-rs/.venv/bin/python /workspace/loxodrome-rs/bench/decision_bytes.py
diff -qr /workspace/baseline/target/plain-park /workspace/loxodrome-rs/target/plain-park
```

The run split the script by language using `--languages py ts`,
`--languages ts` and `--languages rs`.
Of 100 park sources, all 32 Python, 33 Rust and 34 buildable TypeScript
modules and their 99 reports matched byte for byte. This includes five
intentional stops. The remaining TypeScript fixture, `slide_early.ts`,
calls a measurement before judgement. Its compile refusal matched too.
This is one pass over the fixtures with the same tooling and map. It
does not prove byte stability for every project or compiler version.
