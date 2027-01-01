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
| `json-schema FOLDER` | | None | |
| `describe FOLDER` | | None | Today it imports the generated `kinds.py` |
| `types FOLDER` | | None | As `describe` |
| `report [FOLDER or RUN.lox]` | `--map` `--profile` `--report` `--record-passes` `--record-skips` `--time` `--out` `--to` `--address` `--title` `--artifact` `--allow-http` `--dry-run` | None on `rules/*.wasm` and kept runs | Rule. Publishing also needs the `louvre` extra |
| `explain KEY [FOLDER or RUN.lox]` | `--map` `--profile` `--rule` `--report` `--html` | None on `.wasm` and kept runs | Rule, built with answer locations |
| `find [FOLDER] [TERM…]` | `--any` `--without` `--only` `--words` `--measurements` `--like` `--unused` | None on compiled rules | Rule. Python signatures come from the installed library |
| `shadow ACTIVE CANDIDATE` | `--map` `--html` | Rule | Each side builds its sources in an interpreter of its own |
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
   `replay`, `completion`, and the schema with `layout`, `json-schema`,
   `describe` and `types`. There is no `lox schema`, so the last four stand
   for it.
3. **`report` and `explain`** of compiled rules and kept runs, then
   `schema-change` and `find` on compiled rules, which read the same modules.
4. **A prototype that starts Python** for a rule in Python, measured. It
   changes nothing that a person sees.

`check`, `said`, `compile`, `try`, `watch`, `profile`, `fuzz` and `upgrade`
wait for step 4. Until then `lox-rs` names the Python command and exits 2.

## What works now

Steps 2 and 3 are in [`cli/`](../cli). Build it with `make cli-bin` and give it a
folder of compiled rules.

```bash
uv run --locked lox compile example/playground --out target/built
target/debug/lox-rs judge target/built --map example/data/playground.json --text
```

`judge`, `explain`, `report`, `find` and `schema-change` with all their
options, `replay`, `layout`, `json-schema`, `describe`, `types`,
`completion` and `help`. `report` writes the file and leaves publishing to
`lox`. The rest names the Python command.

`judge`, `replay` and the reader of kept runs are the code of `host/` that
the wheel uses. `judging::outcome` gives the report and the exit code before
anything is printed, for both. The page and the row types of a schema are
written from the layout in [`schema/src/rows.rs`](../schema/src/rows.rs).
`explain`, `find` and `schema-change` ask `loxodrome-profile` for the same
facts about a module as Python does. The style of an explanation and the
page, script and marks of a report are the files of the Python package,
taken in when `lox-rs` is built. `make test-command` compares.

## The same, byte for byte

[`tests/test_rust_command.py`](../tests/test_rust_command.py) runs both
commands in folders of the same name and compares stdout, stderr and the
exit code.

- All Python rules of the park on each of its maps, and the report of one map
  as lines, `--text`, `--json` and `--record-passes`.
- Findings, gaps, stopped rules, rules on trial, refused maps, profiles,
  budgets, packed maps, `--jobs`, `--spill`, `--keep` and the errors of missing and
  broken files.
- The envelope of `--json` with its problems, pages and next step, and the
  choice of a format from flags, `LOX_OUTPUT` and a harness.
- `LOX_PAGING=always` with its note where the map stays in memory.
- `replay` on runs that either command kept, on the runs of 0.1.0 in `tests/`
  and on damaged files.
- Slopes, areas and heights in [`tests/test_rust_units.py`](../tests/test_rust_units.py),
  on every map of the park, and `schema-change` to other units of a slope.
- `layout`, `json-schema`, `describe` and `types` on six schemas.
- A flat frame, which nothing opens yet, in `judge`, `replay`, `json-schema`,
  `describe`, `types`, `explain`, `find`, `report` and `schema-change`, and in a kept run.
- Rules of module format 4 in [`tests/test_rust_verdicts.py`](../tests/test_rust_verdicts.py),
  which pass, fail with a reason or skip without a number, judge pairs and
  round to a step, with `--record-skips` in the report, its pages and `replay`.
  Also `explain`, `report`, `find` and `schema-change` on them, and the page of
  a kept run or a saved report that recorded skips or did not.
- Every finding and gap of the starter written out by hand, because a fault in
  the host would give the same wrong bytes twice.

[`tests/test_rust_folders.py`](../tests/test_rust_folders.py) makes small
folders at random, with links to nothing, folders named like files, names that
sort in an unusual way and rules that share an id. It also makes command lines
at random and compares how they end. `LOX_FOLDERS=400` runs more of them than
the 24 of each kind in CI.

[`tests/test_rust_left.py`](../tests/test_rust_left.py) puts each pair of 31
kinds of entries into a folder, such as a source without its module, an old
module and a link to nothing. For `judge`, `report`, `find` and `explain` in
both programs it asks one question: is every file either judged or named, and
no other one? What was judged it reads from the digests and the files in the
answer. CI takes every ninth of the 496 folders, and `LOX_FOLDERS_SHARE=1` all
of them. It also writes one id in every way that Python can, since both
programs ask the compiler which rule a source beside a module is.

[`tests/test_exit_codes.py`](../tests/test_exit_codes.py) holds the exit codes
of `lox` to [the table of those that changed](command.md#changed-since-020).

`lox` accepts modules in `rules/` for the four commands below, so both run
in the same compiled park.

- `explain` with one key of each rule and part of a report, from the map and
  from kept runs, as text, `--json`, the envelope and `--html`, with
  profiles, saved reports, refused maps and unknown keys.
- `report` as bytes of the page, for maps and kept runs.
- `schema-change` with 38 edits of the park schema and between schemas
  that have nothing in common.
- Rules about pairs, written with `pairs`, with `once_per_pair` and as a loop,
  with all of the commands above.
- `find` with every kind of term, `--words`, `--like`, `--unused` and
  `--measurements`, as text, JSON and pages of the envelope.

A longer sweep on 30 December 2026 compared 705 explanations, 285 schema
changes and 1,398 searches on four compiled folders and one flat build.
None differed.

## What differs, and why

The test removes the first three before it compares. For usage errors it
checks the exit code, the stream and all of the envelope except `message`.
Where the exit code differs, the row says so and a test holds both codes. In
every other case the Python code is right.

| What | Python | Rust | Why |
| --- | --- | --- | --- |
| A line on stderr | "Ruff may rewrite …" | nothing | Nothing is rewritten |
| `source` in `builds` | Digest of the rule file | left out | A module does not carry it. `lox report FOLDER --report run.json` refuses such a report with the sources, as another build, and takes it with a folder that has `schema.toml` and the modules in `rules/`. The folder from `lox compile --out` has `schema.json` instead, so there only `lox-rs report` works |
| Path of a module in `stopped` | `target/try/FOLDER/x.wasm`, or `FOLDER/rules/x.py` for two rules with one id | `FOLDER/rules/x.wasm` | It is judged where it lies |
| Help, usage errors, completion scripts | argparse and `completion.py` | clap | They follow from one declaration. In the envelope only `message` differs |
| Completion of rule ids, columns and finding keys | yes | no | The script is static. It needs a helper that reads modules and reports |
| On Python 3.12.3, an unclear short form after `--help` | refused with exit 2 | accepted | Its argparse does it. Python 3.12.13 and 3.13.18 accept it, and then nothing differs |
| `lox-rs --version` | `lox 0.2.0` | `lox-rs 0.2.0` | So that nobody confuses the two. The envelope is the same |
| `--make` | hidden, builds other languages in the checkout | refused with exit 2 | It is for the Makefile, and here is nothing to build |
| A source in `rules/`, or a link to nothing with such a name | compiled, or set aside with exit 1 | refused with exit 2 | It needs Python, and without it the answer would lack a rule |
| A Rust or TypeScript source in `rules/` for `judge` | builds it with `--make`, or refuses | refused with exit 2, even beside its module | The module can be an older build. `report` takes the module in both |
| `explain --rule FILE.wasm` beside rules in Python | names those that do not load | names all of them in `left_out` | It cannot load any |
| `judge` and `report` on a schema with a flat frame | a `set aside` line for each rule in Python, then `target/try/FOLDER/schema.json:` and the refusal | `FOLDER/schema.toml:` or `FOLDER/schema.json:` and the refusal | Python meets it first while it compiles, and then in the layout that it wrote. The sentence and exit 2 are the same |
| `explain` on a schema with a flat frame | exit 3, or 2 with a rule in Python | exit 3 | Python cannot build such a rule, so it does not come to the map. With modules both say `Map refused` |
| A folder with a hyphen in its name | `judge` refuses with exit 2 | judged | Python has to import the sources. `lox` too reads modules there |
| Nobody reads the output, or the disk is full | 120, 1 or 2 | 1 | Python decides by the length of the text and `PYTHONUNBUFFERED`, and 120 is how its interpreter ends. Where the host writes, both give 1, or 2 for a report with `--spill`. No code is 0 |
| Report above 3 MB of data | packed by zlib | packed by miniz | The unpacked data and the rest of the page are the same |
| `report --to` | publishes to a Louvre | refused with exit 2 | It needs a client that only the Python extra has |
| A `--report` that is not JSON | the message of the parser | the same with the name of the file | |
| `find` | keeps `.lox-find.json` in the folder | reads each module again | The park takes 0.1 s without it, and a folder of modules can be read-only |
| `find --like RULE.py` | builds the rule | refused with exit 2 | It needs the compiler of a Python rule |
| Short forms of options | `--js` for `--json`, except in `find` | the same | |
| Bytes of a kept run | zlib | miniz | The manifest and the inflated parts have the same form. Without a source digest the settings differ too. Each command replays the runs of the other |
| `describe` and `types` | refuse if someone edited `kinds.py`, and write it if it is missing | neither | They read the schema alone |
| A folder outside the working directory | refused | judged | Python has to import from there |
| A manifest, or a map for `--keep`, that is not UTF-8 | the words of the decoder | "Invalid kept run manifest." or the name of the map | Exit 2 in both |
| `--keep` into a folder that is not there | names a random file | names the run | Exit 2 in both |
| Ctrl-C | exit 130, with an envelope under `--json` | ended by the signal | A shell reports 130 for it too |
| An argument that is not UTF-8 | used as it is | refused with exit 2 | The host takes text |

## Start and size

Medians on 30 December 2026 in a Linux container with four virtual cores of
an Intel Xeon at 2.1 GHz and 15 GiB, Python 3.13 and release builds. 15 runs
each for the first three rows, 9 for `judge` and `replay` and 7 for the
others, after one to warm up. In milliseconds.

| Command | `lox` | `lox-rs` |
| --- | ---: | ---: |
| `--help` | 109 | 2 |
| `help judge` | 100 | 2 |
| `layout tests/park` | 99 | 5 |
| `judge` the starter, one rule | 327 | 7 |
| `judge` the park, 40 rules on `three.json` | 1,015 | 530 |
| The same with `--jobs 4` | 984 | 531 |
| `replay` of that run | 623 | 528 |
| `explain` a key of that map | 348 | 181 |
| `explain` the key of a kept run | 297 | 174 |
| `report` of that map | 747 | 640 |
| `report` of a kept run | 677 | 575 |
| `schema-change` of the park with itself | 211 | 65 |
| `find Swing` | 130 | 98 |
| `find --words crosses` | 172 | 119 |

Both sides of the last seven rows read the same modules, so the difference
is the start of Python. `find` in Python has its cache there.

`lox judge` type checks, formats and imports the sources each time, with a
warm cache of mypy here, and reuses the modules that it built. Nearly all of
the 530 ms is the setup in the host: Wasmtime compiles 40 modules and each
rule runs its examples. The map itself takes 4 ms, so more workers do not
help. A cache of compiled modules or a parallel setup would help both
commands, and belongs in `host/`.

| Build | Size | With gzip |
| --- | ---: | ---: |
| `--release` | 26.8 MB | |
| `--release`, stripped | 20.0 MB | 7.2 MB |
| `--profile small` | 15.7 MB | 6.1 MB |
| `lox-judge --release`, stripped, for comparison | 15.6 MB | |

Before `explain`, `report`, `find` and `schema-change` the three were 23.1,
17.2 and 13.6 MB. They bring `loxodrome-profile` along. clap, completion and the frame are 1.6 MB, and the host
with Wasmtime is the rest. The native part of the wheel is 30.1 MB here. clap
has only the features `std`, `help`, `usage`, `error-context` and
`suggestions`.

## Defaults chosen here

- **The program is `lox-rs`.** The commands that it prints as a next step
  say `lox`, so that both write the same bytes.
- **A folder of compiled rules** has either `schema.toml` with
  `rules/*.wasm`, or `schema.json` with the modules beside it, as
  `lox compile --out` writes it. Measurements lie in `measures/` or beside
  the rules, as for `lox find`. Copy `budgets.toml` along if there is one.
- **One function lists every folder**, in the order of the names. Rules sort
  by name without the ending, as in `lox`. A link to nothing counts as a file.
  `judge`, `report` and `schema-change` stop at it, because the rest alone could
  look like a pass or a safe change. `explain` goes on and names it. So does
  `find`, unless it is a module, which it would have to search, or a `.py`, which
  needs Python. A folder that cannot be read is an error, and not an empty one.
- **Two rules with one id are both set aside**, even if one is on trial, and
  the run cannot be kept. The host alone would judge the first. `report` does
  the same, and `explain` refuses such an id and names the files. Until 0.2.0
  both took the first one in `lox` as well, which could say Pass for a rule
  that judge does not run.
- **`explain` counts the rules that judge takes**, in both programs. A module
  in `rules/` speaks for the Rust or TypeScript source beside it. Any other in
  a folder with sources is left over and does not count, so its key is that of
  an unknown rule. Name such a module with `--rule`. `lox report` still
  judges one that has an id of its own.
- **An answer names every file that it says nothing about.** A command lists
  `rules/` once, in [`files.py`](../loxodrome/src/loxodrome/rules/files.py) or
  [`files.rs`](../cli/src/files.rs), takes its rules from that list and hands
  back the files that its answer comes from. The same list then gives all the
  others, but for [a few that it can account for](explain.md#left-out). It goes
  by the file and never by the id, because another file can have the same id.
  Keys of the schema and kept runs read no `rules/`, so they have no list.
- **Measurements for one rule lie in `measures/`.** `explain` in both programs
  ignores those in `rules/` beside `schema.toml`. `report` takes them.
- **`report --out` replaces no input**, such as `schema.toml`, `budgets.toml`
  or a rule. Until 0.2.0 `lox` protected fewer files and would overwrite the
  schema.
- **A source is never skipped.** If `rules/` has a `.py`, `.rs` or `.ts`,
  `lox-rs judge` refuses with exit 2, even with a module of the same name
  beside it. It cannot tell whether that module is an older build. `report`,
  `find` and `schema-change` take the module, as `lox` does. They refuse a
  rule that has none, and `report` also every `.py`.
- **What `find` says about the Python library** is a table in
  [`library.json`](../cli/src/find/library.json), which
  [`library.py`](../cli/library.py) writes from the installed package. A
  test fails when the two differ.
- **The comparison runs in the CI job `surveys`.** That job builds the host
  in debug anyway, and it is shorter than three others. The Python job
  builds no `lox-rs`.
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
- **Wasmtime sets the size.** The judge needs its compiler. See the sizes
  above.
- **Help and usage errors come from clap** and read differently. Scripts
  should rely on exit codes and on the JSON.
- **Step 4 has the hard part.** The type check, Ruff and the import have to
  run in the interpreter of the project, and most of the waiting is there.
