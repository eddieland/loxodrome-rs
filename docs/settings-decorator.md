# Keep settings in a file

For a new Python rule, start with the [decorator](tree-example.md).
Keep a separate file when several languages share a rule, or when a
reviewer needs to read or change a limit without editing Python.
Existing files work as they are, without a warning or an end date.

For example, the park's [tether rule](../tests/park/rules/post_tether.py)
names the limit and chooses how to compare it.

```python
@rule("post.tether", version=1, each=Frame.posts, limit=AtMost("max_tether_mm", Length, exact=True))
```

Python, Rust and TypeScript all use [post_tether.toml](../tests/park/rules/post_tether.toml)
beside their sources.

```toml
severity = "error"
max_tether_mm = 1500
range = [1000, 2000]
why = "The tether must reach the post"
```

For Python alone, the same rule can say

```python
@rule(
    "post.tether",
    version=1,
    each=Frame.posts,
    severity="error",
    limit=AtMost(
        "max_tether_mm", Length, exact=True, value=1500, range=(1000, 2000), why="The tether must reach the post"
    ),
)
```

Keep all defaults in one place. Even an empty file alongside decorator
settings is refused, so an edit can never silently lose to another source.
Write literal arguments or use a local uppercase constant assigned a literal
once above the rule. Imported or computed settings are refused so the loader
can read them without running Python. See [exceptions and extra numbers](numbers.md#write-the-code).

The engine checks both forms and applies the same profiles. Moving the
settings preserves the rule section, examples and verdicts. The source
digest changes. New line numbers can change fault locations in Wasm code
and literal records, so the module digest can change too. That happened
for 29 of 32 Python park rules in a separate migration test.
All 44 unchanged Python rules from the v0.1.0 park and frozen sets kept
identical module bytes and answers on all 30 map and profile runs.

## Move an unshared file if you want to

Run `lox upgrade FOLDER --settings` to review the diff. Add `--write` to
apply it. Comments move above the decorator. The command skips shared
files and refuses a move it cannot round-trip, including a separate
`[comparison]` table. Ordinary `lox upgrade` leaves settings alone.

TypeScript options and Rust builder methods both compiled in the study.
Rust needed a separate guest build to keep its module digest. Both
languages still use the file, so a shared limit needs only one edit.
