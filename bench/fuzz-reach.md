# One slip in a rewrite

Each pair compares a Python park rule returning `Measured` with a plain check that changes one comparison.
Seeds 1–5, up to 64 maps each. Cells show seeds with a disagreement and the first map in parentheses.
The first seven pairs also run as a [Rust test](../host/src/fuzz/tests.rs).

| Comparison and change | Main (5c4a1286) | With targets |
| --- | ---: | ---: |
| Chute length in mm / 10, < 80 → < 81 | 0 | 5 (13) |
| Twice the slide length in mm, < 900 → < 901 | 0 | 5 (13) |
| Walk steps per hour, > 5400 → ≥ 5400 | 0 | 5 (12) |
| Pit area in m², < 30 → < 31 | 0 | 5 (5) |
| Chute start height in cm, < 165 → ≤ 165 | 0 | 5 (8) |
| Chute length in cm, lower bound 75, > 235 → > 234 | 0 | 5 (12) |
| Walk steps per hour, lower bound 3600, > 7200 → ≥ 7200 | 0 | 5 (20) |
| Slide length in mm, < 950 → < 951 | 5 (5) | 5 (5) |
| Chute length rounded to mm, < → ≤ at the 900 mm setting | 5 (9) | 5 (9) |
| Walk steps per minute, > → ≥ at the setting of 120 | 5 (9) | 5 (9) |
| **Disagreements in 50 runs** | **15** | **50** |
| Maps tried, including misses | 2355 | 530 |

On seed 1 all ten faithful rewrites agreed for 64 maps on both builds.
