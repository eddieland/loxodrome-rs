# A Rust lox beside the Python one

The engine, compiler, profiler and schema reader are Rust. The installed
`lox` puts about 12,000 lines of Python in front of them. `lox-rs` is a
second command that judges, replays and reports **compiled** rules on a
machine without Python. The Python `lox` stays the one that ships. Nothing
here changes the wheel, its dependencies or the release.

## What each command needs

**None** means no Python at any point. **Rule** means that Python is needed
only to import, check or build a rule written in Python, and that the rest
is already Rust or could be. A folder of compiled rules is what
`lox compile FOLDER --out DIR` writes.

| Command | Options of its own | Python | What it needs it for |
| --- | --- | --- | --- |
| `judge [FOLDER]` | `--map` `--profile` `--jobs` `--packed` `--spill` `--record-passes` `--record-skips` `--keep` | None on compiled rules | Rule: type check, Ruff, import, declaration |
| `replay FILE` | `--jobs` | None | |
| `layout FOLDER` | | None | |
| `describe FOLDER` | | None | Today it imports the generated `kinds.py` |
| `types FOLDER` | | None | As `describe` |
| `report [FOLDER or RUN.lox]` | `--map` `--profile` `--report` `--record-passes` `--record-skips` `--time` `--out` `--to` `--address` `--title` `--artifact` `--allow-http` `--dry-run` | None on `rules/*.wasm` and kept runs | Rule. Publishing also needs the `louvre` extra |
| `explain KEY [FOLDER or RUN.lox]` | `--map` `--profile` `--rule` `--report` `--html` | None on `.wasm` and kept runs | Rule, built with answer locations |
| `find [FOLDER] [TERM…]` | `--any` `--without` `--only` `--words` `--measurements` `--like` `--unused` | None on compiled rules | Rule. Python signatures come from the installed library |
| `schema-change OLD NEW` | | None on `rules/*.wasm` | Rule |
| `init [FOLDER]` | | None | It writes a Python rule |
| `completion SHELL` | | None | Rule ids and keys come from a Python helper today |
| `help [COMMAND]`, `--help`, `--version` | | None | |
| `check FOLDER [RULE…]` | | Rule | Runs the examples in the interpreter |
| `said FOLDER RULE` | | Rule | A module carries the same text, with the settings filled in |
| `compile RULE or FOLDER` | `--out` | Rule | Type check, Ruff, declaration. The compiler is Rust |
| `try RULE or FOLDER` | `--map` | Rule | The trial of the module is Rust |
| `watch RULE [FOLDER]` | `--map` `--profile` `--once` | Rule | Rebuild on save |
| `profile RULE or FOLDER` | `--map` `--against`, and for a folder `--share` `--key` `--anonymous` | Rule. `lox` takes no compiled ones here | The measuring, the table and the file without names are Rust, and work on modules |
| `fuzz RULE or FOLDER` | `--schema` `--against` `--seed` `--cases` `--seconds` `--faulty` `--skip` `--differences` `--tolerance-mm` `--reference-seconds` | Rule | Compares the interpreter with the module |
| `upgrade FOLDER` | `--write` | Rule | Edits Python source through its syntax tree |

`--json` and `--text` work with all of them. `--limit`, `--offset` and
`--full` page `check`, `find`, `try`, `judge`, `fuzz`, `schema-change` and
`explain`. `--make` is for the Makefile alone and `lox-rs` leaves it out.

## What is there twice today

| What | In Python | In Rust |
| --- | --- | --- |
| Run the command of the judge, `try` or the profiler | `build.py` finds files and passes flags | `host/`, `profile/` parse the flags and print |
| Read a kept run and check its size | `keep.py`, with the zlib of Python | `host/src/keep/native.rs`, feature `replay` |
| Types of the rows, and the page of a schema | `describe.py`, from imported classes | `schema/` has the same facts in its layout |
| Shape of a schema | `schema.py` reads `kinds.py` again | `schema/src/layout.rs` |
| Examples | `check.py` in the interpreter | `engine/src/example.rs` |
| Usage, help and completion | argparse tables, `completion.py` | `lox-judge`, `lox-try`, `lox-profile`, `lox-schema`, `lox-compile`, each by hand |

The interpreter on examples is a deliberate second opinion. It stays.

## Order

1. **This page.**
2. **The frame and four kinds of work**: `judge` on compiled rules,
   `replay`, `completion`, and the schema with `layout`, `describe` and
   `types`. There is no `lox schema`, so the last three stand for it.
3. **`report` and `explain`** of compiled rules and kept runs, then
   `schema-change` and `find` on compiled rules, which read the same modules.
4. **A prototype that starts Python** for a rule in Python, measured. It
   changes nothing that a person sees.

`check`, `said`, `compile`, `try`, `watch`, `profile`, `fuzz` and `upgrade`
wait for step 4. Until then `lox-rs` names the Python command and exits 2.

## Defaults chosen here

- **The program is `lox-rs`.** The commands that it prints as a next step
  say `lox`, so that both write the same bytes.
- **A folder of compiled rules** has either `schema.toml` with
  `rules/*.wasm`, or `schema.json` with the modules beside it, as
  `lox compile --out` writes it. Measurements lie in `measures/` or beside
  the rules, as for `lox find`. Copy `budgets.toml` along if there is one.
- **A source is never skipped.** If `rules/` has a `.py`, `.rs` or `.ts`,
  `lox-rs judge` refuses with exit 2, even with a module of the same name
  beside it. It cannot tell whether that module is an older build.
- **The measure is the Python `lox`.** A test runs both on the park and on
  kept runs and compares stdout, stderr and the exit code byte for byte.
  What differs is mended, or stands on this page with its reason.
- Logic that both need goes into `host/` and `schema/`. The crate `cli/`
  has the frame and is not published.

## Risks

- **An old module can hide a finding.** `lox compile` leaves the module of
  a rule that no longer builds, or that was deleted, in its output folder
  and exits 1. `lox-rs` sees only the modules. Compile into a new folder
  and stop if that fails.
- **Two commands can drift.** Each new option of `lox` needs a line here
  and a case in the comparison.
- **Wasmtime sets the size.** The judge needs its compiler, so the binary
  is measured in megabytes whatever clap adds.
- **Help and usage errors come from clap** and read differently. Scripts
  should rely on exit codes and on the JSON.
- **Step 4 has the hard part.** The type check, Ruff and the import have to
  run in the interpreter of the project, and most of the waiting is there.
