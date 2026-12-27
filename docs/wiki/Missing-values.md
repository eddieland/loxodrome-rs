# Unknown, none and zero

Is a chute safe to judge if nobody recorded the depth of the sand? Filling every blank with zero would give a confident answer to a question the map cannot settle.

## Follow the last drop

Look at [chutes.json](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/chutes.json) and `chute.drops` in [Python](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_drops.py), [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_drops.rs) or [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_drops.ts). The rule subtracts the depth of sand from the biggest drop. The [maximum](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/chute_drops.toml) is 1500 mm.

| Chute | What the map says | What follows |
| --- | --- | --- |
| A | `hard` has `"depth": null`. The schema allows none. | No sand. The full 1900 mm counts. Finding. |
| B | `sand` has `"depth": 400` in mm. | 1900 − 400 = 1500 mm. At the limit, so it passes. |
| C | No heights. | `missing_height` before the rule can choose a drop. |
| D | `unseen` has no `depth` field. | `missing_value` when the rule asks about the pit. The pit exists. |

**Zero is a reading.** In the [playground rule](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/rules/swing_room.py), `seats = 0` deliberately skips division. The example “The seats are gone” passes. Leave out `seats` and “Nobody counted the seats” gets no verdict. The helper that draws a swing omits that key when passed Python `None`. Look at the row when in doubt.

## Which part is missing?

- A missing required input ends that measurement. The rule reports a **gap** on what it judged. Read `reason` and `about` together. A missing link list differs from a known link to a missing thing.
- An optional value with explicit `null` reaches the author as `None` in Python, `null` in TypeScript or `Option::None` in Rust. The rule decides what to do. In Rust `?` propagates an unknown separately.
- An absent kind can matter even before you read a property. If a post is the only row, who carries what? For a known empty set of frames give **both** `"net": []` and `"slide": []`. If only one table arrives, a frame search and a count of frames carried by a post both give `missing_table` and name the other table. A missing `posts` field on a slide gives `unknown_incoming` on reverse reads, even on a distant post. In an edit, an empty list does not delete existing rows.
- Sometimes only the **choice of limit** is unknown. The engine can still prove an answer. Follow the possible limits before calling it a gap.

```mermaid
flowchart TD
  A["1000 mm per seat · age omitted"] --> B["Toddlers need 900 mm"]
  A --> C["Others need 1200 mm"]
  B --> D[Pass]
  C --> E[Fail]
  D --> F[No verdict]
  E --> F
```

In that [swing rule](https://github.com/eddieland/loxodrome-rs/blob/main/example/playground/rules/swing_room.toml), explicit `age_group: null` selects the general minimum. At 1000 mm it gives a finding. With the field omitted, 800 mm fails either way and 1300 mm passes either way. If a possible exception switches the rule off, it can prevent a certain finding. See [[Rules]] for two ends of a link.

## A row was rejected

Suppose slide S links to post P and has an invalid age group. Find S in `findings` by its key `schema.invalid_choice/S@age_group`. A rule on S loses the whole row, even if it would have used only another field. A judgement on S gets `schema`. Counting frames at P or following a link to S gives a gap with the same `cause`. A damaged list of posts can affect any reverse list for that property, giving `unknown_incoming`. Each known pair on a sound list keeps its own judgement.

A search that could include S gets a gap pointing to S’s finding, even if the remaining list is empty. Its outline can rule out a distant search. Without a usable location every search for its kind is uncertain. The same checks apply to links followed while choosing a limit. Repairing the row restores those judgements.

## Counting the other way

Two toddler slides can overload their shared post. Delete the list of posts from one slide and the known list on the other slide still proves **one** load. It cannot prove the total. The whole run and [[Judging in pieces]] both give `unknown_incoming` and name the slide with the missing list. The piece carries that evidence even if the slide lies outside it.

For `each=Frame.posts` the known pairs stand even if P is missing. An omitted `post` table gives `missing_table` about `post`. A supplied, windowed `post` table gives `outside_coverage` about `post` on that pair. With a supplied global table, even `[]`, the gap points to `schema.missing_target` on the slide's `posts` field. The slide is still available and `written` counts every entry. A missing slide table supplies no slide ids. The engine creates no pairs for those unknown slides. It still judges the known pairs on nets.

Check `test_a_list_with_nothing_in_it_says_that_there_is_none` in [test_example.py](https://github.com/eddieland/loxodrome-rs/blob/main/tests/test_example.py) and `only_an_available_choice_can_select_the_default` in [judge_tests.rs](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs). To investigate the actual report, follow [[Debug a rule]].

## How far a search reads

To check a height without claiming it is known, ask `knows_height` (`knowsHeight` in TypeScript) at a place on that survey. A missing observation makes it false. To give a gap for one partner without losing another finding, make the read inside the `emit` callback. A read that fails while selecting partners still ends the call. See the [park crossings](https://github.com/eddieland/loxodrome-rs/blob/main/docs/results.md).

The engine orders neighbours by distance and then id. A direct loop over `near` can finish before a rejected neighbour. If slide A is 0.5 m away and damaged slide B is 1 m away, `post.clear` can finish at A. A rejected row can cut the search short, even on a tie. `post.room` needs the complete search, so a rejected neighbour can still discard its partial findings. Counting the neighbours also needs the whole list. Without a usable outline, B could be first.

## When the map ends

A host can put a closed outline in `covers.shell`, longitude first in integer nanodegrees. Include every shape that meets that outline or its interior. Override the outline per table with `covers.kinds`. Keep each corner within 600 km of the first. [[Engine]] explains the path between distant corners. If any part of a search reaches outside the relevant window or the engine cannot prove clearance, the gap says `outside_coverage` and names the table. Even the nearest neighbour could be missing. A search inside a partner's emission leaves other answers intact. A forward walk can still give a proven bound when one branch leaves the window. Follow the place, line or area used for the search, including the far end of a link.

A source outside the window could link to any post. To judge interior posts, supply a proven bound such as `"incoming_m":{"frame.posts":3}` in `covers`, or supply both source tables in full and declare them `"world"`. A missing field still counts as unknown. See the [two posts at the survey edge](https://github.com/eddieland/loxodrome-rs/blob/main/docs/coverage.md).

## Checking one id

Slide A stands 498 mm from P and names only Q as its support. Q is far away. A bad age on Q leaves `post.near` without a verdict on A/Q. The written ids still establish that P does not support A. If Q has no trusted position, it might be within 300 mm of P and the opening search for posts gets a gap.

For a point and a forward list on lines, use `nearest_unlinked(post, Frame.posts, meters(2))`, `nearestUnlinked(post, Frame.posts, meters(2))` or `nearest_unlinked(post, Frame::POSTS, meters(2.0))`. Return it directly from a rule with a minimum length limit. It searches every kind that inherits the list. Missing lists and lists shorter than the schema minimum leave membership unknown.

Imagine first that every unknown list excludes P, then that every unknown list includes P. The second choice can only remove candidates. Every completion therefore gives a minimum between those two distances, taking an empty set as infinity. Rounding to the limit's unit preserves that order. If the lower distance passes, every completion passes. If the two written distances agree below the limit, every completion gives that finding. Otherwise the extremes themselves prove that the result can change.

Two frames touch P and omit their lists. A third is 0.111 mm away and names only Q. Both extremes write 0 mm. The nearest frame can change, so the finding names only P and pins to P. The helper uses that same pin whenever several drawings share the winning written distance, even when some list P. This keeps the pin stable as lists are filled in. With one drawing at the winning distance, the rule names it and pins to its nearest place.

Move the third frame to 0.6 mm. Now the two extremes write 0 and 1 mm. Both fail a 1500 mm limit, but they give different findings. The `missing_link` gap lists both unknown frames in `missing`. Each could change the result with the other one carried. A list matters exactly when its frame could fail and its written distance is below the first certain candidate's, or there is no certain candidate and it could fail.

For `post.room` every frame has its own answer. A missing list makes that frame's distance a lower bound. If it already passes, that pair is clear either way. Otherwise the callback leaves a gap just for that pair. In `post.apron` the count depends on the slide's pin and the pits near it. Keep both reads in its callback.

## Unknown unit

If net N declares `stones` for `tested_with`, its `schema.invalid_unit` finding records the supplied unit and the accepted units. A read of that value gets a gap with the key of that finding. The same net can still take part in `post.near`. An edit can restore the value by supplying N with a recognised unit.

## Anonymous edits

Row numbers restart on every edit. Two unnamed slides in row 1 of successive edits might be different slides. The engine keeps both outlines, both sets of links and two distinct finding keys. A new valid id can account for one occurrence with the same kind, usable named drawing, heights and other fields. Sending the same named object twice still accounts for only one occurrence. A scalar such as `7` or an object without a usable outline stays uncertain until you open a fresh map. An empty edit leaves existing rows alone.
