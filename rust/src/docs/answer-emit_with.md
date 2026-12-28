Evaluate the callback now. An error creates a gap for this partner
and preserves earlier measurements. Returning [`nothing`] from the
callback is invalid. Put fallible reads inside it.

```no_run
# use loxodrome_rules::{AtLeast, Judged, Length, Line, Point, Rule, measured, nothing};
// Emissions need the WebAssembly host.
const ROOM: Rule<Length> = Rule::new("gate.room", 1, AtLeast("min_room_mm"));
fn check(gate: impl Point, rail: impl Line) -> Judged<Length> {
  ROOM.emit_with(rail, || Ok(measured(gate.distance_to(rail)?)));
  nothing()
}
```

# Panics
As for [`Self::emit`], or if callbacks are nested.
