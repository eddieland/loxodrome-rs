# Keep settings in a file

For a new Python rule, start with the [decorator](tree-example.md).
Keep a file when several languages share a rule, a [schema number](numbers.md#share-a-number)
sets a limit or a reviewer changes limits without editing Python.
Existing files work as they are, without a warning or an end date.

For example, the park's [tether rule](../tests/park/rules/post_tether.py)
names the limit and chooses how to compare it.

```python
@rule("post.tether", version=1, each=Frame.posts, limit=AtMost("max_tether_mm", Length, exact=True))
def post_tether(frame: Frame, post: Post) -> Measured: ...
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
def post_tether(frame: Frame, post: Post) -> Measured: ...
```

Keep all defaults in one place. Even an empty file alongside decorator
settings is refused, so an edit can never silently lose to another source.
Write the value itself in the decorator, including inside ranges and
[exceptions](numbers.md#write-the-code). For a limit in millimetres,
`value=1500`, `value=1500.0` and `value=mm(1500.0)` mean the same thing.
Lox checks the [whole number](../contract.md#whole-numbers-on-input) as
written, so a fraction lost when Python reads a double is still refused.
Import each name directly, for example `from loxodrome.rules import AtMost, Length, mm, rule`.
Avoid aliases and star imports. The measuring function can still use constants.

Before building or reusing a module, Lox compares the written settings
with what Python passed to `@rule` and reports any difference at that line.
Rebinding Loxodrome names such as `mm` from another file is unsupported.
`lox watch` rebuilds when you edit the decorator. A map or profile edit
reuses the checked module.

The engine checks both forms and applies the same profiles. Moving
literal settings preserves the declaration, examples and verdicts.
The source digest changes. New line numbers can change fault locations
and the module digest. Keep shared numbers in TOML so that a change to
the schema reaches every rule that uses them.

`lox upgrade` leaves settings in place. If you move them by hand, review
the rule and its examples with `lox check` before committing both edits.

TypeScript options and Rust builder methods both compiled in the study.
Rust needed a separate guest build to keep its module digest. Both
languages still use the file, so a shared limit needs only one edit.
