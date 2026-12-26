# How fine should a height be?

A reader needs to distinguish 12.3456 m from 12.346 m without guessing a scale. A rule already receives a length in micrometers through `place_height`. Everest reaches about 8849 m and the deepest ocean floor about −11000 m.

| Choice | What a reader sees | Space and work on a large map | Range and agreement | Existing data and rules |
| --- | --- | --- | --- | --- |
| Whole micrometers | `"heights_um":[12345600]`. Long numbers, unit beside them. | 8 bytes per vertex. Parse integers and convert once on input. No scale lookup while judging. | Signed 32 bits stop at 2147.483647 m. Signed 64 bits reach about ±9223372036854 m. Keep within the exact integer range of binary64. | Read `heights_mm` too, multiplying by 1000. Same rule interface. |
| A height unit per kind, like a property | `"heights":[12.3456]` with `m` in the schema. A row alone is ambiguous. | Normalizing to whole micrometers still costs 8 bytes plus unit lookup and conversion on opening. Keeping mixed scales moves work into every cross-kind measurement. | Whole 32-bit counts at 0.1 mm reach ±214748 m, but cannot express 1 µm steps. Decimal conversion needs the same exactness check in every reader. | Need a default for old schemas, rules for conflicting declarations, and agreement on schema digests. |
| Binary64 meters | `"heights_m":[12.3456]`. Easy to read. | 8 bytes. Decimal parsing and scaling to rule units, cheap arithmetic. | Finite to about ±1.8 × 10³⁰⁸ m. Spacing near 11000 m is about 0.000000000002 m. Most decimal fractions are inexact. Parsing, subtraction and tie handling must agree. | Keep a separate path for old integers or risk changing equality at a limit. |

**Choose whole micrometers.** Keep the former signed 32-bit millimeter endpoints, −2147483648000 through 2147483647000 µm inclusive. Even a difference between opposite endpoints fits exactly below 2⁵³. For 1,000,000 vertices the open map grows by 4,000,000 bytes, even on rows without heights. A temporary column during opening grows by the same amount. See [opening and judging times](../bench/heights.md).

Accept an input only if it represents a whole micrometer in range. For a binary64 coordinate or length, divide the candidate integer by the unit scale and require the original number back. This admits ordinary decimal inputs such as 1.000001 m even when multiplication is inexact. No tolerance or tie rule. Keep interpolated heights as measured, including fractions. Existing rounding of a rule's answer to the unit of its limit stays separate.

## Are the ground positions fine enough?

A step of 10⁻⁹ degrees on WGS84 is about 111 µm north or east at the equator. Eastward it falls to about 56 µm at 60° latitude. Rounding each endpoint can move their separation by up to about 158 µm near the equator, about 0.16% of 100 mm or 1.6% of 10 mm. The local measuring plane uses 1 µm steps and cannot restore the lost positions. Centimeter surveys have room to spare. For a survey specifying 0.1 mm horizontally the grid is already slightly coarser at the equator, and very short slopes near a limit need an error allowance. Leave the grid unchanged here.
