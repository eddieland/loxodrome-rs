# loxodrome

A rule asks how much room a post has. The answer is 1 m. The minimum is 1.5 m. Where should a map put the mark? **Start with [[A tour]]**. Follow five things through one rule to the point on the net that explains the finding.

Here for the distance library alone? Go straight to [[Distances]]. It measures on the Earth in Rust and Python. The map engine has its own geometry.

## The first hour

| Time you have | A place to stop |
| --- | --- |
| Five minutes | Read the picture in [[A tour]]. Predict which of the three lines matters. |
| Twenty minutes | Pick **one** language and follow the tour to the report. Compare `key`, `subjects` and `at`. The page includes the output so you can read while the first build runs. |
| An hour | Make the small change in [[Debug a rule]]. Explain the changed pin. Then try the missing seat count in [[Missing values]]. |

[Watch one rule on save](https://github.com/eddieland/loxodrome-rs/blob/main/docs/watch.md) to see which examples, findings and gaps changed.
[Try the two-minute example](https://github.com/eddieland/loxodrome-rs/blob/main/docs/live.md) with `lox watch tests/park/rules/post_clear.py --page` to see both deciding lines beside the editor.
[Check one key with `lox explain`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/explain.md) to see which measurements and limits led to that answer.
[Send a run with `lox report`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/report-file.md) to inspect the same findings in a list, on a map and on paper.
[Keep one page for a park in Louvre](https://github.com/eddieland/loxodrome-rs/blob/main/docs/louvre.md) so readers can comment across inspections.
[Keep the inputs and replay a judgement](https://github.com/eddieland/loxodrome-rs/blob/main/docs/keep.md) from a single file on another machine.

## From a schema to a finding

A **schema** describes things and their properties. A **rule** measures one thing or one link at a time. A **host** runs the rule. The **engine** owns the map, answers the rule's questions and compares the result with the limit. A **finding** records a broken limit. A **gap** means there was no verdict.

A pass can leave both lists empty. The module is the compiled form of the rule. The Python host can also call a Python rule directly. [[Three hosts]] explains how the answers stay comparable. When a word such as *profile* seems to mean two things, try the [[Glossary]].

[Data in, verdicts out](https://github.com/eddieland/loxodrome-rs/blob/main/docs/in-and-out.md) follows a park through two nights. Python can recover bad table rows. All three hosts can record the keys of passing comparisons in `passed` and `tried.passed`. A missing finding alone cannot prove a fix.

## What holds everywhere

- Keep map kinds in the schema. The engine knows points, lines, areas, links and columns. A special case for a swing would break that boundary.
- Keep verdicts in the engine. A new rule language uses the same interface. Hosts can schedule work. They must agree on completed judgements with the same inputs.
- Keep unknown, none and zero distinct. Never turn missing evidence into a pass.
- Reject incompatible contracts and unknown settings. Silently ignoring one can lose a finding.

Prefer a rule that is easy to read. Measure before making it faster. [[Decisions]] gives the reasons and the tests. [[Roadmap]] lists current limits and the examples that show them.

## Where to begin

| You want to change | Read |
| --- | --- |
| A property, a helper or a measurement | [[Schema]] • [[Modules]] |
| Positions, intersections or proximity | [[Exact positions]] • [[Engine]] |
| A walk between two lines | [[Along a line]] |
| Limits, exceptions, examples or the pin on a finding | [[Rules]] • [[Missing values]] |
| What a module can do or whether it still fits | [[Running a compiled rule]] • [[Module checks]] |
| A language | [[Python Compiler]] • [[Rust and TypeScript]] |
| A command, page or Python runner | [[Hosts]] • [[Judging in pieces]] |
| Time or memory | [[Profiling]] |
| The Rust or Python distance library and native bindings | [[Distances]] |

[README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md) for use • [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md) for writing a rule • [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md) for the interface • [CONTRIBUTING.md](https://github.com/eddieland/loxodrome-rs/blob/main/CONTRIBUTING.md) for changes. Update the page with the code. [[This Wiki]] explains publication.
