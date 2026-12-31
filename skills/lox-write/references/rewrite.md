# Rewrite a rule from 0.1.1

An old rule returns `Measured` and has its limits on `@rule`. It keeps
working on 0.2.0 with the same answers, so nothing forces a rewrite. No
command does it for you. Change the form only. The id, version, names of
numbers, examples and every verdict stay. A rule that looks wrong is a
question to its owner, not part of the rewrite.

The [bin rule](bin.md) once read like this.

    @rule(
        "bin.fill",
        version=1,
        severity="warning",
        limit=AtMost("max_level_mm", Length, value=800, range=(700, 900), why="Leave room to shut the lid."),
        exceptions=[When({"open_top": True}, limits={"max_level_mm": 700})],
    )
    def bin_fill(bin: Bin) -> Measured:
        """Is the bin too full?"""
        return Measured(bin.level)

## The words

| Old | New |
| --- | --- |
| `limit=AtMost("max_mm", Length, value=300, why="…")` | Parameter `max_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), why="…")` |
| The same with `exact=True` | `limit(mm(300), exact=True, why="…")` |
| `limit=AtMost("max_posts", value=2, why="…")` | `max_posts: AtMost[int] = limit(2, why="…")` |
| `numbers=[AtMost("max_end_mm", …)]` with `also("max_end_mm", end)` | A second parameter, and `check(start <= max_start_mm, end <= max_end_mm)` |
| `numbers=[Input("min_run_mm", …)]` with `setting("min_run_mm", Length)` | `min_run_mm: Length = setting(mm(1000), why="…")` and the name itself. A count is `floors: int = setting(1, why="…")` |
| `range=(700, 900)`, `limits={"max_mm": 450}` | `range=(mm(700), mm(900))`, `limits={"max_mm": mm(450)}` |
| `-> Measured` and `return Measured(reading)` | `-> Result` and `return check(reading <= max_mm)` |
| `.at(place).show(end=other)` | `check(…, at=place, end=other)` |
| `return Measured.nothing()` in a rule without `emit` | `return Skip("short ride")` |
| `return Measured.nothing()` in a rule with `emit`, on every path | `return Done()` |
| `emit(other, lambda: Measured(reading), place)` | `emit(other, lambda: check(reading <= max_mm), along=place)` |
| `raise NoVerdict("cannot_measure", bin)` | `return Gap("cannot_measure", bin)`, in a loop with `emit` too. In a helper that returns a number or a place the `raise` stays |
| `Measured(n).lower_bound("missing_value", bin)` | `check(n <= max_n, could_grow=Gap("missing_value", bin))`, with one limit only |
| `Measured(int(not permit.signed))` against 0 | No limit, and `Pass()` or `Fail("not signed")` |
| `near` with `post.precedes(other)` | `each=pairs(Post, within=m(2))`, or keep the loop |
| A helper that returns `Measured`, in the same file | It returns `Checked` and takes the limit as `most: AtMost[Length]`. It returns `Result` if it can also skip or give a gap |
| The same in another file | It returns the reading and the place. The rule calls `check(reading <= max_mm, at=place)` |
| A helper that calls `emit` | Move the `emit`, and the place for `along=`, into the rule. The helper returns `Checked` |
| Numbers in a TOML file | The file stays. Write `limit(round_to=mm(1))`, `limit(exact=True)`, `limit()` for a count or `setting()` |

`AtMost` compares with `<=`, `AtLeast` with `>=`, `Below` with `<` and
`Above` with `>`. Leave a rule in the old form if it uses `Band`,
`upper_bound` or `so_far`, `lower_bound` with several limits, or if one of its
paths compares only some of the limits. The new form has no words for these.
A distance that can only shrink was `upper_bound`, so `could_grow` is wrong for it.

## Keep the verdicts

- **Rounding.** An old limit without a word about it rounds to one unit
  of its name. Write `round_to=mm(1)` for `_mm` and `round_to=m(1)` for `_m`.
  With a quantity of the schema write one of its units, `Weight(1, "kg")`
  for `_kg`. Use `exact=True` only if the old rule or `[comparison]` in its file did.
- **A recorded number with a unit.** `mm(post.depth_mm)` and `Weight(bin.load_kg, "kg")`
  rounded the number to the smallest unit of the kind. In a rule that returns
  `Result` they keep every digit. Add `.rounded("um")` to a length and
  `.rounded("kg")`, the smallest unit in the schema, to a quantity of your own.
  Round each number, not the sum. A field with a unit in the schema, such as
  `bin.level`, needs nothing.
- **Order.** The limit from `limit=` comes first in the signature. Read the
  values in the old order. The first one missing names the gap.
- **Pin.** No `.at(…)` before means no `at=` now. Never measure to the pin.
- **Lambda.** Keep each `lambda` in `emit`. It keeps a gap on its own target.
- **Skip or gap.** A skip stays a skip and a gap stays a gap.
- **Numbers in a file** stay there, with ranges, exceptions and shared names.
- **Everything else** stays, `frame.name_in_finding()` included. A constant
  reading goes into `check` like any other, `check(mm(0) >= min_room_mm)`.
- **Measurements** stay, `chute.geometry.height_at(place)`, `nearest_gap`, `heights`
  and `.distance_to(…)` included. So do `reach=`, `horizon=` and an `emit`
  without a `lambda`.
- **A yes or no** changes the report. The finding has a `reason` and no
  `measured`, and `fails("P", 1)` becomes `fails("P", "not signed")`. If somebody
  reads the number or a profile sets it, keep the count.
- **Pairs** measure the shorter way of the two ends. That can move a reading
  by about a micrometre, and a gap on one pair takes all answers of its
  first thing. If no verdict may move or the old rule reads a field inside
  the `lambda`, keep `near` and `precedes` and change only the answer.
  A reading from `nearest_gap` fits `pairs` too, with `at=gap.at`.

## One rule at a time

Copy `schema.toml`, `rules/` and any `measures/` into a new folder `old/`
first. Then judge the untouched rules on a real map. Exit 4 means findings.
Keep the old rule as a module too. The guide puts this copy beside your folder
and calls it `before/`. One copy is enough. If the rules import from a package, as
in `from mill.kinds import Bin`, copy the folder above `mill/`. Judge there, with
`mill` in place of `.`. Inside `mill/` the import is not found.

```sh
lox judge . --map map.json --record-passes --json > before.json
lox compile rules/bin_fill.py --out old/bin_fill.wasm
```

Rewrite one file. The first command here names the line of a mistake and
compiles the rule. The second runs the examples in the compiled rule and can
tidy the file. Then judge the same map again.

```sh
lox check .
lox try rules/bin_fill.py --map map.json
lox judge . --map map.json --record-passes --json > after.json
lox fuzz rules/bin_fill.py --against old/bin_fill.wasm --seed 17
```

Compare the two reports with `python same.py before.json after.json`.

`same.py`

```python
"""Compare two reports about one map. Print every difference."""

import json
import sys
from collections import Counter

PARTS = ("stopped", "findings", "gaps", "passed", "pass_readings", "not_in_data")


def entries(report, part):
    """Count each entry, because a key can be there twice."""
    found = report.get(part, [])
    found = found.items() if isinstance(found, dict) else found
    return Counter(json.dumps(one, ensure_ascii=False, sort_keys=True) for one in found)


old, new = (json.load(open(name)) for name in sys.argv[1:])
assert old["map_digest"] == new["map_digest"], "judge the same map with both"
missing = old["builds"].keys() ^ new["builds"].keys()
assert not missing, f"only one folder judged {', '.join(sorted(missing))}. See problems in its report"
same = True
for title, first, second in (("", old, new), ("tried ", old["tried"], new["tried"])):
    for part in PARTS:
        was, now = entries(first, part), entries(second, part)
        print(title + part, was.total(), now.total())
        for sign, more in (("-", was - now), ("+", now - was)):
            for line in more.elements():
                same = False
                print(sign, line)
if old["stopped"] or new["stopped"]:
    same = False
    print("a rule stopped, so nothing was compared for it. Read `why` in the report")
print("the same" if same else "different")
sys.exit(not same)
```

It has to end with `the same`. Only a rule that now says `Fail` may show its
own keys with a reason in place of the number. Give both runs the same
options. Put a rule that is refused back in its old form before you go on. Look for your rule in
`before.json`. A map without a finding, a gap and a pass for it proves
little. A pass has its reading in the report only under an exact limit.

Fuzz draws maps around the limits and compares findings, gaps and passes.
**It does not see a lost rounding**, because it draws whole numbers for a column
that gets its unit in the rule. For `Weight(bin.load_kg, "kg")` and a limit of 200
put rows with 199.6, 200.4 and 200.5 into a copy of your map and judge it with both.
It counts a new `Skip` or `Fail` as a difference. For a rule with a `Skip` save
this beside `schema.toml`. It judges each drawn map with the folder `old/`
and compares findings alone, also of a rule on trial. An old rule that stopped is an
error, not an empty list. A new `Fail` has only the reports to go by.

`before.py`

```python
"""Judge one map from `lox fuzz` with the old folder. Print what it found for one rule."""

import json
import subprocess
import sys

folder, rules, rule = sys.argv[1:]
with open(f"{folder}/fuzz.json", "wb") as file:
    file.write(sys.stdin.buffer.read())
judge = ["lox", "judge", rules, "--map", "fuzz.json", "--json", "--make"]
report = json.loads(subprocess.run(judge, cwd=folder, stdout=subprocess.PIPE).stdout)
# A rule with trial = true reports under `tried`.
parts = (report, report["tried"])
for part in parts:
    for one in part["stopped"]:
        if one["rule"] == rule:
            sys.exit(f"the old {rule} stopped: {one['why']}")
if rule not in report["builds"]:
    sys.exit(f"{folder} has no {rule} that builds")
print(json.dumps([one for part in parts for one in part["findings"] if one["key"].startswith(f"{rule}/")]))
```

```sh
lox fuzz rules/bin_fill.py --against 'cmd:python before.py old . bin.fill' --cases 12
```

Its three words are the old folder, what `judge` takes there, and the rule. With
imports from the package `mill`, run it beside `mill/` and write `mill` for the dot.

Give a longer search more time with `--seconds 100`. If fuzz fails, read
`check` under `failure`. Only `against` speaks about the rewrite. For any
other check run fuzz on the old rule. If it fails too, the fault is old.
Report it and go on with `--skip` and the name of that check.

## What the refusals mean

- “say how it compares”. The limit lacks `round_to` or `exact=True`.
- “`and` would drop a comparison”. Put a comma between the two.
- “Each check needs every limit of its rule”. Name them all in one `check`.
- “is no yes or no”. An `if` compares with a limit. Return the `check`.
- “keep the numbers in one place”. `limit=` or `numbers=` is still on
  `@rule`, or a TOML file still has the numbers.
- “is declared and never checked”. A `return Measured(…)` is left.
- “end it with Done()”. The rule uses `emit`, so none of its paths returns `Skip`.
- “and none were”. The `emit` stands in a helper. Move it into the rule.
- “write the literal value here”. `-> Result` is missing, or a `When` lacks
  `limits={…}`.
- “import distance above @rule and keep that name”. A local variable has
  the name of a word such as `distance`, `limit`, `check` or `m`. Rename it.
- “needs a number of the same kind”. Give the limit in `When` its unit.
- “is no limit, so write setting(…)”. The type is wrong if a `check` compares
  with it. Write `AtMost[Length]`, not `setting`.
- “at most once”. The number comes first and without `value=`.
- “is not returned, so nobody sees it”. `.at(…)` or `.show(…)` stands after
  the `check`. Write `at=place` inside.
- “it needs `severity`”. Take it from the old file, not from the message.
- “give Gap a literal reason”, “write the number itself”. The reason and the
  limit stand there as written, not under the name of a constant.
- “pass each helper argument once in order”. No names and no defaults in a call
  that hands on a limit.
- “is a limit. Compare a reading with it inside check(…)”. The limit goes to a helper
  in another file. Let that return the reading.
- “there is no `max_unsigned` here”. A profile still sets the number of a rule
  that now says `Fail`. Take it out of the profile, or keep the count.
- “in place of the number”. The rule says `Fail`, so the example expects its
  reason, `fails("P", "not signed")`.

Every shape stands old beside new in the guide,
<https://github.com/eddieland/loxodrome-rs/blob/main/docs/rewrite-0.2.md>.
