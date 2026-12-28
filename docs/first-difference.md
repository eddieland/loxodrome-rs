# Where two judgements parted

Pick a complete key from a finding, gap or recorded pass. Keep its partner,
station and suffix. Record it once on each side of the edit. A recording
contains the **whole** map, both compiled modules, settings, source files
and private evidence. Treat it like the inputs.

## Try a busier day in the park

From a checkout with the [build tools](../CONTRIBUTING.md#build-and-test),
run these commands. Use a fresh output directory.

```sh
mkdir -p target/room
uv run --locked lox record 'post.room/P@C' tests/park/rules/post_room.py \
  --map tests/park/results.json --out target/room/quiet.loxdec
uv run --locked lox record 'post.room/P@C' tests/park/rules/post_room.py \
  --map tests/park/results.json --profile tests/park/room.toml --out target/room/busy.loxdec
uv run --locked lox difference target/room/quiet.loxdec target/room/busy.loxdec \
  --html target/room/change.html --maps target/room/small
```

The distance from P to C is 1658.614 mm. Both judgements round it to
1659 mm. Read the old minimum from the schema and the new 1800 mm minimum
from line 3 of the profile. Check why the setting was changed before
moving P. C also needs Q. Removing that post would create a broken link.

Open `target/room/change.html` offline. The two marks show the deciding
lines. Use ← and →, or the buttons, to walk through the reads, tests and
return. **Deciding step** jumps back. The scales share endpoints and zoom
to the readings and limits. The map uses the judge's local frame. Expand
the rows or source files for the full text. The page contains the saved
listings and reduced maps. It makes no network requests.

For TypeScript or Rust use `post_room.ts` or `post_room.rs` in both commands.
Install the TypeScript dependencies with `npm ci` or use the registered
Rust crate in a checkout. Use `--make` to rebuild custom measurements.
Only record trusted projects. Building runs code. To compare a change
to a rule, record the first revision, edit the rule and its examples,
then record the second revision with the same key, map and profile.
For a map edit change just `--map`. Use a distinct output name each time.

## What the two files prove

The compare command needs only the two recordings and the matching
installed package. It never opens a path named inside either file or
imports a saved source. The digest covers accidental damage. It cannot
authenticate a recording supplied by somebody else.

- The judge runs the ordinary module and checks the answers again using
  a separate build with line information. The private copy records
  executed WebAssembly operations. The engine still chooses the
  applicable settings and decides the verdict. A later stop invalidates
  an earlier apparent answer. Recording costs extra time, memory and fuel.
- Each side must replay. A difference requires a changed outcome for the
  key, including repeated occurrences and the reason for a gap. A changed
  reading that still passes is quiet. An empty return is distinct from
  a pass. Reordering rows, changing spelling or moving a line cannot by
  itself change an outcome.
- The comparison pairs reads by operation, subject, property, partner,
  index and place where possible. It checks the limit that flipped,
  including its sense, precision, selector and both band edges. For
  competing map edits it exchanges each changed field in both directions
  and runs the compiled rule again. If both heights and plan positions
  of a line change, it also tries them separately. It can isolate up to 16 changed
  fields. This is evidence for one observed path. It cannot establish
  every causal dependency in arbitrary code.
- The reducer removes row IDs together on both sides. It preserves the
  key, both outcomes, readings, settings, deciding operation and its
  place, and rejects new schema problems. It retains the original units,
  coverage and distinction between absent and empty tables. It tries
  smaller subsets first, then deletion, up to 128 candidate pairs.
  Only `minimum` establishes the fewest IDs under these constraints.
  `minimal` alone means no single retained optional ID could be dropped.
  Neither flag promises a shortest drawing or a fix to the map.

**Cannot tell** means no reliable line could be shown. Check the full
key, engine, schema, rule ID and version, budget, measurement modules and
trial status. Change only one of map, profile or compiled module at a time.
Ambiguous repeats, indirect declarations, missing positions, incompatible
selectors and interrupted runs can also prevent an answer. An ordinary
[report](results.md) or [kept judgement](keep.md) lacks the paired build
and captured sources. Record the original revisions again if available.

## For an agent

```sh
uv run --locked lox difference target/room/quiet.loxdec target/room/busy.loxdec \
  --json > target/room/change.json
```

Check `status` before using `steps[first]`. Both `same` and `different`
exit 0. `cannot tell` exits 2 with a reason. On a difference, `before`
and `after` include the reduced map, sources, status, summary, selected
occurrence and ordered WebAssembly events. `steps` is the shorter paired
view. An absent side of a step is null. A `code` location uses a saved
file name and one-based line. Never infer a missing location from its
neighbours. `--maps` writes `before.json` and `after.json` on a difference
only. Add `--json` to `record` for the original evidence before shrinking. Its `comparisons` array gives
the engine comparisons per occurrence, with precision, setting and return.

See the [recording format](../contract.md#decision-recordings) and
[twenty park edits](../bench/decisions.md).
