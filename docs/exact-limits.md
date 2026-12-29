# Which side of 1500 mm?

**Which reading does the requirement use?** At a maximum of 1500 mm,
1500.3 mm rounds to 1500 and passes by default. If the requirement
compares the full reading, use `AtMost("max_gap_mm", Length, exact=True)`
to catch it. This option is experimental.

When porting, check fractional readings on either side of the limit.
A strict inequality and rounding are separate decisions. With
`Above("min_gap_mm", Length)`, 1500.3 mm rounds to 1500 and fails
a minimum of strictly more than 1500 mm. Keep the agreed comparison
when [inspecting a pass](results.md#when-a-finding-disappears).

These are **measurements** in mm. P passes and F fails. Each band
fails only inside it. For the lower edge use 1500 to 2000. For the
upper edge use 1000 to 1500.

| Comparison | Pass condition | 1499.6 | 1499.97 | 1500 | 1500.03 | 1500.3 | 1500.5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full | At most / lower edge | P | P | P | F | F | F |
| Full | At least / upper edge | F | F | P | P | P | P |
| Full | Below | P | P | F | F | F | F |
| Full | Above | F | F | F | P | P | P |
| Grid | At most / lower edge | P | P | P | P | F | F |
| Grid | At least / upper edge | F | P | P | P | P | P |
| Grid | Below | P | F | F | F | F | F |
| Grid | Above | F | F | F | F | P | P |
| Rounded | At most / lower edge | P | P | P | P | P | F |
| Rounded | At least / upper edge | P | P | P | P | P | P |
| Rounded | Below | F | F | F | F | F | F |
| Rounded | Above | F | F | F | F | F | P |

* **A. Opt in.** `AtMost("max_gap_mm", Length, exact=True)` or the
  same choice in the rule's settings uses Full. Otherwise use Rounded,
  nearest mm with ties away from zero. Nothing needs migration. Forget
  one option and even a known 1500.4 passes a maximum of 1500.
* **B. Full with a visible allowance.** For a short drawn gap, treat
  readings within 0.2 mm of an edge as equal. Print that allowance
  beside the limit. Use Grid there and Full with zero allowance
  elsewhere. Review existing edges and examples. An author can give
  away real clearance or apply a two-point allowance to a long walk.
* **C. Warn in `lox check` or `lox try`.** Use Rounded throughout.
  No rule has to change. A warning about coarse units is easy to miss.
  It cannot tell a deliberate nearest mm from a strict maximum.

Moving or turning a line changes where its ends land on the roughly
0.1 mm map grid. Each end can move about 0.08 mm. A short straight
1500 mm gap then counts as equal under Grid or Rounded in mm. Full
uses the number the rule actually returns, including fractions of a
micrometre. It can land on either side. Only measured equality always
passes both inclusive tests and both band edges. There is no guarantee
for every drawing, place and angle. Projection and many segments can
add error. A height supplied in whole micrometres need not move at all.

**Before changing the default**, distinguish a new rule from a rebuild.
Keep the comparison for every old limit. Preview every verdict that
would change, including bands, additional limits, exceptions and
profiles. Test saved runs with and without adjacent settings.
The warnings and short list of near passes in `lox try` cannot do
this. Until then an unmarked limit rounds. Counts stay whole.

## Preview a map

Run this in a trusted rule folder. Use the same `--profile FILE` as
usual. With or without preview, `judge` loads Python rules and examples
at their usual paths. Both runs generate `schema.json` before importing
the rules. Ruff's fixes stay in memory. An example that reads its own
file sees the bytes you saved. If you save during validation, `judge`
retries once. A further change or a save during import stops the build.

Preview can reuse a verified module from the ordinary cache. It keeps
new Python modules in memory and writes Rust and TypeScript modules and
custom measurements to a separate directory.

```sh
lox judge . --map map.json --preview-exact
lox judge . --map map.json --preview-exact --json
```

For Rust and TypeScript sources in a checkout, use
`make judge use=FOLDER map=FILE preview_exact=1`. Add `json=1` for JSON.
Make takes one source per stem in Python, Rust, TypeScript order.
Folder judgements ignore compiled rules in `rules/`. To check compiled
modules directly, use `lox-judge --preview-exact SCHEMA.json MAP.json RULE.wasm`.
With a module alone you may not know whether rounding was deliberate.

A gate 1234.2 mm wide passes a maximum of 1234 mm today. The preview
shows the key, both widths, the maximum and the change from pass to
finding. It switches **all rounded quantity limits together**, including
explicit rounding. Counts and exact limits stay as they are. It uses the
reading the rule returned, with the same exceptions and bounds. It cannot
undo rounding inside the rule or check how revised examples would run.

Read `exact_preview.unavailable` first. Stopped rules and modules missing
a readable rule section have no comparison. Look for the file name if
there is no rule id. In `exact_preview.rules` check trial status, passes,
gaps and missing columns. On a rounded limit, `changed: null`
means no readings. Zero means no changes **on this map only**.
Test other maps and both sides of each edge before you
[choose exact](numbers.md#full-readings).

Each entry in `changes` pairs one key and reading number with the
`before` and `exact` verdicts. Keep repeats. A finding can move to
another limit. A change of display precision alone does not count.
The nested `limits` show which comparisons changed, including each
effective value at either end of a link. Each limit counts that reading once.

The ordinary verdicts and exit code still apply. Preview a fresh run in
memory, without `--keep` or `--spill`.
