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
is killed, the supervisor stops the group. A forced kill can leave files
in the temporary directory.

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
directories on Linux. Closing the watch removes them. When a rule needs
the ordinary build, the watcher prints the reason on standard error.

* **Python** keeps a compiler process with no project imports. For a rule
  with a literal declaration, examples and imports from the rule library
  and generated kinds, it copies the inputs and hashes their names and
  contents. The last successful Wasm can serve an unchanged build.
  A changed input gets a new child process. Helpers, executable module
  code, ambiguous package lookups and custom import paths get a full
  build with a new interpreter and an empty bytecode directory.
* **TypeScript** starts the checker and declaration process together.
  Each save gets a new project and runs the declaration again. Imports
  can run arbitrary code. Without installed packages the private build
  runs `npm ci` each time. Both cases read the checkout's configuration.
* **Rust** can keep one private Cargo target for a stock locked crate.
  Watch generates kinds with the installed schema compiler and supplies
  Cargo with verified packages offline. A body edit rebuilds both the
  native declaration and the Wasm guest, including on edits to nested
  Rust sources. Only the native compilation is incremental. Its library
  must report the same files and checksums as the full guest compilation.
  Changes to the schema, native entry point or file list replace the target.
  An unchanged crate can keep both binaries. Watch runs the native
  declaration and finishes the Wasm with current settings on every save.
  Both live watch and `--once` use the workspace `rule` profile for the
  guest, with fat link-time optimization, one code generation unit and
  overflow checks. As in `judge`, the finished module omits line tables.
  A changed SDK, custom build script or unverified input can require
  the full checkout build on every save.

A Python or TypeScript helper can read data beside its source or in
another project folder. For example, a park helper might read
`version.txt` with `Path(__file__).with_name("version.txt").read_text()`,
`importlib.resources` or `readFileSync(new URL("version.txt", import.meta.url))`.
The private build copies data on demand. A failed copy stops the build
even if the helper catches the error. A genuinely absent optional file
can still select a default. Python refuses relative reads above the
checkout. Use an absolute path for an external file.

On Linux the watcher listens for writes and renames in the checkout and
Python search paths, including new packages and link targets. The Python
worker reports file reads and path checks, TypeScript reports checker lookups
and declaration reads, and Cargo lists local dependencies. A newly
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

The watcher compares the new Wasm, schema, measurement modules and budget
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

For at least 8,192 subjects, a full run of an independent rule with its
original settings can use up to four Wasm instances on one shared map.
The host joins consecutive batches in subject order and checks their
combined fuel. Memory growth, a stop or a doubtful fuel total requires
a fresh serial judgement. `--once` runs a full check.

See [current save timings](../bench/isolated-save.md), the
[original breakdown](../bench/instant.md) and the
[second-night experiment](../bench/full-size.md#second-night).
