# Watch one rule

```sh
lox watch tests/park/rules/post_clear.py --map tests/park/results.json
lox explain 'post.clear/P' tests/park --map tests/park/results.json
```

Run `lox watch RULE [FOLDER]` on trusted code. Give a file under `rules/` or its
filename and folder. Rust and TypeScript need a checkout. Map selection and
`--profile FILE` work as in `judge`. Use the same files for [explain](explain.md).

The first answer lists the examples and keys. Save to see changes. A moved
finding keeps its key. Gone needn't mean fixed. Check gaps and stopped rules.
Failing examples set the rule aside. A build error or refused map keeps the last
comparison. A repair that restores the same answers says the rule is
running again. During a long Rust build the terminal reports elapsed
seconds on standard error.

Ctrl-C removes the private build. Closing the terminal or the reader of
standard output also stops the watch. A separate process supervises each
compiler group, including Cargo and its children. If the watcher itself
is killed, the supervisor stops the group. QUIT also cleans up. After a forced
kill, the next watch using the same temporary directory removes private
folders marked by a dead watch.
It skips running watches and unmarked folders from older versions.

Rust watch builds use the same module as `judge`. Python and TypeScript
include line information, so their module digests in `builds` can differ
from those of `judge` even with the same source digest.
To compare two maps, judge both with the same build.
Keep the report from that build for [explain](explain.md).

`--once --json` compares with the last successful run for this rule, map and profile
in `target/watch/`. Automatic map selection keeps its own history even if
a different file becomes first in `data/`. Read `build`, `examples` (empty
lists pass), `judge` and `diff`.
A `missing_table` change names a table in `key` and lists the affected rule ids in `before` or `after`.
`calls` counts rule calls on the map. Without `--once`, JSON is one line per answer.

On every save the watcher resolves the rule path and the default map
again. As in `--once`, supplied measurement Wasm is an input. Rebuild it
after editing measurement sources. The following shortcuts use private
directories on Linux. When a rule needs a full build, watch says why once
on standard error. Each observed change anywhere in the pack then runs
a fresh build, examples, map load and judgement. Only the last good
report survives for the diff.

* **Python** keeps a compiler process with no project imports. For a rule
  with a literal declaration, examples and imports from the rule library
  and generated kinds, it copies the inputs and hashes their names and
  contents. The last successful Wasm can serve an unchanged build.
  A changed input gets a new child process. Both paths run the same
  strict mypy and Ruff checks as `judge`. Ruff edits a private copy.
  The type checker starts with the installed library alone. Helpers,
  executable declarations, type overrides and ambiguous imports get a
  full build. Full Python builds, including `--once`, can generate
  `kinds.py` in the project with the same protection for local edits as
  `judge`. A helper listing its own directory sees that file.
* **TypeScript** starts the checker and declaration process together.
  Each save gets a new project and runs the declaration again. Imports
  can run arbitrary code. Without installed packages the private build
  runs `npm ci` each time. Both cases read the checkout's configuration.
* **Rust** can keep one private Cargo target for a stock locked crate.
  Watch keeps the ordinary kinds generator and supplies
  Cargo with verified packages offline. A body edit rebuilds both the
  native declaration and the Wasm guest, including on edits to nested
  Rust sources. Only the native compilation is incremental. Its library
  must report the same files and checksums as the full guest compilation.
  Changes to the schema, native entry point or file list replace the target.
  An unchanged crate can keep both binaries. Watch runs the native
  declaration and finishes the Wasm with current settings on every save.
  Live watch and `--once` use the ordinary `cargo build --lib` command
  and workspace `rule` profile. That builds both library types. The
  finished module omits line tables, as in `judge`.
  A changed SDK, custom build script or unverified input can require
  the full checkout build on every save.

A helper that scans a directory must see its actual entries, including
links. Python imports run in the original project. Node resolves relative
imports from the real file and executes the checked source. A park helper
can read `version.txt` with `Path(__file__).with_name("version.txt")`,
`importlib.resources` or `new URL("version.txt", import.meta.url)`.
Run only trusted sources. Declarations execute with your permissions.

On Linux the watcher listens for writes and renames in the checkout and
Python search paths, including new packages and link targets. The Python
worker reports file reads and path checks, TypeScript reports checker lookups
and declaration reads, and Cargo lists local dependencies. Explicit
directory listings can also wake the watch outside the pack. A newly
discovered external input can require another build. The watcher waits
for a quiet interval and drops a reply superseded by an observed save.
If filesystem notifications are unavailable it compares file contents,
which can be much slower and cannot detect a rewrite of identical bytes.

Keep inputs in the project where possible. Unrelated edits in the same
tree can also trigger builds. Keep logs elsewhere. Arbitrary build scripts,
native imports, external processes and network filesystems can have effects
the watcher cannot observe. Save the rule again after changes outside the
observed tree. Restart after changing the installed engine or environment.
File times never select a previous build.

For eligible rules watch compares the new Wasm, schema, measurement modules and budget
before reusing a guest. It rereads the map before reusing its index.
A limit edit can reuse the open map and saved readings. The new settings
must give the same declaration as a fresh build, including the choice
between rounded and exact comparisons.

## When a map changes

Save the complete JSON map as before. Watch can apply a small set of row
replacements to the open map. It compares both snapshots, rebuilds links
and the spatial index, and checks only the calls that may have changed.
Those include readers of the old row and searches that a new neighbour
could enter. A miss is a dependency too.

An addition, removal, reordered id, coverage change or uncertain input can
require a full load. Watch also reloads periodically to release old geometry.
A changed rule body still runs on every subject. Rust and custom measurement
modules can carry state between calls, so watch reuses the map but asks
those modules again.

Time 11 edits to the same park rule in all three languages with
`.venv/bin/python -m bench.instant --turns 11` after `make types measures`.
It reports building, judging and the full wait for the terminal separately.
