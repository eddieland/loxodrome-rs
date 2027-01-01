# How many maps does `lox fuzz` need?

Each pair of park rules differs by one number. The checks include lengths in
micrometres, areas, successive falls and counts multiplied by lengths.

Copy `bench/fuzz_reach.py` to the older checkout. In each checkout, run
`pnpm install --frozen-lockfile`, `make own-measures use=tests/park` and
`uv run --locked python bench/fuzz_reach.py`.
It prints each wrong number, the maps through the first disagreement and the median time.

| Revision | Found | Maps tried | Median maps to a hit | Wrong rules, s | Correct rule, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main `f2942b9d` | 8/40 | 2,154 | 5 | 30.590 | 995.2 |
| Branch `2e83781` | 40/40 | 202 | 5 | 5.934 | 986.9 |

Both runs used seed 1 and up to 64 maps per pair on the same Linux machine. Only an
`against` difference counted. A miss costs all 64 maps. The time for wrong rules sums medians of
three searches, including reduction and excluding compilation and loading.

The control compares case 7's correct chute check with itself for all 64 maps.
Its median of seven searches changed by -0.8%. Four more runs per revision
with `--control-only`, alternating which ran first, gave medians of 1,027.15 and
981.55 ms (-4.4%).

Only two comparisons use Rust. The Rust reader now visits limits and operands
together and follows each named definition once. This cut `schema/src/source.rs`
from 354 lines to 283, including tests. Fuzz still uses
literal constants as bounds. For calculated file constants it tries the numbers
separately. Neither Rust case needs that extra calculation.

We built the 82 modules independently in both checkouts, trimming paths in Rust
as in the park build. Of those pairs, 16 were identical, 62 differed only in
`lox.literals` and 4 differed only in `lox.targets`. A Rust `chute.probe` built on main without either
section completed 64 maps on the branch with no refusal or failure.
