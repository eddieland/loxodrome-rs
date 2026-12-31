---
name: lox-understand
description: Explain how loxodrome judges maps. Use for concepts and small worked examples of schemas, settings, findings, gaps, skips and passes. For actual runs use lox-run.
---

# What got judged?

A schema names the kinds, fields, units and links on a map. A rule asks
one question about each thing of a kind, each link or each pair of
neighbours. It measures. Settings give limits and exceptions. The engine
compares. In Python that reads `return check(bin.level <= max_level_mm)`.
A question without a number ends in `Pass()` or `Fail("not signed")`.
A rule can also give separate answers for several partners. An older rule
returns `Measured(bin.level)` and names its limit above. It means the same.

Suppose a bin holds at most 800 mm of grain.

| Observation | Answer | Evidence |
| --- | --- | --- |
| 801 mm | Finding. The comparison broke the limit. | A key, reading and limit in `findings` |
| Depth unknown | Gap. It could pass or fail. | A reason in `gaps`, no passing key |
| Bin retired and explicitly excluded | Skip. No comparison was due. | No verdict key. A `Skip` gives its reason in `skipped` if recorded. Else check the scope or off switch. |
| 800 mm | Pass. The comparison ran and met the limit. | Its key in `passed` if recorded |

A gap still needs evidence. Counting it as success could clear an overfull
bin. An empty list of findings proves none of the other three outcomes.
A stopped rule loses its results. A refused map has no verdicts.
A `schema.` finding reports broken input. A dependent gap can name it in
`cause`.

On a required forward link an omitted or empty list rejects the row.
The gap cites `schema.required_link`. Only omission leaves incoming links
unknown. A written id can lead outside a survey and still needs checking.

Look under `tried` separately for trial rules. Their findings and stops
do not affect exit status. For unknown settings, missing rows and
empty tables see [when silence matters](references/unknown.md).
