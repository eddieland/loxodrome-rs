`serde_json`. A gate can have **at most** two steps. `stricter: 1` sets a
maximum and `-1` a minimum. Equality passes unless `break_at` is set.

For a sibling project next to this checkout, put these dependencies
under `[dependencies]` in `Cargo.toml`.

```toml
loxodrome-engine = { path = "../loxodrome-rs/engine" }
loxodrome-digest = { path = "../loxodrome-rs/digest" }
serde_json = "1"
```

```
use loxodrome_engine::{judge::*, rows, schema::Schema, session};
use serde_json::json;

fn main() -> Result<(), String> {
    let mut layout = json!({
        "format": 3, "crs": "OGC:CRS84", "name": "park", "version": 1,
        "limits_by": [], "quantities": {},
        "kinds": [{"name": "gate", "number": 0, "is": [], "properties": [
            {"number": 0, "name": "geometry", "type": "point", "optional": false,
             "link": "", "at_least": 0, "required": true, "severity": "error"},
            {"number": 1, "name": "steps", "type": "int", "optional": false,
             "link": "", "at_least": 0}
        ]}]
    });
    layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
    let section = json!({
        "format": 3, "words_of_core": 4, "schema": layout["digest"], "words": {},
        "properties": [["gate", "steps"]], "kinds": [], "texts": [],
        "labels": [], "files": ["gate.rs"], "examples": [],
        "rule": {"numbers": [], "id": "gate.steps", "version": 1,
            "text": "Keep the approach short.", "kind": "gate", "link": null,
            "limit": {"name": "max_steps", "value": 2, "stricter": 1,
                      "why": "Leave room for a ramp."}, "exceptions": []}
    });
    let layout = layout.to_string();
    let rows = r#"{"crs":"OGC:CRS84","gate":[
        {"id":"east","geometry":[10000,0],"steps":2},
        {"id":"west","geometry":[0,0],"steps":3}
    ]}"#;
    let map = rows::open(Schema::read(&layout)?, rows, || || ())?;
    let gates: Vec<_> = map.things(0).collect();
    let rule = open_rule(&layout, &section.to_string(), "", "")?;
    let handle = session::with(|s| s.hold_map(map));
    let result = (|| {
        rule_texts(rule)?;
        judge_passes(rule, 1);
        for gate in gates {
            let gate = gate as i32;
            for at in 0..judge_begin(rule, gate) {
                if judge_at(rule, gate, at) < -1 { continue; }
                let steps = session::number_of(gate, 1);
                if steps.is_nan() {
                    judge_gap(rule, 0, 2, gate, 1);
                } else {
                    judge_measured(rule, steps, -1);
                }
            }
        }
        judge_said(rule)
    })();
    drop_rule(rule);
    session::drop_map(handle);
    let report = result?;
    assert_eq!(report["passed"], json!(["gate.steps/east"]));
    assert_eq!(report["findings"].as_array().unwrap().len(), 1);
    assert_eq!(report["findings"][0]["subjects"], json!(["west"]));
    assert_eq!(report["gaps"], json!([]));
    Ok(())
}
```

Kind 0 and property 1 are **layout** numbers. Thing numbers come from
the map. Keep handles on this thread. Leave [`session::with`] before
calling the judge. It borrows the same session.

Call [`judge_at`] even for a single gate. −1 starts a one-thing
measurement. −2 skips it. A missing step count needs a [`judge_gap`]
for a missing value (0) about a property (2). A negative place in
[`judge_measured`] points to the first vertex. The judge retains errors
for [`judge_said`]. Drain it before freeing both handles, even on error.
The rule result omits map validation. Check [`session::validation`] too
when taking outside data.

[`rule_texts`] checks the schema and requires the gate table even
when the rule uses no text. Supply `"gate": []` for a known empty
table. Hosts that judge partial maps use [`report_texts`] and
include [`session::missing_tables`] in their reports.
Delete `"steps":2` and its preceding comma to get a `missing_value`
gap in place of the pass. `optional: false` does not make the count
required. It rules out known absence, while the count can be unknown.
The gap on that edited row has this shape.

```json
{"about":"steps","key":"gate.steps/east","reason":"missing_value",
 "rule":"gate.steps","subjects":["east"]}
```
