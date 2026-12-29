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
