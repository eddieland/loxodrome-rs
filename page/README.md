# loxodrome

Judge a map with compiled rules in Node or a browser. This prerelease is a local tarball.
Install it with `npm install ./loxodrome-0.1.0.tgz`. It contains the engine, ES modules and TypeScript declarations.
No install scripts or runtime dependencies are needed.

Use the matching Python package to run `lox compile rules/tree_load.py`. It writes the layout and rule below.
The map is the JSON you gave to `lox judge . --json`. For a survey window give a `covers` header of type `Covers` with a shell of longitude and latitude pairs in integer nanodegrees. A search or incoming link beyond the guaranteed extent gives `outside_coverage`. See [map coverage](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#map-coverage).

```js
import { readFile } from "node:fs/promises";
import { judge } from "loxodrome";

const report = await judge(
  await readFile("target/try/schema.json", "utf8"),
  await readFile("data/rows.json", "utf8"),
  [await readFile("target/try/tree_load.wasm")]
);
console.log(report.findings, report.gaps, report.tried, report.stopped, report.builds);
```

Look up the version and digest of each loaded module by rule id in `report.builds`.
Both findings and gaps give a `rule`, a `key` and ordered `subjects`. The first two ids identify a link.
An emitted neighbour's id follows `@` in the key. A rule can report several crossings with that neighbour.
Split off an optional `#vertex` or `#segment:longitude:latitude` first, then split at `@` and `/` and apply
`decodeURIComponent` to each id. Keep repeated occurrences. A finding with `bound: "lower"` means at least
`measured`. With `bound: "upper"` it means at most that much. A partner's gap can accompany another partner's finding. Read `limit.certain` and `limit.alternatives` for possible breaches. An `arithmetic` or `cannot_measure`
gap means the rule could give no verdict. Check the same fields under `tried` for trial rules.

For a page, serve the package directory at `/loxodrome/`, including `engine.wasm`. In a module script use

```js
import { judge } from "/loxodrome/index.mjs";

const layout = await (await fetch("/schema.json")).text();
const map = await (await fetch("/rows.json")).text();
const rule = await (await fetch("/tree_load.wasm")).arrayBuffer();
const report = await judge(layout, map, [rule]);
```

Pass more rule and measurement modules in the same list. The fourth argument accepts `profile` (TOML text),
`engine` (bytes, if your bundler relocates the engine) and `recordPasses` (off by default).
With `recordPasses: true`, read `report.passed` and `report.tried.passed` for the sorted keys of passing
comparisons. Each link occurrence and emitted target has its own key. A stopped rule contributes none.
Use trusted modules only. The browser and Node
have no native fuel limit. Each call creates a fresh instance, checks the examples and judges the whole map.
Check `stopped` for refused rules, including incompatible engine words or formats, `problems` for unreadable
rows and `tried` for rules on trial. A refused map resolves to a report.

A rejected row has a schema finding with a one-based source `row`. Follow a gap's `cause` to the finding's `key`.
Use `rule` for scripts and `detail` for the reader. The first usable place is in `at`, or null if the drawing cannot be trusted.

A refused map has one problem with `fatal: true`. It keeps the code and key, with nulls for unavailable fields. All verdict lists are empty.
