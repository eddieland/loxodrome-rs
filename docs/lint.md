# Linting a rule

**Use a source frontend per language and share the checks.** Reuse the compiler’s tree for Python and TypeScript and read Rust with `syn` before optimisation.

Run `lox lint park/rules/garden.py` or `lox lint park`. Lint never imports rules, runs examples or changes verdicts. TypeScript needs the checkout, `npm ci` and the project’s `schema.toml`. Use `--json` for locations, fixes and reasons. Advice exits 0. With `--fail`, remaining findings exit 1. Input errors exit 2.

Append `# lox: allow L002 -- specification counts whole steps` on the reported line. Use `//` in Rust and TypeScript, and `#` on the setting for L003. A reason is required. Both formats count silenced findings. Shared settings count once.

## What was visible

Ranked by estimated harm × exposure, rounding first. I weighed silent passes above stops and extra work. There are no field rates. [Six seeds](fuzz-review.md) found 46 failures including repeats and deliberate traps. Examples accepted changes at 22 numeric sites. I excluded engine defects from the [wrong passes](../bench/wrong-passes.md) repaired in `33258fe`.

I reviewed 100 park and 36 frozen implementations (from `a74e4c6`), plus six mutated rules per language. The import-time trap `slide_early.ts` has no module. **P T R** mark plants located in Python, TypeScript and Rust. Numbers count park/frozen candidates, including intentional uses. Zero pairs omitted. A dash means missed. Rust bypasses the shared tree. **L** rows use the implemented checks on source plus settings. Other rows use screens and manual inspection.

| Risk | Wasm | Tree | Source | What the author can act on |
|---|---|---|---|---|
| 1 L001 hidden length | PT 4/0 | PT 2/0 | PTR 3/0 | Name the 731 mm filter |
| 2 L002 round then branch | P 1/1 | PT 2/2 | PTR 3/3 | Compare before rounding at 922 mm |
| 3 L003 coarse limit | PTR 3/0 | – | PTR 3/0 | Use 9000 mm or exact for 9 m |
| 4 L005 remeasure pin | PT | PT | PTR | Measure to the line, show the pin |
| 5 L004 equal readings | PT | PT | PTR | Declare a tolerance on the difference |
| 6 exact example on edge | PTR | – | PTR | Bracket 1500 mm on both sides |
| 7 short radius | PT 4/0 | PT 14/6 | PTR | 800 mm misses pairs up to 1500 mm |
| 8 first result | PTR 21/9 | PT 4/2 | PTR 3/0 | Check the next partner too |
| 9 unknown passes | PTR 12/12 | PT 14/2 | PTR | Missing depth cannot justify 0 mm |
| 10 IDs decide | PT 2/2 | PT 2/2 | PTR 3/3 | Rename a tied pair and replay |
| 11 missing emit | PTR 21/9 | PT 13/6 | PTR | Break skips the second partner |
| 12 dead reading | PTR | PT | PTR | Length discarded before counting |
| 13 repeated work | PTR | PT | PTR | Move constant length outside loop |
| 14 count by cuts | PTR 20/3 | PT 7/0 | PTR | Insert one collinear vertex and retest |

[Run the probe](../compiler/examples/flow.rs) with `cargo run -p loxodrome-compiler --example flow -- rule.wasm`. It follows named imports through locals, stack, conversions, comparisons and branches. The rule section gives limits, ranges and examples. Imports identify operations, sometimes only an opaque measurement. DWARF lines are optional. The tree preserves names and exits but lacks resolved settings and TypeScript examples.

Two module alarms mistook a 1 mm denominator floor for a gate. Four confused vertical clearance or a post prefilter with a search limit. Weak module screens count iteration, numeric reads, emits, duplicate lengths, loop calls and positions. Tree screens count searches, exits, nulls and calls. `chute.band` deliberately breaks the inner loop. `precedes` assigns ownership in `post.pair`. The first eligible frame in `post.clear` can change a gap to a finding on an ID tie without `precedes`.

Seven park and three frozen messages, all explained. `chute.enters` documents a fixed 3 m exception outside settings. `chute.run` tests 999 and 1000 mm yet 999.6 enters too. `post.rope` reads 10.4 m as 10 m. [A rounded pin](fuzz.md) moved 1499.478 to 1499.540 mm before `94f80f0`. The exact 1500 mm tether at (0,0) passed at 172 of 360 angles.

## Cost and placement

Wasm needs helper recognition, memory tracking, branch joins and call summaries. On nightly-2026-12-26 a Rust cdylib with fat LTO exposed 0/4 expression plants at opt-level 0 and 2/4 at 3 or s. Building both crate types at 3 exposed 0/4, as in Cargo and the table. A tree plus Wasm still pays this cost for Rust. Recheck the plants on toolchain changes. The readers track syntax and SDK names. Checks follow simple aliases. L003 covers literal primary metre limits. Macros, helpers, shadowing, computed settings and external profiles remain gaps.

Five-run median including startup, `--json`, four findings per file. One Python, TypeScript or Rust rule took 260, 857 or 177 ms respectively. A folder of 100 copies per language with distinct IDs took 5.47 s.

Ruff checks unused bindings. Mypy and tsc check types. A well-typed distance can still be rounded twice. Offer opt-in advice in `check`, refresh changed files in watch and underline lines in editors. Share the hypothetical coarse-unit `look` with `try`. Keep observed lost findings (`wrong`), changed limits, missing branches, repeated runs and map evidence there.
