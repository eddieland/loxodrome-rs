# Which rules does a schema change touch?

Run `lox schema-change OLD NEW` before merging. Give a folder with `schema.toml`
or a TOML file for either side. A file for OLD checks data alone. The command
reads only the schema from NEW. It needs no map.

For each rule in OLD, read the reason and the line in NEW, or in OLD for a deletion.
**FITS** means no change to the reads found. **LOOK AT IT** calls for judgement.
**BUILD AGAIN CANNOT HELP** takes priority when a read, setting or example needs
an edit. Check the data lines even when every rule fits. They describe what could
happen to old rows. A missing required count blocks that read. A missing required
drawing rejects the row.

The wheel reads compiled Python, Rust and TypeScript rules in `OLD/rules/*.wasm`.
Keep the original schema, helper files and `measures/*.wasm` with the build.
For source, run where imports begin. Only use trusted OLD sources. The command
builds a private copy. It takes one rule per filename stem, preferring a module,
then Python, Rust and TypeScript with matching `.toml` settings. The wheel builds
Python. Use a [checkout](../CONTRIBUTING.md) for the other compilers.

A rule that nobody looked at could be the one that the change breaks. So the
command stops with exit 2 and names every source or module in `rules/` that it
did not take: a link to nothing, a source that nobody compiled, a helper without
a rule or a module without an id. It reads the list first, so this takes no build.
Build or correct what is a rule and move the rest out of `rules/`.

A module answers for the source in Python with the same name. The command stops
only if it can read the id in that source and it is another one. An id that it
cannot read, such as a computed one, is no reason. The answer then ends with a
warning that names the source, and the exit code stays the same. Look whether the
module is an old build of a rule with a new name.

The check follows compiled reads, links, searches, default pins and settings on
both ends of a link. This includes reads by helpers called through a function
table in a measurement module. It checks declared meanings even when the digest
matches. Computed Rust slots and search targets can give conservative warnings.
It cannot prove the new examples pass or check external profiles. Every release
still builds all rules together. Hosts still require the exact layout digest.

Use `--json` for `rules` with `id`, `status` and `reasons`, then `data` with an
`action` per line and one `limitations` message. With a warning about ids,
`unread_ids` has the `files` and the reason in `why`. Exit 2 means a setup or usage
error. Exit 1 means an edit, a new requirement on existing rows or a refusal.
Exit 0 includes advice. Review it before merging.

## GitHub Actions

In a pull request job with uv installed and `actions/checkout` using
`fetch-depth: 0`, save the proposal and build the trusted base in a separate step.

```yaml
- name: Check the proposed playground schema
  env:
    BASE: ${{ github.event.pull_request.base.sha }}
  run: |
    git show HEAD:example/playground/schema.toml > "$RUNNER_TEMP/new.toml"
    git worktree add --detach "$RUNNER_TEMP/base" "$BASE"
    cd "$RUNNER_TEMP/base"
    uv run --locked lox schema-change example/playground "$RUNNER_TEMP/new.toml"
```

## Ten changes in the park

[The test](../tests/test_schema_change.py) makes one change at a time with one
rule from the playground or park. Run `uv run pytest -q tests/test_schema_change.py`
after `make measures`. The last line is common to all ten runs.

```text
1. Add optional paint
FITS  swing.room  NEW:8  Nothing it reads changed.
Data
  NEW:25  May omit swing.paint (text).

2. Rename seats
BUILD AGAIN CANNOT HELP  swing.room  OLD:16  swing.seats is gone. Check whether to write swing.seat_count instead.
Data
  NEW:16  May omit swing.seat_count (whole number).
  OLD:16  Stop giving swing.seats. Rows with it are refused.

3. Add a choice
LOOK AT IT  swing.room  NEW:21  swing.age_group now allows 'teens'. Check the default case and limits.
No loader changes.

4. Remove a choice
BUILD AGAIN CANNOT HELP  swing.room  NEW:21  swing.age_group lost 'toddlers'. Update cases, exceptions and examples that name it.
Data
  NEW:21  Rows with swing.age_group = 'toddlers' are refused.

5. Survey the beam
BUILD AGAIN CANNOT HELP  swing.room  NEW:12  swing.geometry changed from line to line_maybe_z. Handle an unmeasured height at each vertex.
Data
  NEW:12  Give a height or null in mm at each swing.geometry vertex. Pairs give a height finding.

6. Record heights in micrometers
LOOK AT IT  chute.ends  NEW:100  chute.geometry unit changed from mm to um.
Data
  NEW:100  Multiply chute.geometry heights by 1000 (mm to um).

7. Split Slide in two
LOOK AT IT  post.clear  NEW:260  frame now includes long_slide. Check whether the rule applies.
   NEW:256  frame now includes short_slide. Check whether the rule applies.
   OLD:58  frame no longer includes slide. Check the rule's scope.
Data
  OLD:58  Maps with the slide table are refused. Move rows to long_slide, short_slide.
  NEW:259  Supply long_slide as [] if known empty.
  NEW:255  Supply short_slide as [] if known empty.

8. Link to several pits
BUILD AGAIN CANNOT HELP  chute.ends  NEW:110  chute.into now takes several ids. Loop over chute.into and handle an empty list.
Data
  NEW:110  Give a list for chute.into. A single id still works.

9. Require the seat count
LOOK AT IT  swing.room  NEW:18  swing.seats is now required.
Data
  NEW:18  Give swing.seats (whole number). Missing counts give schema.required.

10. Edit an about
LOOK AT IT  swing.room  NEW:18  swing.seats about changed from 'How many seats hang from the beam.' to 'How many seats are usable.'
No loader changes.

Cannot see new meanings in unchanged words, external profiles or every computed read. Rebuild and test every rule.
```
