Finish one call with a reading in **base units**. For a length, pass
micrometres, including any fraction. For a finding, `place` selects
the pin. A negative value uses the first vertex of the first subject.

The engine divides the reading by the limit's unit factor. It rounds
that quotient to the nearest whole count, with ties away from zero,
**before** comparing. For a maximum of 1 mm, 1,499 µm rounds to 1 mm
and passes. At 1,500 µm the count is 2 mm and fails. With `break_at`,
equality after rounding also fails. Pass the original reading so it
is rounded only once. See [the conversion](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs)
and [the tie rule](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/rows.rs).

Return codes are 0 for a pass, 1 for a finding and 2 for a gap.
The two gates below have a maximum latch clearance of 1 mm.

```
# use loxodrome_engine::{judge::*, rows, schema::Schema, session};
# use serde_json::json;
# fn main() -> Result<(), String> {
# let mut layout = json!({
#     "format": 3, "crs": "OGC:CRS84", "name": "park", "version": 1,
#     "limits_by": [], "quantities": {"Length":{"um":1.0,"mm":1000.0}},
#     "kinds": [{"name":"gate","number":0,"is":[],"properties":[
#         {"name":"geometry","number":0,"type":"point","required":true,
#          "severity":"error","optional":false,"link":"","at_least":0}]}]
# });
# layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
# let section = json!({
#     "format":3,"words_of_core":3,"schema":layout["digest"],"words":{},
#     "properties":[],"kinds":[],"texts":[],"labels":[],"files":[],"examples":[],
#     "rule":{"id":"gate.latch","kind":"gate","version":1,"text":"Latch clearance.",
#         "numbers":[],"link":null,"exceptions":[],
#         "limit":{"name":"max_gap_mm","value":{"of":"Length","unit":"mm","count":1},
#                  "stricter":1,"why":"Keep the latch engaged."}}
# });
# let layout = layout.to_string();
# let rows = r#"{"crs":"OGC:CRS84","gate":[{"id":"A","geometry":[0,0]},
#     {"id":"B","geometry":[10000,0]}]}"#;
# let map = rows::open(Schema::read(&layout)?, rows, || || ())?;
# let mut gates = map.things(0).map(|n| n as i32);
# let (a, b) = (gates.next().unwrap(), gates.next().unwrap());
# drop(gates);
# let rule = open_rule(&layout, &section.to_string(), "", "")?;
# let handle = session::with(|s| s.hold_map(map));
# rule_texts(rule)?;
for (gate, gap_um, expected) in [(a, 1_499.0, 0), (b, 1_500.0, 1)] {
    assert_eq!(judge_begin(rule, gate), 1);
    assert_eq!(judge_at(rule, gate, 0), -1);
    assert_eq!(judge_measured(rule, gap_um, -1), expected);
}
let report = judge_said(rule)?;
assert_eq!(report["findings"][0]["measured"], 2);
assert_eq!(report["findings"][0]["unit"], "mm");
# drop_rule(rule);
# session::drop_map(handle);
# Ok(())
# }
```

# Errors
Returns −1 on an invalid call. Check [`judge_said`] for the reason.
An invalid handle, a missing reading, a non-finite count or a rounded
count of magnitude 2⁵³ or more can cause this. After emitting candidates,
finish with [`judge_emitted`] instead.

# Panics
Call outside [`session::with`]. A second borrow of the same session panics.
