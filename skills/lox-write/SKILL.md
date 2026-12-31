---
name: lox-write
description: Write or change a loxodrome rule from a requirement, or rewrite an old rule that returns Measured as a plain check. Search for an existing check, settle edge cases, set limits and test examples. For matching another system use lox-port.
---

# Write one rule

Work in the folder with `schema.toml`. Only build trusted code. Source commands
import it and Ruff can edit it. The wheel builds Python.

A Python rule takes its things first and then its numbers, and returns a
`check`, `Pass()`, `Fail("reason")`, `Skip("reason")` or a `Gap`. A rule from
0.1.1 returns `Measured` and still works. To bring one to this form follow
[rewrite](references/rewrite.md) instead of the steps below.

1. Read the schema. Search **before writing**. Substitute your field and question.

   ```sh
   lox find . Bin.level --json --limit 10
   lox find . --words "too full"
   lox find . --words "crosses itself"
   ```

   Check `cli.page` for omitted matches. Use `--json` alone for all results.

   Before writing a measurement or computing it outside the rule, search
   by what it does. Check the measurements even if no rule matches. See
   <https://github.com/eddieland/loxodrome-rs/blob/main/docs/python/write.md#find-a-measurement>.
   Import `own_crossings` for one line or `crossings` for two from `kinds.py`.

   Read the closest rule and its settings. A field hit means it can read the
   field. A word hit may just be a comment. Extend a suitable rule.
   For a park notice board, `notice.slow` tests `"SLOW" in notice.words`.
   Use `notice.words.startswith("SLOW")` or `notice.words.endswith("SLOW")`
   for the start or end. An empty pattern matches even empty text.
   Missing input or either text over 4096 UTF-8 bytes leaves a gap.
2. Say who gets one answer and what passes. **Ask the owner before coding**
   where two answers are plausible. Does equality pass? Which unit, exceptions,
   repeats, ties, absent readings and explicit none? Give a row where the
   choice matters. Leave disputed cases open until answered.
3. Work out the answers by hand first. At **each** edge give a pass and
   a failure. Use adjacent whole values for counts and rounded limits.
   For exact limits put both within one named unit of the edge.
   Repeat for exceptions. Omit a needed field.
   For a permit without geometry, return `Pass()` or `Fail("not signed")`
   and expect `fails("P", "not signed")`. Omit the pin only if no
   kind in the key declares geometry. Optional drawings count.
   Check the key, reading and pin. No findings alone cannot prove a pass.
4. Start with the [complete Python rule](references/bin.md). Put severity and
   exceptions on `@rule`, each limit in the signature with its value, unit,
   rounding and reason. Write each value literally, including inside `When`.
   Use a separate TOML file for shared numbers, shared rules or independent
   review. Keep the numbers in one place.
   See <https://github.com/eddieland/loxodrome-rs/blob/main/docs/plain-checks.md>.
   Put the question first in the docstring. Return the `check` even
   when it passes. Never test a limit with `if`. For rounding, bands, counts,
   links, geometry or multiple answers see [choices](references/choices.md).
   For a search radius in settings, a tie and missing heights, copy
   [the nearest boardwalk](references/nearest.md).
   Even with `required = false`, pass the thing to `near` and `nearest_gap`.
   A missing or null drawing turns a search pass into a gap. Breaches stand.
   Use `is_drawn(thing)` from `loxodrome.rules` to choose another source.
   Use `near_drawn` only for a rule about the drawn subset. It needs a centre.
   Test an undrawn neighbour and an undrawn centre. A search inside the
   `emit` callback affects only its target. A shared incomplete search
   replaces passing emissions with one gap on the parent. Keep breaches.
5. Run these checks on your rule. Use your map for watch.

   ```sh
   lox try rules/bin_fill.py --map map.json
   lox watch rules/bin_fill.py --map map.json --once --json
   lox fuzz rules/bin_fill.py --seed 17
   lox check .
   ```

   Watch runs neither mypy nor Ruff, so it can show findings of a rule
   that judge sets aside. Run check before you commit.

For [corners](references/choices.md) use `turns(line)` from
`kinds`. Right is positive, left negative. Take `abs(turn)` before
choosing the sharpest bend to either side.

For a join import `line_through` from `loxodrome.rules` and
`place_along` from your kinds. With two places from this call use

    join = line_through([a, b])
    pin = place_along(join, join.length() * 0.5)
    if pin is None:
        return Gap("too_short", walk)
    return check(value <= max_step_mm, at=pin)

Repeat the start to close a ring. Call `own_crossings` on the ring to
include both joins. A collapsed line or a vertex over 20 km from the
start gives a gap. Check each required side separately. A collapsed
side can leave a simple triangle. Never search from this line or its pins.

Fix each `wrong` against the request. A `look` can mean that a different
limit still fits all examples. Remove `--once --json` to watch saves.
A build error or refused map leaves the last comparison in place.
Read fuzz advice and missed branches even on exit 0. An entry under
`branches.missing` is a line and a way through it that no drawn map took.
Several on one line can be checks added by the compiler. Look only for a line
of your own that nothing reached. Keep the seed and
exact failing rows. Verify any suggested expectation by hand. Exit 1 means
a failure, 2 a setup error or incomplete search. Report what remains untested.

For the first by id use `side = in_order(walk.beside)` from `loxodrome.rules`.
Skip an empty list before reading `side[0].pace`. Repeats remain.
For the fastest first use `in_order(side, lambda w: -w.pace)`.
Test tied readings in both input orders and a missing key.

For connected walks, import `reachable` and write
`side = reachable(walk, lambda w: w.beside + w.left.right_of + w.right.left_of)`.
Use `len(side)` for other walks. Add one for the start. Test a cycle, a shared
destination and a missing list. A third argument limits steps and gives
a gap if another thing is reachable. Pieces still need the whole component.
