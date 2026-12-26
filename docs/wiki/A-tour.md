# A tour

**Why is the mark on the net when the rule checks the post?** Follow one finding from a five-row map. You can read this page in one sitting. To run it, choose one language and use a shell at the repository root. The first build takes longer than the walk through the code.

## 1 · Put five things on the map

There are two posts (P and Q), two slides (S and T) and a net (N). A post needs 1.5 m of room from frames it does **not** carry. From P, which line would you measure to?

![Scale drawing of the first post.clear example. S starts at P. N is 1 m north and T is 1.4 m south. Q is 9 m west.](https://raw.githubusercontent.com/eddieland/loxodrome-rs/main/docs/wiki/images/near.svg)

This is “The nearest one of any kind that it does not carry”, the first example in each file below. The drawing uses metres east and north. A map file uses **latitude then longitude** in billionths of a degree. These rows are the example drawn at the equator, with no turn, using [the engine's conversion](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/measure.rs). Save a scratch copy.

```bash
mkdir -p target
cat > target/five.json <<'MAP'
{
  "units": {},
  "post": [
    {"id":"P", "at":[[0,0]]},
    {"id":"Q", "at":[[0,-80848]]}
  ],
  "slide": [
    {"id":"S", "at":[[0,0],[0,35933]], "posts":["P"]},
    {"id":"T", "at":[[-12661,-8983],[-12661,8983]], "posts":["Q"]}
  ],
  "net": [
    {"id":"N", "at":[[9044,-8983],[9044,8983]], "posts":["Q"]}
  ]
}
MAP
```

## 2 · Read the schema

In [tests/park/schema.toml](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/schema.toml), `Slide` and `Net` are both kinds of `Frame`. They inherit `posts`. The link is written on the frame. Its reverse, `Post.carries`, is computed. Trace the arrows backwards to see what hangs from P.

```mermaid
flowchart LR
  S[Slide S] -->|posts| P[Post P]
  N[Net N] -->|posts| Q[Post Q]
  T[Slide T] -->|posts| Q
```

The [[schema|Schema]] produces a **layout**, the numbered tables the engine reads, and types for your language. That is why the rule can ask for frames without naming every kind of frame.

## 3 · Read one rule

Pick [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.rs), [Python](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.py) or [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.ts). Look for `judge` or `post_clear`. The same [post_clear.toml](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_clear.toml) sets `min_room_mm = 1500` and severity `error`.

```mermaid
flowchart LR
  P[Post P] --> A["Another post within 300 mm?"]
  A -->|Yes| Z[Return zero]
  A -->|No| F[Look for frames within 2 m]
```

The small search starts at a **place**. It includes P itself, so the code asks whether the count exceeds one. Q is too far away. The second search uses the full **reach** of 2 m. That is how far to look. The minimum room is a separate number.

## 4 · Build a module

You need Make and rustup for the engine and park measurements. [rust-toolchain.toml](https://github.com/eddieland/loxodrome-rs/blob/main/rust-toolchain.toml) selects Rust and the Wasm target. For the Python route add uv. For TypeScript add Node (22.15 or later) and npm. The Python route can format and fix lint in the rule file.

Run **one** line. Each builds the same named output, checks the examples and runs the map.

```bash
make try rule=tests/park/rules/post_clear.rs map=target/five.json
make try rule=tests/park/rules/post_clear.py map=target/five.json
make try rule=tests/park/rules/post_clear.ts map=target/five.json
```

```mermaid
flowchart LR
  R[One rule file] --> W[post_clear.wasm]
  T[Settings and examples] --> W
  S[schema.toml] --> L[schema.json]
```

Look in `target/try/tests/park/`. The `.wasm` file contains code and a `rule` section with the description, settings and examples. `schema.json` is the layout. The [Makefile](https://github.com/eddieland/loxodrome-rs/blob/main/Makefile) builds the park's shared measurements too. This particular rule calls only engine words.

## 5 · Watch the host

A **host** opens the map, starts the module and asks about each post. Here the native host runs even if your file was TypeScript. The first four lines of output are the same on all three routes.

```text
post.clear 1: 3 examples
map: 2 judged, 1 findings, 0 no verdict, 1 with nothing to measure
  measured 1000 mm to 1000 mm
  fails: P with 1000 mm, the limit is 1500 mm. It also names N
```

```mermaid
flowchart LR
  H[Native host] --> P[Judge P]
  H --> Q[Judge Q]
  P --> V[Measurement]
  Q --> X[Nothing to measure]
```

Five rows, two judgements. Q is a long way from every frame. There is nothing to measure there. The search completed and found no eligible frame. A gap would mean there was too little evidence to decide. A stopped rule would lose its partial report. The `look` line later in the output asks whether the examples would notice a different limit. Keep it for [[Debug a rule]].

## 6 · Follow the engine calls

[The engine](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session/geometry.rs) returns nearby frames in distance order, then by id for ties. The rule walks the list. S touches P, but P carries it. N is next. The rule stops looking as soon as it finds a frame P does not carry.

```mermaid
flowchart LR
  S["S · 0 m"] -->|Skip own slide| N["N · 1 m"]
  N -->|Return| V[1000 mm at N]
  N -.->|Never needed| T["T · 1.4 m"]
```

The rule names N and gives the nearest place on N. It leaves the comparison to [judge.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs). In the unit of the limit, **1000 is below 1500**. That makes one finding, even though T is also too close.

## 7 · Read the finding

Ask the native command for the full report using the files just built.

```bash
cargo run -q --locked -p loxodrome-host --bin lox-judge -- \
  target/try/tests/park/schema.json target/five.json target/try/tests/park/post_clear.wasm
```

Here is the start of the only entry in `findings`.

```text
      "key": "post.clear/P",
      "rule": "post.clear",
      "version": 1,
      "subjects": [
        "P",
        "N"
      ],
      "at": {
        "lat_ndeg": 9044,
        "lon_ndeg": 0
      },
      "measured": 1000,
      "unit": "mm",
      "severity": "error",
```

```mermaid
flowchart LR
  K["Key · post.clear/P"] --> S["Subjects · P and N"]
  S --> A["Pin · middle of N"]
```

P owns the judgement. N helps explain it. The pin is halfway between N's two longitudes because that is the nearest point to P. Without an explicit place, the default would be P's first position. [[Rules]] explains the difference between this pin and extra places a rule can show.

**Try one change.** Let P carry N. Guess which of the three fields in the drawing will stay the same. [[Debug a rule]] runs that experiment without editing the source.

The checks behind the tour are `test_every_rule_says_what_its_examples_expect` in [test_example.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py) and the `post_clear` comparison in [wasm.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/wasm.mjs).
