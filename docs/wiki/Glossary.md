# Glossary

A few words mean different things on different pages. Follow the question you are asking.

| Word | Which one? |
| --- | --- |
| **Word** | A helper in `words.py`, `words.rs` or `words.ts` belongs to one language. A declared measurement works across languages for one schema. A core word is an operation on numbers the engine offers to modules. [[Schema]] shows which file to edit. |
| **Profile** | Changing a limit? A TOML file in [[Rules]]. Walking the gap between two lines? A function of distance in [[Along a line]]. Looking for a slow call? [[Profiling]]. Cargo also calls its build settings profiles, including `rule` for Rust. |
| **Place** | A spot on a shape, possibly between vertices. A **position** is a latitude and longitude. In a finding, `at` is the pin and `limit.where` says which exception supplied the limit. See [[Rules]]. |
| **Layout** | The schema after names and types have been resolved into ordered tables. The engine reads its JSON. See [[Schema]]. |
| **Handle** | A number used to refer to something. A row id such as `P` survives moving a row to another map. Its handle need not. The engine clears temporary storage for places, lists and reasons at the next judgement. See [[Running a compiled rule]]. |
| **Problem** | An entry in `problems` explains why [[Engine]] left a row out. A fatal entry means the entire map was refused. A **gap** is the effect on one judgement. |
| **Nothing to measure** | The rule ran and found no applicable measurement. A **gap** means the current judgement could give no verdict. A **stop** means the whole rule failed. See [[Debug a rule]]. |
| **Piece** | A set of jobs with copies of the rows they need in [[Judging in pieces]]. In [[Along a line]] it is a stretch where one formula gives the reading. |

For a worked example, follow [[A tour]] from a row id to a place.
