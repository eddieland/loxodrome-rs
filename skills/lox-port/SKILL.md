---
name: lox-port
description: Move an existing check from another system to loxodrome. Match its verdicts, compare against the old checker and collect differences for human review.
---

# Port one check

1. Read the old check, its settings and the written requirement. Run only
   trusted code. Before writing code, put the promise in one sentence.
   Get a named role to agree. Record their answer. Ask what to do where
   the old code and the promise differ. Keep unanswered questions open.
2. Freeze the old checker and a representative map. Record what it did
   for **each occurrence**, including passes. Give the new rule a permanent
   id. Search before adding it. Use the project's schema and Python rules
   as patterns. For a new project, see [preparing the map](references/compare.md).
   Source builds can reformat rules.
3. Work out edge examples before coding. Return the reading. Put policy in
   TOML. Match the old answers first where possible. Keep a failing case
   for each conflict. Follow [the comparison procedure](references/compare.md)
   for the whole map, generated cases and later engine changes.
4. Show a person every difference. Record their decision and reason beside
   each key. Fix the rule, input or expectation they identified. Repeat the
   comparison. Never approve a difference yourself.

For text, port `part in text`, `text.startswith(part)` and `text.endswith(part)`
to `includes`, `startsWith` and `endsWith` in TypeScript or `contains`,
`starts_with` and `ends_with` in Rust. Compare exact UTF-8. Check case,
composed and decomposed accents, empty patterns, missing text and the
4096-byte limit on each operand. Prepare any folding in the data.

## Ready to keep?

Give the reviewer one short sheet. Fill in each line with evidence or
**open**. A blank, open question or unexplained difference blocks sign-off.

- [ ] Stable rule id, owner, promise in one sentence, approving role and record of agreement **before code**.
- [ ] Questions and answers for missing values, rounding, equality, exclusions and every other ambiguity.
- [ ] Hand examples just inside and outside every limit, including equality, each exception and each missing input.
- [ ] All limits and reasons in settings. No policy thresholds in code.
- [ ] Same map and settings, both reports with passes, difference list with reasons and human decisions. Zero unresolved.
- [ ] Search terms and hits, example results, fuzz seed, completed cases and any advice.
- [ ] Words checked against the project's stability policy (`docs/rule-stability.md` in the archive). Name each experimental word and its approval or remove it.
- [ ] Build's engine version, rule revision and location of source, settings, examples and comparison evidence.
