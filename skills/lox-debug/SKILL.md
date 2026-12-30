---
name: lox-debug
description: Diagnose and fix a loxodrome rule that will not build, stops, misses a row, gives a surprising verdict or fails an example or fuzz check.
---

# Trace one key

Keep the input. Predict the answer by hand. In a trusted schema
folder substitute the full key and map. Include the original
`--profile` on explain. Source builds import code and can edit it.

```sh
lox explain 'bin.fill/B' . --map map.json --text
```

Start with the short trace. Follow the first difference.

- No answer? Check rejected rows, missing tables, trials and off switches.
  A stop cancels earlier answers. Follow the failing row and stack.
- Search gap? Check where the search ran. Inside an `emit` callback it
  affects only that target, even if the rule got the place earlier.
  For a shared incomplete search, explain a passing target to see the
  single gap on its parent. Breaches on other targets stand.
- Wrong reading? Check selected row, units, rounding and pin. Read
  unknown fields directly. A zero fallback can turn a gap into a pass.
- Right reading? Check the winning limit's file and line. A profile
  overrides map settings. Examples keep the defaults.

Reproduce before editing. In Python expect `no_verdict("B", "missing_value")`
for an omitted scalar, `missing_link` for an omitted link. Use the reason,
never the field name. Test empty lists separately. Fix the cause,
then repeat the trace and examples. Report both answers.

```sh
lox check . bin.fill
lox try rules/bin_fill.py --map map.json
```

Check runs each Python rule’s examples in Python and WebAssembly. Try adds probes and the map.
The wheel builds Python only. For mixed folders and duplicate ids across
languages, use `make judge use=FOLDER map=FILE` in a checkout.
Only for unresolved symptoms, build drift or fuzz failures, see
[more checks](references/symptoms.md).
