# @eddieland/loxodrome

Loxodrome checks map data against rules you write in Python, TypeScript or Rust.

This package runs trusted WebAssembly rules in Node or a browser. To write rules in TypeScript or Rust, use the [checkout](https://github.com/eddieland/loxodrome-rs/blob/main/RULES.md). Install from npm with
`npm install --save-exact @eddieland/loxodrome@0.1.1`. The package includes the WebAssembly engine,
ES modules and TypeScript declarations. It has no install scripts or runtime dependencies.

If you already have a layout, compiled rule and JSON map, you can run them without Python.
For the park example, start in an empty folder with the npm install above. In that folder run `uv init --bare --name park --python 3.12`,
`uv add loxodrome==0.1.1` and `mkdir rules data`. Copy the four files in
[Rules on a map of your own](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/README.md#rules-on-a-map-of-your-own).
Run `uv run lox compile rules/tree_load.py` beside `schema.toml`. It writes the two files under
`target/try/`. Save this example as `judge.mjs` in the same project and run `node judge.mjs`.

```js
import { readFile } from "node:fs/promises";
import { judge } from "@eddieland/loxodrome";

const report = await judge(
  await readFile("target/try/schema.json", "utf8"),
  await readFile("data/rows.json", "utf8"),
  [await readFile("target/try/tree_load.wasm")]
);
console.log(JSON.stringify(report, null, 2));
```

The rule is on trial. Tree B has four apples in `tried.findings` and C has a missing count in
`tried.gaps`. Look up the version and digest of each loaded module by rule id in `report.builds`.
Both findings and gaps give a `rule`, a `key` and ordered `subjects`. The first two ids identify a link.
An emitted neighbour's id follows `@` in the key. A rule can report several crossings with that neighbour.
Split off an optional `#vertex` or `#segment:longitude:latitude` first, then split at `@` and `/` and apply
`decodeURIComponent` to each id. Keep repeated occurrences. A finding with `bound: "lower"` means at least
`measured`. With `bound: "upper"` it means at most that much. A partner's gap can accompany another partner's finding. Read `limit.certain` and `limit.alternatives` for possible breaches. An `arithmetic` or `cannot_measure`
gap means the rule could give no verdict. Check the same fields under `tried` for trial rules.

For a page, serve `node_modules/@eddieland/loxodrome/` at `/loxodrome/`, including `engine.wasm`. Serve the two files from `target/try/` and `data/rows.json` at the site root. In a module script use

```js
import { judge } from "/loxodrome/index.mjs";

const layout = await (await fetch("/schema.json")).text();
const map = await (await fetch("/rows.json")).text();
const rule = await (await fetch("/tree_load.wasm")).arrayBuffer();
const report = await judge(layout, map, [rule]);
console.log(report.tried);
```

For a survey window give a `covers` header of type `Covers` with a shell of longitude and latitude pairs in integer nanodegrees. A search or incoming link beyond the guaranteed extent gives `outside_coverage`. See [map coverage](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#map-coverage).

Pass more rule and measurement modules in the same list. The fourth argument accepts `profile` (TOML text),
`engine` (bytes, if your bundler relocates the engine), `recordPasses` and `recordSkips` (both off by default).
With `recordSkips: true`, read `skipped` in the main and trial results for keys, subjects and reasons.
A format 4 decision finding has a literal `reason`. Show it as written. Only a numeric finding has
`measured`, `unit` and `limit`. In TypeScript, test `finding.limit` before using its fields.
With `recordPasses: true`, read `report.passed` and `report.tried.passed` for the sorted keys of passing
comparisons. Each link occurrence and emitted target has its own key. A stopped rule contributes none.
Use trusted modules only. The browser and Node
have no native fuel limit. Each call creates a fresh instance, checks the examples and judges the whole map.
Check `stopped` for refused rules, including incompatible engine words or formats, `problems` for unreadable
rows and `tried` for rules on trial. A refused map resolves to a report.

A rejected row has a schema finding with a one-based source `row`. Follow a gap's `cause` to the finding's `key`.
Use `rule` for scripts and `detail` for the reader. A schema finding gives the first usable place in `at`.
A null `at` alone means the position is unavailable, for example on an untrusted drawing.

A rule finding with `"at": null, "no_place": true` has no pin because no kind in its key declares geometry.
Keep the finding in the list. Draw each named place in `shown` separately, such as a witness on a linked post.
Never use one of those places as the finding’s pin.

A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty.
