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
Write literals in the decorator or assign a literal to a single name at
the top of the same module, above the rule. Use a list or dictionary only
once. An integer can also appear in the measurement. Watch rebuilds when
that constant changes. Imports, aliases, calls, reassignment and mutation
can hide the value from a reader that does not run Python, so write the
literal directly in those cases. See [exceptions and extra numbers](numbers.md#write-the-code).

For Python sources, `lox check`, `compile` and `judge` import the rule,
including on a cache hit or with an installed wheel. Lox compares the
literals with a snapshot of what `@rule` received. If an imported helper
changed a value, the error gives the line and both values. [Watch](watch.md)
repeats this check on edits. Run these commands only on trusted code.
Restart a long-lived Python session after editing imported files.

A standalone Wasm module or a kept run uses its own declaration. It
reads no Python defaults and cannot attest to the source that produced it.

The engine checks both forms and applies the same profiles. Moving the
settings preserves the rule section, examples and verdicts. The source
digest changes. New line numbers can change fault locations in Wasm code
and literal records, so the module digest can change too. That happened
for 29 of 32 Python park rules in a separate migration test.
All 44 unchanged Python rules from the v0.1.0 park and frozen sets kept
identical module bytes and answers on all 30 map and profile runs.

`lox upgrade` leaves settings in place. If you move them by hand, review
the rule and its examples with `lox check` before committing both edits.

TypeScript options and Rust builder methods both compiled in the study.
Rust needed a separate guest build to keep its module digest. Both
languages still use the file, so a shared limit needs only one edit.
