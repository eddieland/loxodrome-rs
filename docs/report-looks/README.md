# One park, three reports

Open [the index](index.html) locally or browse the [screenshots](screens/). Each report works offline on its own. Finding numbers stay the same across views and sorts.

**[Table](table.html)** · [Light](screens/table-light.webp) · [Dark](screens/table-dark.webp) · [Phone](screens/table-mobile-light.webp) · [Phone dark](screens/table-mobile-dark.webp)

Sort by difference within a rule and use ↑ and ↓ to compare each fault with [its plan](screens/table-inspect.webp). The list fits 22 full findings at 1440 × 900, but it hides clusters that cross rule boundaries.

**[Map](map.html)** · [Light](screens/map-light.webp) · [Dark](screens/map-dark.webp) · [Phone](screens/map-mobile-light.webp) · [Phone dark](screens/map-mobile-dark.webp)

Pick a cluster to list nearby faults, then pick a row to see the [measured span](screens/map-measure.webp). Comparing a whole rule takes longer here, and a rejected row without a usable position can only appear in the list.

**[Sheet](sheet.html)** · [Desktop](screens/sheet.webp) · [Phone](screens/sheet-mobile.webp)

The black-and-white sheet identifies the run and leaves room to check off faults and sign the survey. Its fixed order makes finding one ID slower, and each drawing has its own scale.

## Recommendation

Start daily reviews in Table. Give `page/show.html` its grouped list and a Map switch that keeps the current filters and selection when moving between views. Give `lox explain` the measurement, limit, difference and marked endpoints above its existing trace, with exact millimetres on demand. Use Sheet for handover on A4 or Letter at 100% with browser headers and footers off.

## Rebuild

From the repository root, `node docs/report-looks/build.mjs` reads the [invented survey and run time](survey.json) and [unmodified judgement](run.json). Add `--judge` with the [checkout tools](../../CONTRIBUTING.md) to rebuild the selected `tests/park` rules, record passes and replace the snapshot. The `post.stops` example deliberately stops the run. Trial results stay separate.
