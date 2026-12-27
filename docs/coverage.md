# How far does the map go?

P stands about 11 cm inside the east edge of a survey. A second post Q stands 1 m east of P. The full survey breaks a two-meter separation rule. A cut that drops Q and says nothing about its extent appears to pass. Here is the cut with its extent recorded.

```json
{
  "crs": "OGC:CRS84",
  "covers": {
    "shell": [[-200000,-200000],[100000,-200000],[100000,200000],[-200000,200000]],
    "incoming_m": {"frame.posts": 3}
  },
  "post": [
    {"id":"P","geometry":[99000,0]},
    {"id":"I","geometry":[0,0]}
  ],
  "net": [],
  "slide": []
}
```

The two-meter search from P now gives a gap about `post` with reason `outside_coverage`. At I the search fits and the answer is known. For a gate with no drawing that links to P, the search from P has the same gap whichever worker owns the gate. For a path, include every segment in the survey, even where the boundary bends inward between two surveyed vertices.

## Can anything outside link in?

A long slide can reach an interior post. The rule that counts frames needs no spatial search, so its declared search distance cannot answer this question. If the host can guarantee that every frame comes within 3 m of every post it names, `incoming_m` above suffices to count frames at I. P still needs more survey. The key names the forward property where it was declared, including any kinds that inherit it. Never estimate this bound from the rows that happened to arrive.

If no bound is known, leave it out. Every reverse read with a windowed source then gets a gap, including at I. Alternatively, supply the entire source tables and declare `"kinds":{"net":"world","slide":"world"}` inside `covers`. Each table can also give its own shell. Omit the table itself and it is still unknown. Supply every unlocated source, every shape touching the promised region and any rows needed by links. The host bears responsibility for the claim. [Full header and edit semantics](../contract.md#map-coverage).

If S1 names P and S2 omits `posts`, neither a window nor a bound can fill in the blank. `post.load` gets `unknown_incoming` about S2. An explicit `"posts":[]` settles it. Similarly, an inspection with a missing link could be the very record a rule requires.

## Paired parks

[The test](../tests/windows.mjs) uses seed `0x5eed` to draw complete parks and compare them with cuts from the same parks. Every cut drops edge rows. Some cuts also omit a list, omit a whole table, or narrow the post window and remove an interior row. Jobs are keyed by rule and surviving first id. A false pass means the cut passed a job for which the complete park gave a different status. A missing first row contributes no job. Each run checks ordinary report bytes against a join in reverse delivery order.

| 1,000 pairs, 15,888 surviving jobs | 129ed49 without a window header | With the header |
| --- | ---: | ---: |
| False passes on `post.load` | 311 | 0 |
| False passes on `post.clear` | 668 | 0 |
| False passes on `post.room` | 668 | 0 |
| Total false passes | 1,647 | 0 |
| Jobs with no verdict | 7,035 | 9,096 |

The additional 2,061 gaps are the price of requiring sufficient evidence on these maps. All 6,792 remaining verdicts matched the complete job, including its findings. The complete reports in both builds had the same SHA-256 digest, `84b9336a9b4c5a41347225ef3aa3f130bbaed3ee9a0fdd9d7525cf6c9d9c3871`. These counts describe this sample, whose edge cases were chosen deliberately. Omitting the header on the new build reproduced all the base counts.

Run `make whole` to build all the park modules, then run the following in the checkout. For the original engine, build `129ed49` separately, copy only `tests/windows.mjs` to that checkout and run the first command there. The base already returned the right gaps for omitted forward lists in both modes. Its direct Rust map reader could still expose a partial list.

```sh
PARK_CASES=1000 node tests/windows.mjs --blind
PARK_CASES=1000 node tests/windows.mjs
```

A separate check, `PARK_CASES=256 node tests/coverage-pairs.mjs`, exercises the existing missing-row, list and table cases without survey windows. Across 11,644 surviving jobs it found zero false passes. The two samples have different rules and damage patterns.
