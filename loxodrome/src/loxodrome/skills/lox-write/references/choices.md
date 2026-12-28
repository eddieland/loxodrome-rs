# What to measure

- Counts use plain integers, including in `fails`. Use `AtMost("max_bags")`
  for ≤, `Below` for <, `AtLeast` for ≥ and `Above` for >. For a ban count
  occurrences and set the maximum to zero.
- A length limit rounds to the unit in its name. 3.7 m passes a 4 m
  minimum in metres. Use `min_depth_mm` for millimetres. Round ratios
  and areas to the nearest small unit. If decimal ties matter, supply
  whole base units.
- `Band("low_mm", "high_mm", Length)` fails strictly **inside**.
  Set `low_mm` at the top of the settings file. Under `[numbers]`
  give `high_mm = { value = 500, why = "Free above this level" }`.
  For a count omit `Length`. Test both ends and both inner neighbours.
- A missing field means unknown. Read it directly to let the engine give
  a gap. Use `Measured.nothing()` only for an intentional skip.
  In an optional choice or link a known none is `None` in Python,
  `null` on the map and `false` in a selector. Check `limits_by`.
  If a field is absent from the schema, propose it with meaning and units.
  Check the proposal before replacing the schema. Rebuild all modules after a change.

  ```sh
  lox schema-change . proposed.toml
  ```

## Links and searches

For a forward list named books on Shelf, `shelf.written(Shelf.books)`
counts entries, including repeats and absent targets. `len(shelf.books)`
needs the targets. A missing list gives `missing_link`. Supply `[]` for none.
A reverse list counts each source once. A source with an omitted list
can give `unknown_incoming`. Supply all tables on maps. Examples treat
unmentioned tables as empty.

Use `each=Shelf.books` to judge links with both ends. For independent
neighbours use `emit(other, lambda: Measured(other.height))` inside the
loop. Put uncertain reads inside the callback to keep a gap local.
Finish emissions with `return Measured.nothing()`. An unanswered read
outside cancels pending answers. Keys in examples use `S/B` for a link,
`S@B` for an emission. Repeated emissions to one partner need distinct
positions along the first drawing as a third argument.

Links miss unrecorded neighbours. Use `near` with a declared `reach`
covering the largest allowed search. A thing skips itself. A place can
find its own thing. Ties come in id order. Check the farthest search,
a tie and a survey edge. Direct distance to a known drawing needs no
search. Inside an area that distance is zero. Use `border_distance`
for the outline.

Import helpers from `loxodrome.rules` and generated geometry functions
from `kinds`. Compiled Python has no dictionaries or sort key functions.
For a list of links in a helper use `Links[Book]`.
