# Decisions

These are the boundaries to look for in a review. The alternatives are ways to think about the trade, without assuming anyone built them. The last line of each gives a condition for reconsidering the choice.

## 1 · Where map knowledge lives

**Chosen** — Describe kinds in a [[Schema]] and generate each language's types.<br>
**Instead of** — Teaching the engine about posts and nets.<br>
**Because** — One layout gives all three readers the same properties. See `test_the_printed_classes_say_what_the_layout_says` in [test_schema.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_schema.py).<br>
**Revisit if** — A relation needed across schemas cannot be expressed by kinds, links or a shared measurement.

## 2 · Who decides

**Chosen** — Rules measure. The engine rounds, resolves exceptions and compares.<br>
**Instead of** — Writing the threshold in each rule or host.<br>
**Because** — A profile can change the live limit while the examples keep theirs. See `a_file_and_a_profile_change_the_limit_and_no_example` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs).<br>
**Revisit if** — A real rule needs a comparison the shared [[Rules]] model cannot express.

## 3 · What a blank means

**Chosen** — Keep unknown, explicit none and zero distinct.<br>
**Instead of** — Filling a missing count with zero.<br>
**Because** — That could pass an uncounted swing. [test_the_small_map](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py) expects a gap.<br>
**Revisit if** — A schema can prove a default from the data and preserve [[every uncertain verdict|Missing values]].

## 4 · Which side of the line

**Chosen** — Store grid positions and use integer tests on a local plane.<br>
**Instead of** — Giving each caller a tolerance in degrees.<br>
**Because** — Longitude shrinks towards a pole. `membership_uses_the_area_plane_in_every_judgement` in [tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/tests.rs) catches a change of plane.<br>
**Revisit if** — A wider model preserves boundary decisions and quantifies error beyond the [[local limit|Exact positions]].

## 5 · What happens between vertices

**Chosen** — Follow the gap continuously [[along a line|Along a line]].<br>
**Instead of** — Checking only drawn points.<br>
**Because** — Two slides can cross halfway. See “They cross between drawn places” in [post_passage](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_passage.py).<br>
**Revisit if** — A cheaper method bounds the error tightly enough to preserve extrema, witnesses and threshold shares.

## 6 · What a search promises

**Chosen** — Declare reach from the thing under judgement.<br>
**Instead of** — Recording only the neighbours returned last time.<br>
**Because** — A net can move into an empty search. See [test_what_comes_near_after_an_edit_is_seen](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py).<br>
**Revisit if** — Another dependency model finds new arrivals and bounds the inputs to [[pieces|Judging in pieces]].

## 7 · How a rule travels

**Chosen** — Package one compiled rule and its examples as WebAssembly.<br>
**Instead of** — Installing a language runtime for every kind of rule in every host.<br>
**Because** — [wasm.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/wasm.mjs) and [native.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/native.mjs) can check the same modules against Python.<br>
**Revisit if** — Another format preserves portable execution, narrow imports and source diagnostics across [[hosts|Three hosts]].

## 8 · When to refuse a build

**Chosen** — Check the layout digest and the dependencies a module names.<br>
**Instead of** — Trusting a version string alone.<br>
**Because** — A property number can change meaning. See [what_a_rule_cannot_see_does_not_count](https://github.com/eddieland/loxodrome-rs/blob/main/digest/src/lib.rs).<br>
**Revisit if** — A more selective [[compatibility check|Old modules and new schemas]] covers embedded numbers and imported ones alike.

## 9 · What survives a stop

**Chosen** — Discard a stopped rule's partial report. Keep the other rules.<br>
**Instead of** — Publishing what ran before the trap.<br>
**Because** — Row order would decide which faults people saw. See [a_rule_that_stops_on_the_map](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/aside.rs).<br>
**Revisit if** — Callers can distinguish incomplete evidence from a completed judgement through every reporting path.

## 10 · Who owns a finding

**Chosen** — Assign one owner per rule and first id. Preserve occurrences in source order.<br>
**Instead of** — Judging overlapping fragments and removing repeated keys.<br>
**Because** — “Twice linked” in [post_near](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_near.py) needs both occurrences. [pieces.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/pieces.mjs) also tests colliding keys.<br>
**Revisit if** — A different plan keeps multiplicity, missing evidence and stop behaviour while moving fewer rows.
