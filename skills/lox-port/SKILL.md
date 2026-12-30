---
name: lox-port
description: Move an existing check from another system to loxodrome. Match its verdicts, compare against the old checker and collect differences for human review.
---

# Port one check

1. Read the old check, its settings and the written requirement. Run only
   trusted code. Before writing code, put the promise in one sentence.
   Get a named role to agree. Record their answer. Ask what to do where
   the old code and the promise differ. Keep unanswered questions open.
2. Freeze the old checker and a representative map. Record what it did
   for **each occurrence**, including passes. Give the new rule a permanent
   id. Search before adding it. Use the project's schema and Python rules
   as patterns. For a new project, see [preparing the map](references/compare.md).
   Source builds can reformat rules.

   Before writing a measurement or computing it outside the rule, search
   by what it does. Check the measurements even if no rule matches. See
   “Find a measurement” in the Python guide under “Write a rule”.
   For example, `kinds.py` supplies `own_crossings` and `crossings`.

   ```sh
   lox find . --words "crosses itself"
   ```
3. Work out edge examples before coding. Return the reading. For Python,
   put severity and exceptions on `@rule` and each value and reason on its
   limit. Write literals even if the old check named a constant. Use TOML
   for shared numbers, shared rules or independent review.
   Match the old answers first where possible. Keep a failing case
   for each conflict. Follow [the comparison procedure](references/compare.md)
   for the whole map, generated cases and later engine changes.
   Check the folder before comparing results.

   ```sh
   lox check .
   ```

   Check runs each Python rule’s examples in Python and WebAssembly. Compile alone
   skips execution. The wheel builds Python only. For mixed folders and duplicate
   ids across languages, use `make judge use=FOLDER map=FILE` in a checkout.
   Judge the target map and read both `stopped` lists for row or profile failures.
4. Show a person every difference. Record their decision and reason beside
   each key. Fix the rule, input or expectation they identified. Repeat the
   comparison. Never approve a difference yourself.

The park's `notice.slow` rule checks a notice board with `"SLOW" in notice.words`.
Use `notice.words.includes("SLOW")` in TypeScript and
`notice.words()?.contains("SLOW")` in Rust. For `startswith` and `endswith`,
use `startsWith` and `endsWith` in TypeScript or `starts_with` and `ends_with`
in Rust. Compare exact UTF-8. Check case, composed and decomposed accents,
empty patterns, missing text and the 4096-byte limit on each operand.
Prepare any folding in the data.

For bends add `[quantity.Angle]` in the schema and import `turns` from
`kinds`. In `for corner, turn in turns(line):` keep signed values for
swings and use `abs(turn)` for sharpness. Check the old sign convention
against a right turn (+90°) and a reversal (+180°). Compare `_deg` and
`_mdeg` settings at a half unit. Check repeats and short legs separately.

If the old check guards an empty list, decide whether it invalidates
the row for every rule. If so, add `required = true` to the forward
`links` declaration. Compare `schema.required_link` and the dependent
gaps for omitted and empty lists. Use the search term `required:link`
to find rules that use a required link.

## Which links did the old checker count?

Forward lists keep written order and repeats. A reverse list gives each
source once in ascending map ID byte order. Try Z naming X twice and A
naming X once, with Z first in the table. X sees A then Z. Compare counts
and first choices after swapping rows and after renaming Z to 0.

For every entry, import experimental `incoming` from the rule library.
Use `incoming(x, Walk.after)` in Python or TypeScript, or
`incoming(x, Walk::AFTER)?` in Rust. X gets Z, Z, A. Compare concrete
tables by layout kind number, then live rows, then list entries.
Check the sequence supplied by the table or GeoParquet reader. A sort
can lose the original order. Checked pieces restore snapshot order and
kept maps preserve it. A report alone cannot tell you the order.
Both reads need the same evidence. Test a missing source list too.

## Ready to keep?

Give the reviewer one short sheet. Fill in each line with evidence or
**open**. A blank, open question or unexplained difference blocks sign-off.

- [ ] Stable rule id, owner, promise in one sentence, approving role and record of agreement **before code**.
- [ ] Questions and answers for missing values, rounding, equality, exclusions and every other ambiguity.
- [ ] Hand examples just inside and outside every limit, including equality, each exception and each missing input.
- [ ] All limits and reasons in settings. Keep thresholds out of the measuring function.
- [ ] Same map and settings, both reports with passes, difference list with reasons and human decisions. Zero unresolved.
- [ ] Search terms and hits, example results, fuzz seed, completed cases and any advice.
- [ ] Words checked against the project's stability policy (`docs/rule-stability.md` in the archive). Name each experimental word and its approval or remove it.
- [ ] Build's engine version, rule revision and location of source, settings, examples and comparison evidence.

For the first by id use `side = in_order(walk.beside)` from `loxodrome.rules`.
Skip an empty list before reading `side[0].pace`. Repeats remain.
For the fastest first use `in_order(side, lambda w: -w.pace)`.
Test tied readings in both input orders and a missing key.

For connected walks, import `reachable` and write
`side = reachable(walk, lambda w: w.beside + w.left.right_of + w.right.left_of)`.
Use `len(side)` for other walks. Add one for the start. Test a cycle, a shared
destination and a missing list. A third argument limits steps and gives
a gap if another thing is reachable. Pieces still need the whole component.
