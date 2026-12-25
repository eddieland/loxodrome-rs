# loxodrome

How the parts of this repository work inside, for people who change them. To use them, read the [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md). To write a rule, read [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md). What a rule from any language has to give stands in the [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md), and no page here says it again.

There are two things here. One is a library of [[distances on the Earth|Distances]]. The other judges rules on a map: you say in a file what there is on your map, and a rule measures something on it and compares that with a limit. The example is a playground.

## From a schema to a finding

1. **The schema** says which kinds of things there are and what is known of them. It is printed as types for each language. [[Schema]]
2. **A rule** is written with those types, and built into a module of WebAssembly. [[Python Compiler]], [[Rust and TypeScript]], [[Modules]]
3. **A host** opens a map in the engine, starts the module, and asks it about one thing after the other. [[Hosts]]
4. **The engine** measures what the rule asks for. [[Engine]]
5. **The engine** also compares the value with the limit that holds there, and writes the finding. [[Rules]]

A rule in Python can also run as plain Python, without a module. It asks the same engine, so it says the same.

## What holds everywhere

These four ideas explain most of what looks odd in the code.

- **The engine knows no kind of thing by name.** It has points, lines, areas, links and typed columns. What a swing is, only the schema says. A test on the word `swing` in the engine would be a fault.
- **Each thing is done in one place.** Limits, exceptions, findings and the drawing of examples are in the engine and not in the hosts. So a page, a command and Python cannot come to different answers.
- **Not known is not none, and neither is zero.** A value that is missing ends the rule with "no verdict" and a reason. It never becomes a pass.
- **What does not fit is refused, with what to write instead.** A name that nobody knows, a module for another schema, a unit that is missing: passed over, each of them could lose a finding, and nobody would hear of it.

## Where to begin

| You change | Read |
| --- | --- |
| `engine/`: positions, lines, what is near | [[Engine]] |
| `engine/`: limits, exceptions, findings, examples | [[Rules]] |
| `schema/`, `digest/` | [[Schema]] |
| `compiler/` | [[Python Compiler]] |
| `rust/`, `typescript/` | [[Rust and TypeScript]] |
| What a module has or may take, or a measurement that rules share | [[Modules]] |
| `host/`, `page/`, `loxodrome/src/loxodrome/rules/run.py` | [[Hosts]] |
| `profile/`, `page/profile.mjs` | [[Profiling]] |
| `loxodrome-rs/`, `loxodrome/` | [[Distances]] |
| `python/`, `loxodrome/src/loxodrome/rules/` | [[Distances]] for the native module, [[Hosts]] for how plain Python judges |

A change is finished when its page says the same as the code. [[This Wiki]] says how a page gets here.
