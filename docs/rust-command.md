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
| `completion SHELL` | | None | |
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
| Completion of names and keys | `completion.py` | `cli/src/complete.rs` |
| Usage and help | argparse tables | `lox-judge`, `lox-try`, `lox-profile`, `lox-schema`, `lox-compile`, each by hand |

The interpreter on examples is a deliberate second opinion. It stays.

## Order

1. **This page.**
2. **The frame and four kinds of work**: `judge` on compiled rules,
   `replay`, `completion`, and the schema with `layout`, `json-schema`,
   `describe` and `types`. There is no `lox schema`, so the last four stand
   for it.
3. **`report` and `explain`** of compiled rules and kept runs, then
   `schema-change` and `find` on compiled rules, which read the same modules.
4. **A cache of compiled modules** in `host/`, for both commands.
5. **Completion** of rule ids, columns and finding keys.
6. **A prototype that starts Python** for a rule in Python, measured. It
   changes nothing that a person sees.

`init`, `check`, `said`, `compile`, `try`, `watch`, `profile`, `shadow`, `fuzz` and
`upgrade` have no Rust part here. `lox-rs` [hands them over](#when-a-rule-is-in-python).

## What works now

All steps are in [`cli/`](../cli), and the cache in `host/`. Build it with `make cli-bin` and give it a
folder of compiled rules.

```bash
uv run --locked lox compile example/playground --out target/built
target/debug/lox-rs judge target/built --map example/data/playground.json --text
```

`judge`, `explain`, `report`, `find` and `schema-change` with all their
options, `replay`, `layout`, `json-schema`, `describe`, `types`,
`completion` and `help`. `report` writes the file and leaves publishing to
`lox`. The rest goes to the Python command.

`judge`, `replay` and the reader of kept runs are the code of `host/` that
the wheel uses. `judging::outcome` takes a `Request` and gives the report and
the exit code before anything is printed, for both. `lox-rs` fills the request
from its own options. Only `lox-judge` and the Python entry have words for it,
which [`host/src/command.rs`](../host/src/command.rs) reads. The page and the row types of a schema are
written from the layout in [`schema/src/rows.rs`](../schema/src/rows.rs).
`explain`, `find` and `schema-change` ask `loxodrome-profile` for the same
facts about a module as Python does. The style of an explanation and the
page, script and marks of a report are the files of the Python package,
taken in when `lox-rs` is built. `make test-command` compares.

The crate is a library, and [`main.rs`](../cli/src/main.rs) gives it what only
a program has. [`run`](../cli/src/lib.rs) takes the words, the environment,
the path of the program, whether stdout is a terminal, and a writer for each
stream, which the caller flushes. So
[`cli/tests/contract.rs`](../cli/tests/contract.rs) calls the command without
a process and without Python: exit codes, the envelope, help, refusals, pages,
the choice of a format, completion, and `judge` and `explain` on one compiled
rule of the park. `make test-fast` runs these too.

```bash
cargo test -q -p loxodrome-cli
```

What `host/` prints itself goes past these writers to the stderr of the
process: advice on a map with `--text`, a refused map in lines, and notes on
paging. The host also reads `LOX_PAGING`, the folder of the cache and the
scratch folder from the environment of the process. Relative paths start at
its working directory.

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
- Completion of commands, options, kinds, columns, profiles and finding keys,
  and pressing Tab in bash and zsh in a real terminal. fish is asked what it
  would offer.
- Every finding and gap of the starter written out by hand, because a fault in
  the host would give the same wrong bytes twice.

[`tests/test_rust_folders.py`](../tests/test_rust_folders.py) makes small
folders at random, with links to nothing, folders named like files, names that
sort in an unusual way and rules that share an id. It also makes command lines
at random and compares how they end. `LOX_FOLDERS=400` runs more of them than
the 24 of each kind in CI.

[`tests/test_rust_left.py`](../tests/test_rust_left.py) puts each pair of 33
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
| Help and usage errors | argparse | clap | They follow from one declaration. In the envelope only `message` differs |
| Completion of `explain` without a run or report nearby | nothing | the ids of the compiled rules, as `post.near/` | A module says its id, so nothing has to be judged first |
| Completion in bash after `:`, `=` or `@` | only `:` in `find` | all three | Bash cuts a word there, and the key of a pair has an `@` |
| Completed words in bash | file names are quoted | all are | Each stays one word for the shell |
| Completion of a damaged kept run | its keys if the JSON can be read | nothing | The digest of the report is checked |
| On Python 3.12.3, an unclear short form after `--help` | refused with exit 2 | accepted | Its argparse does it. Python 3.12.13 and 3.13.18 accept it, and then nothing differs |
| `lox-rs --version` | `lox 0.2.0` | `lox-rs 0.2.0` | So that nobody confuses the two. The envelope is the same |
| `--make` | hidden, builds other languages in the checkout | handed over, or refused with exit 2 | It is for the Makefile, and here is nothing to build |
| A source in `rules/`, or a link to nothing with such a name | compiled, or set aside with exit 1 | handed over, or refused with exit 2 | It needs Python, and without it the answer would lack a rule |
| A Rust or TypeScript source in `rules/` for `judge` | builds it with `--make`, or refuses | handed over, or refused with exit 2, even beside its module | The module can be an older build. `report` takes the module in both |
| `explain --rule FILE.wasm` beside rules in Python | names those that do not load | names all of them in `left_out` | It cannot load any |
| `profile` of a folder with only compiled rules | says that the folder has no rules | says that `lox profile` takes rules in Python | Exit 2 in both. To install `lox` would not help. No name is in the words, as `--share` and `--anonymous` promise |
| `judge` and `report` on a schema with a flat frame | a `set aside` line for each rule in Python, then `target/try/FOLDER/schema.json:` and the refusal | `FOLDER/schema.toml:` or `FOLDER/schema.json:` and the refusal | Python meets it first while it compiles, and then in the layout that it wrote. The sentence and exit 2 are the same |
| `explain` on a schema with a flat frame | exit 3, or 2 with a rule in Python | exit 3 | Python cannot build such a rule, so it does not come to the map. With modules both say `Map refused` |
| A folder with a hyphen in its name | `judge` refuses with exit 2 | judged | Python has to import the sources. `lox` too reads modules there |
| Nobody reads the output, or the disk is full | 120, 1 or 2 | 1 | Python decides by the length of the text and `PYTHONUNBUFFERED`, and 120 is how its interpreter ends. Where the host writes, both give 1, or 2 for a report with `--spill`. No code is 0 |
| Report above 3 MB of data | packed by zlib | packed by miniz | The unpacked data and the rest of the page are the same |
| `report --to` | publishes to a Louvre | handed over, or refused with exit 2 | It needs a client that only the Python extra has |
| A `--report` that is not JSON | the message of the parser | the same with the name of the file | |
| `find` | keeps `.lox-find.json` in the folder | reads each module again | The park takes 0.1 s without it, and a folder of modules can be read-only |
| `find --like RULE.py` | builds the rule | handed over, or refused with exit 2 | It needs the compiler of a Python rule |
| Completion of the options of `check` and the others that are handed over | yes | their names only | Their options are declared in Python |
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
help. With the [cache](#the-cache-of-compiled-modules) the second run is
faster:

| Off → full | `lox` | `lox-rs` |
| --- | ---: | ---: |
| `judge` the park | 1,327 → 885 | 573 → 197 |
| `replay` | 667 → 320 | 753 → 208 |
| `explain` a key of the map | 291 → 165 | 177 → 24 |
| `explain` a key of the kept run | 373 → 130 | 180 → 26 |
| `report` of the kept run | 688 → 311 | 566 → 223 |

These were measured later, on the same machine with more noise.
What is left in `lox-rs` is to start the modules and run their examples.

One press of Tab, measured the same way:

| Offers | `lox` | `lox-rs` |
| --- | ---: | ---: |
| Commands and options | 18 | 2 |
| Columns of the park | 54 | 5 |
| Keys of a kept run | 50 | 3 |
| Rules of a flat build, 40 modules | | 8 |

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

## The cache of compiled modules

`judge`, `replay`, `explain` and `report` of both commands keep the native
code that Wasmtime makes of each module. The code is in
[`host/src/cache.rs`](../host/src/cache.rs). The 40 rules and the
measurements of the park are 41 entries with 1.3 MB.

| | |
| --- | --- |
| Folder | `~/.cache/loxodrome/modules`, or under `XDG_CACHE_HOME`, or `~/Library/Caches/loxodrome/modules` on macOS |
| Another folder | `LOX_MODULE_CACHE=/full/path`. A relative path counts as off, since a project could supply such a folder |
| Off | `LOX_MODULE_CACHE=off` |
| Clear | Delete the folder at any time |
| Size | 64 MiB at most. Then the entries that were not used for longest go |
| Files of yours in it | Neither removed nor counted. An entry is a private file named by 16 hex digits and `.lox` that begins with `LOXCODE1`. Left over from a process that was stopped is a private `<16 hex digits>.<process>-<number>.part` older than an hour |
| Windows | No cache yet. The check of the owner is written for Unix |

**No stale module.** An entry holds the whole WebAssembly module, and that
must equal the module to be judged byte for byte. A digest only names the
file. The key covers the exact version of Wasmtime, the settings of the
engine, the target and the features of the processor. Wasmtime checks the
same again on loading, but compares only the major version. The key also has
the identity of the folder, so entries copied or restored from elsewhere are
foreign. Verdicts are never kept. The examples of each rule run every time.

**No damaged or half-written entry.** An entry is written under another name
and then renamed. It ends in a checksum over all of it, and it is read whole
into memory before the first check. If anything is wrong the module is
compiled as before, and the entry written again. Two processes at once can
only do the same work twice. An error of the cache never reaches a report.
Where a file of that size would end the process, as under `ulimit -f`, no
entry is written.

**What a bad entry could do.** Everything the user can. It is native code
outside of the sandbox that WebAssembly gives a rule, so it could read files
or make a rule pass. The checksum finds accidents, not intent: whoever can
write an entry can also write its checksum. The protection is that nobody
else can write one. The folder must belong to the user, be closed to all
others (`0700`) and be no link, and each entry must be a private file
(`0600`) with one name. Otherwise there is no cache. If you name another
folder, the ones above it should be yours as well. A process that runs as
the same user passes these checks, but it can already change the shell
profile or the rules. So turn the cache off where something less trusted
may write to the cache folder of the user and nowhere else, and do not
restore the folder from a shared CI cache.

Wasmtime has a cache of its own. It keeps a digest in place of the module,
does not look at the owner of its folder, and brings zstd and more along.

## When a rule is in Python

`lox-rs` starts the Python `lox` in its own place, with the same words,
streams and environment, for

- a command that it does not have, and its help,
- `judge`, `explain`, `report`, `find` or `schema-change` on a folder with a
  source that has no module, for `judge` and `report` any source,
- `find --like RULE.py`, `explain --rule RULE.py` and `report --to`.

The process is replaced, so Ctrl-C, exit codes and a terminal work as before
(on Windows it waits for the other one). A test compares each kind byte for
byte.

**Which `lox` it starts.** The one that `LOX_PYTHON` names by its full path, or
else the first `lox` on `PATH`. It never looks into the folder of a project,
since a `lox` that comes with a download would run then. An activated
environment and `uv run` put theirs on `PATH`. Without one the call exits 2 and says what is missing.
**Its version is not compared**, since to ask costs another start of Python.
An older `lox` can answer otherwise than this page says, so install both from
the same release. `lox --version` and `lox-rs --version` tell.

A `lox` on `PATH` can also be a script that starts `lox-rs`. The hand-over sets
`LOX_HANDED_OVER`, and `lox-rs` exits 2 if it would hand over with that set.
The Python `lox` removes it, so a rule or a script that it runs can use
`lox-rs` as before. `lox` up to 0.2.0 leaves it, and there such a `lox-rs`
refuses a rule in Python.

**This runs the rules as Python code**, as `lox` does. `lox-rs` on compiled
rules runs them in the sandbox only. Set `LOX_PYTHON=off` where a folder is
not trusted, and a source in it is refused.

Medians of 15 runs each in turn, 7 for the park, in milliseconds, with a
full cache of modules:

| Command on sources | `lox` | `lox-rs`, then `lox` |
| --- | ---: | ---: |
| `check` the starter | 115 | 114 |
| `said` | 104 | 106 |
| `explain` a key of the starter | 121 | 123 |
| `judge` the starter | 325 | 322 |
| `judge` the park | 730 | 782 |

The way over costs 1 to 4 ms. The rest is noise. In a profile of the last
row, which slows Python down to 890 ms, importing and reading the 40 rules
takes 330 ms, the type check with Ruff 180 ms, the host 190 ms and the search
for built modules 70 ms. So a warm interpreter or a faster way over would
gain little. Knowing from the content that nothing changed would save all
but the host, and the next section has a file for that.

## When a compiled folder is older than its sources

`lox-rs` cannot tell today. A module names its source files but not their
content, and the key that `lox` keeps in `target/try/*.cache` needs the
declaration as Python evaluates it. Dates prove nothing after a copy or a
checkout. What it does notice is another schema, by its digest, and a source
in `rules/`, which it refuses.

The proposal is a file `build.json` from `lox compile --out`, written last:

- for each source in `rules/` the digests of all files that the compiler
  read for it, which `compiler_sources` already lists, and of its settings,
- the digest of the module, or why there is none,
- the digests of the schema, the measurements and the compiler.

Then `lox-rs` can always say that a module is missing, was replaced or did
not build, which today is the way in which an old module hides a finding.
Where the sources are at hand, such as in CI, `--sources FOLDER` could
compare them without Python and refuse if one differs, is new or is gone.
With the same file `lox-rs judge` on sources could skip Python while nothing
has changed: about 200 ms in place of 730 for the park.
On a machine without the sources it can only show which commit or date the
build names. This needs a change to `lox compile` in the Python package, so
nothing of it is built here.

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
  `lox-rs judge` leaves the folder to `lox`, or refuses with exit 2, even with
  a module of the same name beside it. It cannot tell whether that module is an older build. `report`,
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
- **Starting Python widens what `lox-rs` runs.** A folder with a `.py` in
  `rules/` then runs code of its author. `LOX_PYTHON=off` keeps it out.
- **The type check, Ruff and the import stay in Python**, and with them most
  of the waiting for a rule in Python.
