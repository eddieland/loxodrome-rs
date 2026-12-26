# A park report you can take away

**Design study.** Save [Willow Park](report/park.html) and open the file on its own. One reader needs the nearest point on a net. Another needs to know whether any row was lost. Both should get the same answer a month later, offline, with no installation.

## Start with the question

| Reader and question | First screen | One click from there | Never needed for this job |
| --- | --- | --- | --- |
| Map editor · What do I mend first? | Worst actionable finding, ids, measured value beside its limit and a labelled plan | Exact position, linked and nearby things, other faults there, source row and next check | Module, stack trace or every passing row |
| Reviewer · Can I accept this run? | Map revision, profile, decision and policy, counts by severity, missing verdicts, broken rows, stopped rules, any sampling | Reasons, scope, trial counts, exemptions and who justified changes | Coordinates of every vertex or implementation of a rule |
| Rule author · Did I measure the right thing? | Rule, version, subjects, direction, units, actual and effective limit | Judged ends versus extra names, selected stretch, inputs and exception trace, or the exact reason judgement failed | Source dump, live debugger or authority to change the result |
| Maintainer · What changed since last week? | Both input identities, scope changes, new, persistent, gone and uncertain counts, or “no baseline” | Pair of occurrences, old and new evidence and policy changes | A tile service, pixel comparison or a claim that every disappearance is a fix |
| Script · Which records meet my policy? | First read gives format, run identity, completeness, exact totals and gate result | One keyed lookup gives typed records and references, including repetitions | DOM, translated prose, CSS order or SVG coordinates |

**Start with a frozen run.** Capture evidence while the map and settings are open. Test a JSON reader first, then a text summary, then an offline view with named geometry. The reader never runs a rule or evaluates map text.

## What survives today

On `main` at `5e103c5`, follow [the judgement](../engine/src/judge.rs) through [host assembly](../host/src/lib.rs) to [the public types](../page/index.d.mts) and [report contract](../contract.md#reports).

| Kept on main | What is still missing in a detached file |
| --- | --- |
| Each finding has `key`, `rule`, `version`, ordered `subjects`, `severity`, rounded `measured`, `unit`, `limit.{name,value,where}`, `at` and `shown`. | The explicit min/max sense, meaning of a whole count, rule text, shapes and relationships. A pin can be the first drawn position by default. A name need not be what was measured against. |
| [Settings](../engine/src/settings.rs) know the general reason, exceptions and overrides. `where` describes the reported limit. `notes` carry profile warnings. | Which end supplied which decision, general versus effective value, reason, author and source for each change, including off. Severity can come from a different possible limit. Nobody can infer the author from the selector. |
| Gaps have rule, key, subjects, transitional `subject`, `reason` and `about`. Read both fields. Missing height, unknown selector, arithmetic and a rule declining to measure require different repairs. | The read that failed, responsible row, alternatives, recovery and any known places. Hosts sum `not_in_data` by column, losing per-rule attribution. Keep counts separate from individual gaps. Preserve [piece jobs](../contract.md#checked-pieces) and missing evidence too. |
| `stopped` discards the rule's partial answers. `tried` has its own findings, gaps, counts and stops. `problems` gives id and text. | Complete rule roster, coverage and pass/off counts. [Map import](../engine/src/map.rs) can drop a shape or keep a row with an unknown cell. Text alone cannot reliably tell which. A fatal import can prevent a run altogether. |

[The existing map page](../page/show.mjs) fetches map, layout, settings and modules, judges again and puts a mark on a shared drawing. Its list already pairs values with limits. It needs those inputs even to open. The [native command](../host/src/judging.rs) can exit successfully with errors or gaps. A release decision needs an explicit policy. For Willow Park, hold for any active error, rejected row, incomplete coverage or missing verdict. Warnings require review. Trial results never block. Unknown coverage cannot earn an all-clear.

## Freeze the facts once

Give the archive its own version. Leave [ordinary results](results.md) readable as they are. Here is part of one **proposed** record. It extends the original finding by reference. The two places use the park's local drawing grid in this excerpt.

```json
{
  "key": "post.near/S/P", "occurrence": 0, "subjects": ["S", "P"],
  "rule": "post.near", "version": 3, "severity": "error",
  "measured": 300, "unit": "mm",
  "limit": {"name":"max_gap_mm","value":200,"where":{"age_group":"toddlers"}},
  "decision": {"sense":"at_most","general":500,"end":"P","reason_ref":"toddlers-1"},
  "scene": {"judged":["S","P"],"reference":"S","pin":"post","pin_source":"explicit",
            "points_mm":{"post":[5000,4000],"near":[5180,3760]},
            "segments":[{"from":"post","to":"near","role":"measurement","label":"Gap"}]}
}
```

| Archive member | Required to read it without the producer |
| --- | --- |
| `report_version`, `run` | Stable map id and revision, input digests for rows, schema, modules, settings and profile, engine and host versions, scope, checked pieces or whole, completion, supplied run date if any, presentation version. No local paths. |
| `rules`, `reasons` | Versioned definitions, plain purpose, limit name, direction, unit or count meaning, range, trial, effective settings and inputs. Trace each contributing default, newer file and profile with selector, end, previous value, change in severity or off, reason and attributed author if supplied. Show “unrecorded” otherwise. Attribution is a claim. |
| `results`, `coverage`, `gate` | Original report including trials, notes and stops. Add stable occurrence references, decisions and gap causes, rule freshness, per-rule counts by outcome, counts of jobs versus emitted readings, missing jobs and exclusions. Store named policy, outcome and blocking record references. Never estimate passes by subtraction. |
| `things`, `scenes` | References to engine diagnostics in `results.problems`, source locators, accepted shapes by id, typed selected cells and links, judged and contextual roles, explicit versus fallback pins, named places and drawing instructions. Preserve WGS84 integer latitude then longitude in nanodegrees. Store projected offsets, origin and scale for drawing. Omitted, explicit none and zero remain distinct. |
| `selection`, optional `comparison` | Full and retained totals per group, limits, omitted records, clipped shapes, withheld fields and reasons. Baseline identity, comparability and paired records when supplied. |

### Two branches meet here

**Bad rows.** Adopt [`judge/bad-rows` at `8afcf54`](https://github.com/eddieland/loxodrome-rs/blob/8afcf545b85ec0b87215f8774f42bde8f4a8a432/docs/results.md#schema-problems). Treat schema findings as engine-owned `problems`. Use the existing `schema.<code>` key, kind, nullable id, **one-based** row, property, found, expected, text and first trusted `at` or null. Preserve kind and row in keys for ambiguous identities. A bad cell rejects that row. One problem can affect several subjects, links, reverse counts or spatial searches. Keep `bad_row`, `missing_thing` and other gaps with their own keys and missing ids. Link to causes by reference. Count each problem once. With `fatal: true`, lead with “Map refused” and no verdicts. The branch gives a fatal map exit 3 and findings 4. Problems and gaps alone can still give 0. Preserve legacy problems without parsing their text.

For instance, [chute W](report/park.html#rows) has one height for two positions. Show `schema.height_count/W@heights_mm` once under broken rows. The [gap](report/park.html#gaps) `chute.steep/W` names W and points back to the row. Missing weight on K needs a different repair. The same branch permits several readings. Keep inputs distinct from limits and identify the winning `limit.name`. Never count the other readings as extra findings.

**Geometry.** The remote did not yet expose `design/geometry`. These requirements follow the brief. On [main](tables.md) the table reader accepts single parts and no holes. Keep a geometry tag, ordered parts, exterior and hole rings per area, open or closed convention, and a declared XY or XYZ type with an explicit vertical unit and datum if known. Keep heights aligned through clipping and reversal. Accept old millimetres without assuming that unit for later types. Show missing Z as unknown. A required Z missing at import can be a schema violation. A rule reading unavailable optional height can still give a gap.

**Compare runs before sampling.** Preserve [escaped keys and their multiplicity](results.md). Keep source order among equals. Match by active or trial status, key and stable occurrence id where available. Pair exact matches first and expose ambiguous repeats as a group. Show old and new values, limits, selectors and severities side by side. If P disappears, a rule changes version, coverage slips, a gap opens or a profile turns a check off, say so. Only call it fixed with evidence of a comparable completed pass.

## Draw the evidence

* In [finding 1](report/park.html#f1) the engine judges P, omits its own slide S and pins the nearest point on N. Project about the fault in the engine's [east/north frame](wiki/Exact-positions.md), invert north for SVG and use one metric scale. Fit the evidence with padding, a minimum extent for a single point and a labelled scale bar. Mark local north and any pole convention. Split at wraparound before fitting. Pixel distances never decide a verdict.
* Draw context faintly, distinguish the subject and comparison by symbols and labels, then draw the measured segment and pin last. Close rings with even-odd fill **per part**. Never join disjoint parts. A zero gap needs a shared marker. For absent geometry use a text location. Give each graphic an accessible sentence and exact positions in text.
* P also figures in [finding 2](report/park.html#f2). Group by shared subjects or overlapping marks at the chosen scale. Give the group a count and a link per occurrence. Keep the true pin fixed, move labels with leaders, and show one measurement at a time. Keep magnitudes visible in print.
* At 500 px, **20 cm in 10 km is 0.01 px**. [Finding 7](report/park.html#f7) marks the distance from the start at 6 km on an overview and expands only the offending stretch. Clip before simplifying. Preserve measurement endpoints, corners that define the fault and ring boundaries. Give each view its own scale. In a profile, plot distance along the ground against height in drawing order. Keep vertical segments, break at unknown heights, label any exaggeration. No north arrow on a height axis.

## How much freedom?

The calls below sketch the same proposal in three languages. Only the `show` idiom already works. The last two rows show requests a publisher should refuse in a portable report.

| Level | Python | Rust | TypeScript | Cost and boundary |
| --- | --- | --- | --- | --- |
| Words, notes and columns | `view("Post", note="Check tags", columns=["age_group"])` | `View::new("Post").note("Check tags").columns(&["age_group"])` | `view("Post", {note:"Check tags", columns:["age_group"]})` | Small. One shared descriptor, validation against the schema, translation, disclosure review. |
| Named evidence | `Measured(d).at(p).show(near=q)` | `measured(d).at(p).show("near", q)` | `{value: d, at: p, show: {near: q}}` | Medium for fixed roles over today's points. Larger for arbitrary lines and rings, with new declarations, buffers, limits and tests in all hosts. |
| Own template or style | `publish(run, css=park_css)` | `run.template(park_template)` | `publish(run, {css: parkCSS})` | High. CSS can hide gaps, rearrange print or load a URL. A template needs its own sandbox and accessibility review. Offer reviewed preset names only. |
| Own HTML or script | `html(post.label)` | `Html::raw(post.label())` | `{html: post.label, script: draw}` | Unbounded. Active content can change the verdict a person sees or disclose the survey. Reject even when supplied by the publisher. |

**Stop after named evidence.** Use schema defaults for type labels and columns and a rule file for the explanation and named marks. Rules may select fewer columns than the owner permits. For example, these are proposed TOML fragments in separate files, shared across languages.

```toml
# schema.toml
[report.Post]
label = "Support post"
columns = ["age_group"]

# rules/post_near.toml
[report]
note = "Check the link before moving a post."
segment = { from = "at", to = "near", label = "Support gap" }
```

Declare `shows: ["near"]` in TypeScript or `.shows(&["near"])` in Rust as [today](../AGENTS.md). For named polylines, consider Python `.line("edge", [p, q])`, Rust `.line("edge", &[p, q])` and TypeScript `lines: {edge: [p, q]}`. Require declared names, finite positions and bounded marks, vertices and text. Copy before handles expire. Keep evidence per emission. Discard it with a cancelled call. Show a visible omission for missing optional drawings. A malformed answer follows the engine's stop rules. Presentation never changes what the rule can read or what passes.

### Safety and repeatability

1. Judge untrusted modules in an isolated, resource-limited producer. A page receiving someone else's run takes validated data only. Strip secrets and private columns **before** serialization, including text in hidden data. Never ship rule code, arbitrary markup, fonts, attachments or URLs.
2. Write plain text into escaped text nodes and quoted attributes. Generate ids and same-document links from ordinals. Emit only fixed SVG primitives and checked numbers. Disallow style, event and URL attributes from inputs, foreign content and externally resolved references. An escaped JSON text node in an inert template survives literal closing tags. Default-deny CSP, pin the single stylesheet by hash and disable base and form actions. Require zero resource requests even without CSP.
3. Pin format, renderer, options and locale. Encode UTF-8 with LF, fixed escaping, sorted object keys, stable report order and ties, explicit integer scales and rounding, fixed SVG precision and deterministic label placement. Encode larger-than-safe integers as declared decimal strings. Exclude elapsed times, machine paths, clock reads, randomness and build ids that change between renders. Preserve only supplied provenance. Compare complete bytes across time zones, input field permutations and hosts. Pixels may vary with local fonts.

## How much fits?

The first ten findings take 4,258 bytes as compact fixture JSON. Their ten rendered `<article>` elements take 26,330 bytes in UTF-8. Repeating those cards 10,000 times would cost about **251 MiB** before the index or browser layout. This is an extrapolation. Measure peak memory, open, first focus and print on a phone before fixing these proposed limits.

| Findings | What travels in this one file | What the reader sees |
| --- | --- | --- |
| 10 | All records, reasons, referenced geometry and ten SVGs | “10 of 10 · all drawn”. One index. Print every detail. |
| 1,000 | All records and deduplicated evidence within budget. Draw up to 100 examples. | “1,000 listed · 100 drawn”. Group by severity, rule and place. Give every remaining row its value, limit and location in text. Print grouped rows and selected pictures. |
| 100,000 | Stream the full set into exact group counts. Embed up to 1,000 records and 100 pictures. Keep the full JSON separately at the producer. | “100,000 found · 1,000 included · 99,000 omitted · 100 drawn”. Repeat per group and in print. No link to an unavailable file. Never describe a sample as complete. |

Take one per group in severity, rule and place order, then round-robin by stable key and occurrence. Reserve space for gaps, issues and stops separately. Keep totals and the decision from the entire run, including unsampled groups. Always show the actual retained counts, truncation reason and selection method. On exceeding a proposed 8 MiB HTML or 50,000 drawn-vertex budget, drop drawings first, then detail. If the mandatory summary cannot fit, fail the export explicitly. A script requiring completeness rejects a sample.

## Where to put it

**Proposed calls.** Capture the run in the host before closing its map. Put a pure writer beside the host in a separate Rust crate. Expose the same bytes through the command, Python bindings and a WebAssembly build for the producing page. Only the file travels to the reader.

| Caller | Capture | Render later |
| --- | --- | --- |
| Command | `lox judge tests/park --snapshot park.json` | `lox report park.json -o park.html` |
| Python | `snapshot = capture(report, on, settings)` | `Path("park.html").write_bytes(render(snapshot))` |
| Page | `const snapshot = capture(report, map, settings)` | `const file = new Blob([render(snapshot)], {type:"text/html"})` |

Require a complete host report or mark the scope of a single Python [Outcome](../loxodrome/src/loxodrome/rules/run.py). A live page must identify stale or unrun rules. A legacy JSON import can still show its counts, ids and places. Mark unavailable fields as such. Keep export errors separate from the measured outcome.

* **Ship** a short, escaped Markdown summary for a pull request, with the decision, blocker counts and a few keys. Strip raw HTML, links and mentions from untrusted text. Reuse [Arrow](tables.md#arrow-and-map-programs) for complete tables with one row per occurrence and separate issues and coverage. Avoid CSV formula execution and nested-field loss.
* **Offer SVG** once the plan writer works. Include the finding title, key, value, limit, legend and description in the exported image.
* **Defer SARIF** until a stable source artifact and region exist. A park coordinate is a poor code location. Then use rule ids, fingerprints and related locations. **Skip JUnit** by default. Empty results cannot distinguish a pass from an unrun test. With a real roster, one test per active rule could map findings to failures, stops to errors and gaps to explicit incomplete results.

## Try the page

Run `node docs/report/park.mjs` from the repository. Open [park.html](report/park.html) alone. [The fixture](report/park.json) is hand-worked from the [park schema](../tests/park/schema.toml) and six park rules. The release policy, attributed reason and local coordinates are invented. The [small script](report/park.mjs) embeds these data in `template#park-data`, draws the fixed park layouts and includes its CSS and illustration. It runs independently of the engine. The fixture illustrates the design and is smaller than the proposed archive.

Three independent agents received only the file and one task each. The same readers repeated the tasks after changes. These were simulated walkthroughs. The author used keyboard and browser accessibility output, without a spoken screen reader.

| Task | First attempt | Change and repeat |
| --- | --- | --- |
| Editor, 390 × 844 · Send a surveyor to P | Followed Nearby findings but took the nearest point on S for its end. | Name every position from the west gate. The editor identified P, both nearest points and the distinct ends and explained why S is excluded from the clearance check. |
| Reviewer, 1440 × 900 · Decide what still blocks release after the errors are fixed | Opened Gaps, Broken row and Run details to establish the hold. | Put all blockers in the header. The reviewer saw all blockers immediately. After aligning with the bad-row branch we replaced a separate broken pit with the rejected W row. A third check confirmed two repairs, K and W. The reader followed both cross-links without double counting W. |
| Author, keyboard · Verify the S/P result | Six Tabs and Enter reached the record. Verified the 300 mm distance but lacked the ends to check the projection. | Include the slide vertices. The author projected P to 80% along S and confirmed 300 mm against the toddler maximum of 200 mm despite the general 500 mm limit. |

To reproduce, regenerate with Node 22 or later and check `git diff --exit-code -- docs/report/park.html`. Copy only the HTML into an empty directory. With networking and scripting off, follow every link, use Tab and Enter, switch the system theme and print from a secondary finding. Confirm all 12 keys, both gaps and the row are present. A modern browser uses fragment links and CSS `:has()`. Without that selector the records stay in document order.

The first test loaded the HTML bytes into an offline browser. Subsequent checks used a direct `file:` URL in headless Chromium 158. Both target sizes and themes passed the navigation and horizontal overflow checks. Axe reported no violations on the sampled screens. A4 and Letter included every record. Reordered object keys, CRLF, locale and time zone changes produced identical bytes. Closing tags and markup in park names, labels, reasons and row text stayed inert. Only the file itself was requested.

## Before publishing

Freeze the report version, unknown-field policy, key escaping and repeated occurrence order, distinction between engine problems and rule results, fatal and trial semantics, coordinate order, ring closure, parts, height units and missing states, provenance, public fields, sampling disclosure and canonical encoding. Reject unsupported major versions and required features. Preserve optional additions. Keep the old reader as a fixture. A private prototype can change all of this cheaply.

Keep presentation metadata separate from the [module contract](../contract.md#package-and-engine-versions) until the schema and settings readers agree. They refuse unknown names. Changing existing data meanings needs a new `format`. Changing or removing a core word needs new `words_of_core`. An additional import needs host support. Decide declaration and payload bounds before publishing any rule-facing drawing API. Leave out a live editor, rule execution, map tiles, arbitrary themes, templates and scripts, and any promise of recovering evidence that was never saved.

## Roadmap in ten steps

Estimates are engineering days for one contributor, including tests. Each row produces something usable.

| Step and result | Needs first | Days | Done when |
| --- | --- | ---: | --- |
| 1. Versioned JSON reader | Current park fixtures | 2–3 | Old gaps, duplicate links and emitted targets round-trip with their identities. |
| 2. Row diagnostics | 1 and agreed problem fields | 2–4 | One broken row links to all affected gaps and a refused map cannot look clean. |
| 3. Decision and reasons | 1–2 and rule roster | 3–5 | A reviewer traces both ends, settings, trials, stops and missing evidence. |
| 4. Markdown and table | 3 | 2–3 | Escaped summary and complete rows reconcile with the original totals. |
| 5. Portable HTML command | 3 and canonical encoding | 3–5 | The same snapshot gives identical bytes, readable offline by keyboard and in print. |
| 6. Python and page calls | 5 | 2–4 | All three entry points render the same golden file. |
| 7. Plans, profiles and standalone SVG | 5 and typed geometry | 5–8 | Holes, separate parts, coincident pins, the 20 cm detail and heights survive export. |
| 8. Author annotations | 7 and reviewed declarations | 4–8 | All three languages describe the same marks. Malicious labels remain plain text. |
| 9. Bounded exports | 5, 7 and full totals | 3–5 | 10, 1,000 and 100,000 cases meet measured budgets and state every omission. |
| 10. Two-run comparison | 1–3 and complete baselines | 3–5 | A lost row, changed limit or missing job cannot masquerade as a repair. |
