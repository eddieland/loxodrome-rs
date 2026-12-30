# Three patterns tried on the park

The [study](../../docs/study-quantity-patterns.md) says why these three. They
sit on the `Length`, `AtMost` and `check` of `main`. Nothing here changes a
package or a compiler.

| File | What it holds |
| --- | --- |
| `patterns.py` | `Height`, `Bearing` and `Slope`, 114 lines |
| `rules.py` | Bodies of park rules as today and with the patterns, on numbers worked out by hand |
| `wrong.py` | 18 mistakes to refuse, 3 that Python's types cannot see, and four of the same mistakes as they pass today |
| `check.py` | Runs the examples, then strict mypy and strict Pyright |
| `height.diff` | A trial in the compiler, against 6cf9a4a. 24 lines |
| `modules.py` | Compiles the park with two compilers and compares the bytes |

## Do the checkers see the mistakes?

`uv run --locked python -m bench.quantity_patterns.check`, about a second.
With mypy 2.5.0 and Pyright 1.1.414 (put it on `PATH`) it prints

```text
mypy: refuses 18 of 18 marked lines, 0 others
pyright: refuses 18 of 18 marked lines, 0 others
```

The lines marked `missed` are `max(height, length)`, `sum(heights, mm(0))` and
`height == length`. The compiler of the trial refuses all three.

## What does a height cost in the module?

Clone the checkout elsewhere, build `lox-compile` there with
`cargo build --locked -p loxodrome-compiler`, keep it, apply `height.diff` and
build again. Then run this here with the paths of the two.

```bash
uv run --locked python -m bench.quantity_patterns.modules MAIN HEIGHT
```

33 of 35 rules give the same bytes. The trial refuses the other two.

```text
chute_ends.py:28:18: `*` does not work with Height and int. A height is a place. Subtract another height first
chute_run.py:30:5: max_end_mm needs Length
```

Five rules were left out, because they need the measurements in Rust. The trial
covers rules in Python only. No map was judged with it, and equal bytes make that needless.
