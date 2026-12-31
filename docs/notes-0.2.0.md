Rules can be written shorter: the limits stand in the signature, and the body says what must hold. Nothing has to be rewritten. Rules of 0.1.1 build and answer as before, and compiled modules and kept runs of 0.1.1 still work.

**What an upgrade asks from you**
- Python 3.12 or newer. [Staying on 0.1.x](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/rule-stability.md#python-310-and-311) is possible, those versions remain on PyPI.
- Update every host before you rebuild rules. What 0.2.0 builds has module format 4, old source included, and 0.1.1 sets such a module aside.
- If a program reads your reports: a finding of a rule without a number has a `reason` and no `measured`. That happens only once you write such a rule.
- To move old rules to the new style, take one at a time: [old and new side by side](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/rewrite-0.2.md), with the way to prove that the answers stay the same. No command does it for you.

**New in rules**
- [Plain checks](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/plain-checks.md) in Python: `return check(start <= max_start_mm, end <= max_end_mm)`. Each limit says whether it compares the full reading or a rounded one.
- `Pass()`, `Fail("not signed")` and `Skip("short ride")` for questions without a number, in Python. Rust and TypeScript have only the old form. `--record-skips` lists what was skipped and why.
- Rules about two neighbours with `each=pairs(Post, within=m(2))`. Each pair is judged once.
- [Units](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/units.md) for slopes, speeds, areas, turns and bearings, and [heights](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/heights.md) that cannot be mistaken for lengths. Subtract two for a fall. Doubling a height, adding two or comparing one with a length is refused, because the answer would hang on the datum of the survey. Both are for plain checks in Python, and rules in the old style read heights as before.
- In a plain check a number that the rule gives a unit, such as `mm(post.depth_mm)`, keeps every digit, and only the limit rounds. A rule in the old style rounds it as before, so a rewrite can change a verdict close to a limit. The guide says [how to keep the old answer](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/rewrite-0.2.md#a-recorded-number-that-gets-its-unit-in-the-rule).

**New in the command**
- `lox check` now says `ok` only for a Python rule that `lox judge` takes too: it type checks and compiles each rule as well as running its examples. A rule that passed in 0.1.1 can therefore fail in `lox check` now, where `lox judge` would have set it aside. If your CI runs it, expect that and a longer first run. It leaves your files as they are, while `lox try` and `lox judge` can still tidy them with Ruff.
- `lox fuzz` goes on until it has reached every exception of a rule, as far as its time allows, and names those it did not reach.
- `LOX_PAGING=always` lets `lox judge` work on a map [larger than the memory](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/large-maps.md#when-the-map-is-larger-than-the-memory), on 64-bit Linux.
- `lox init` starts with a plain check.

**Repaired**
- In a browser or Node a rule no longer stops on a map that needs more than 2 GiB.
- `lox find . --words crosses itself` works on early versions of Python 3.12 too.

**For agents**
- The [skills](https://github.com/eddieland/loxodrome-rs/blob/v0.2.0/docs/skills.md) write rules in the new style and can rewrite old ones. Take them from this release.

**Known limits**
- A forbidden band, a count that stops at the edge of the survey, a reading that could only be smaller, and an unfinished count in a rule with several limits have only the old form.
- A column of the map cannot hold a slope, speed, area, angle, bearing or duration yet. Record a plain number and give it the unit in the rule, `pct(chute.grade)`.
- `lox fuzz` against a compiled old rule counts a new `Skip` as a difference. The guide has a way round it.
- Do not give a helper file and a folder the same name, such as `words.py` beside `words/`. Python reads the folder and `lox judge` the file, so a rule can pass wrongly.
- `lox check` compiles a rule but runs its examples as Python only. `lox try` and `lox judge` run them in the compiled rule too.
- Two lines that touch only at a tip can measure about a billionth of a micrometre apart in place of zero. Only a rule that compares the full number with exactly zero sees it.
- Do not save a rule or its helpers while `lox judge` builds them. Two runs that both refresh `kinds.py` at the same moment can stop one of them; run it again.
- No Windows yet. Wheels for Linux (Intel and ARM) and Macs with Apple silicon, Python 3.12 to 3.14.
