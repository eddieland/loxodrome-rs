# Rules

What the engine does around a rule. A rule only measures. Which things it is asked about, which limit holds, what a finding says, and whether its examples hold, is in `engine/`. So it is the same for each language and in each host. How to write a rule is in [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md).

## One judgement

[`judge.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge.rs) has the steps, and each host goes through them in the order that the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#what-a-host-does) lists. `judge_at` clears the shelves of the engine, for each link anew. So nothing of one judgement is there in the next.

**If the rule is broken, it gives no report.** `judge_said` returns an error and throws away what was there. A checked arithmetic gap withholds only the current verdict. Half a list of findings looks like a whole one.

Once the rule has finished, `judge_said` sorts the findings and gaps and hands the lists to the report. Both here and when the native host gathers several rules, the lists already contain JSON values. Moving them into the report saves a copy of each finding and its places.

## The limit

A rule says only the name of its limit and what it is. The number stands in the file beside it. The name ends in a unit, and the value is rounded to that unit before the two are compared. So a report never says that 1200 is less than 1200. The price is that the unit has to be small enough. `make try` looks for that.

An exception sets another limit for some things, by a property that the schema lists in `limits_by`. If several hold, the innermost place decides. A property that leads on to its own kind is followed: in `tests/park` a corner can lie in another corner.

**If nobody knows what an exception goes by, the engine still tries.** Take a swing without an age group, with 1200 mm for all and 900 mm for toddlers. With 800 mm it breaks both, so it is a finding. With 1300 mm it breaks neither, so it passes. With 1000 mm nobody can say, and there is no verdict. To give up each time would hide findings that are certain. To take the general limit would report some that are wrong. For a choice the engine tries only values allowed on that kind. If the choice is required and every value has an exception, there is no extra case for the general limit. An optional choice can also be empty.

A rule on a link holds each end against its own limit. If both are broken, the one with the higher severity is told. When one end certainly fails and the other might fail, the report gives the certain limit and the highest severity of any limit that the value could break at either end. A link that is turned around cannot be judged, since the data does not have it: judge the link behind it.

## Settings

[`settings.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/settings.rs) is the only code that reads the TOML beside a rule, and a profile. A host hands over texts. If each host read them, there would be one reader in each language, and the smallest difference would be another verdict.

- **`fill`** puts the file into what a rule says about itself, when a module is built. So a module is a whole rule and needs no other file.
- **`open_rule`** takes a newer file and a profile on top, when a map is judged.

A rule then has two sets of settings: what it was built with, for its examples, and what holds now, for maps. The engine knows which maps it drew itself. Without that, a profile with another limit would make sound examples fail.

A profile is checked against the rule on which it lies. It is refused if it would loosen an exception without naming it, or if a part of it does nothing. Both are mistakes that no report would show. What is odd and still allowed comes back in `rule_notes`.

`trial` and `when` only go through the engine. The host acts on them: see [[Hosts]].

## Findings and gaps

A finding has the rule and its version, the ids of what is judged, a key made of these, the place, the value, the limit with the place where it comes from, the severity, and the places that the rule shows. The key stays the same if the value changes, so a program can tell an old finding from a new one.

Read `subjects` and `key` in both arrays. A link with no verdict names both ends when known. Keep every occurrence. For one release `subject` on a gap also names its first end.

Each `emit` adds an id to the key. The engine snapshots the names and places for that measurement. The host finishes all of them with `judge_emitted`. An uncertain limit affects just that comparison. A no-verdict return discards the pending batch. A rule measuring distances should cover its entire permitted range. Giving it a limit would make its measurements and dependencies vary with a profile. Start fresh for a new profile. On a map edit replace the whole set for a first thing that read a change.

A gap says that there is no verdict, and why. The reasons are `missing_value`, `missing_link`, `missing_thing`, `missing_height`, `too_short`, `not_in_data`, `beyond_reach`, `arithmetic` and `cannot_measure`. `not_in_data` is for a property of a kind of which there is nothing on the map. The report counts those by property and does not list each thing. If there are things of that kind and none says the property, each one gets `missing_value`.

## Examples

An example is a small map in meters and what the rule says about it. [`example.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/example.rs) draws each at four places on the Earth: at the equator, in the middle of the north, near the line where the date changes, and far north. At three of them it is also turned. So a rule that compares latitudes, or takes a degree for a length, fails at one of them, although it looked right at the first. An example that says `north_up` is moved and not turned.

A place in a finding counts as the expected one within 2 mm, since a position lies on a grid. A value has to be exactly the expected one, in the unit of the limit.

The hosts judge each example forwards and then backwards. A rule that keeps something from one thing to the next is mostly right in only one of the two orders.

A rule needs at least one example with a finding, or the engine refuses it. A rule that never finds anything would hold in all others.

**That the examples hold does not say that the rule is right.** It says that the code does what its author worked out by hand. So `make try` goes further ([`lox-try.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/host/src/bin/lox-try.rs)): it changes the limit a little, or takes a value away, and looks whether an example notices. For that it changes what the rule says about itself and never its code. So it works for each language.

## What would break it

- **A limit that a rule compares by itself.** Then no exception, no profile and no "not known" works for it.
- **A host that reads the settings, or passes over a step.** The tests in [`judge_tests.rs`](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge_tests.rs) hold the engine, and `make test-native` compares the hosts.
- **A new name in the TOML that an engine from before passes over.** Every name that is not known is refused, and that has to stay so.
