# Should pyrefly replace mypy?

Measured on 30 December 2026 with pyrefly 1.5.3 (the newest), mypy 2.5.0 and Python 3.12.

loxodrome uses a type checker in two places. We check our own Python with one, as any project does. We also ship one:
`lox try`, `lox check`, `lox compile` and `lox judge` run it on the rules that users write.

**Recommendation: swap only the first**, which this branch has ready: our own code passes pyrefly's strict setting after small edits.
For users' rules pyrefly finds the same 25 of 45 wrong rules as mypy and refuses none of 72 good ones, so it would work.
But users would gain nothing: after an edit it is slower than mypy with its cache, and the download is as large.
Its makers also say that any version may bring new errors, so an upgrade could refuse a rule that built the day before.
Look again if mypy becomes a burden, or if pyrefly gets a cache on disk or a promise of stable versions.

## Our own code (done on this branch)

| | examples and tests | package |
| --- | --- | --- |
| Files | 177 | 81 |
| Errors at `preset = "strict"`, untouched | 183 | 79 |
| of them empty lists and lambdas "without a type" (turned off, with the reason) | 166 | 27 |
| Errors and warnings after the swap | 0 | 0 |

- **No finding was a bug.** Real but harmless: 17 methods without `@override`, 14 context managers with an outdated return type.
- **False or too careful:** 9 lines carry a `# pyrefly: ignore[…]`. Four are `limit >= reading` in `rule.py`: inside a generic
  function pyrefly splits `int | Quantity` and then no longer matches it. The others are names that
  are set under the same condition as their use, and an attribute that is left out on purpose.
- mypy narrows a variable declared `Any` less than pyrefly does. That caused most of the other edits.
- Four checks of `mypy --strict` are not in pyrefly's preset, so both files turn them on (canopy has the bare preset).
- `use-ignore-files = false` is needed at the root: Git ignores the printed `kinds.py`, and pyrefly would skip what Git ignores.
- `pyrefly init` picks its `legacy` preset for a mypy project. That is weaker, so the settings are written by hand.
- Tests: the package's 147 pass. Of the root's, 1,371 pass and 192 fail or stop here, mostly for want of the Rust toolchain.
  All 192 do so on `main` here too, so CI still has to run them.
- mypy still accepts the code. It stays installed, because the package depends on it for rules.

## Rules of users: wrong ones

loxodrome's own reader sees all 45 first and gives its own message, so a user normally meets neither column below.
mypy is expected to see 20 of them. pyrefly sees the same 20, on the same line except for `17`.

| Wrong rule | mypy | pyrefly |
| --- | --- | --- |
| 07 wrong sign | Unsupported operand types for >= ("Length" and "AtMost[Length]") | `>=` is not supported between `Length` and `AtMost[Length]` |
| 08 wrong word | Argument 2 to "at_least" has incompatible type "AtMost[Length]" | Argument `AtMost[Length]` is not assignable to parameter `limit` with type `AtLeast[Length]` |
| 09 swapped | Value of type variable "_T" of "at_most" cannot be "AtMost[Length]" | `AtMost[Length]` is not assignable to upper bound `Quantity \| int` of type variable `_T` |
| 11 not a limit | Argument 1 to "check" has incompatible type "bool" | Argument `bool` is not assignable to parameter `first` with type `Comparison` |
| 12 empty | Too few arguments for "check" | Missing positional argument `first` in function `…check` |
| 17 open path | 9: Missing return statement | 11: one or more paths are missing an explicit `return` |
| 18 bare return | Return value expected | Returned type `None` is not assignable to declared return type … |
| 19 no reason given | Missing positional argument "why" in call to "Skip" | Missing argument `why` in function `…Skip.__init__` |
| 24 assigned again | Incompatible types in assignment | `Length` is not assignable to variable `max_tether_mm` with type `AtMost[Length]` |
| 26, 27 plain default, setting for limit | Incompatible default for parameter "crowded_at" | Default … is not assignable to parameter `crowded_at` with type `Below[int]` |
| 28, 29, 30, 33, 37, 40 `limit(…)` with wrong options | No overload variant of "limit" matches argument types … | No matching overload found for function `…limit` called with arguments … |
| 34, 35 count with a unit, not whole | No overload variant of "limit" matches … | Argument `Length` is not assignable to parameter `value` with type `int` |
| 45 helper type | Argument 2 to "_apron" has incompatible type "AtMost[int]"; expected "int" | Argument `AtMost[int]` is not assignable to parameter `most` with type `int` |
| 04, 05, 16, 20, 22 | both refuse only words that 0.1.1 has not (`Pass`, `Fail`) | the same |
| the other 20 | nothing | nothing |

Good rules refused: none of 72 by either, over seven parks (39 in `tests/park`, 8 in `tests/plain`).
pyrefly reads the printed `kinds.py`, `Annotated`, `AtMost[Length]`, links and `near` as mypy does.
`mm(1) <= limit` is a `Comparison` to both, not a `bool`. Neither sees `and` between two comparisons (01), although `__bool__` never returns.

## Rules of users: 30 ordinary mistakes

mypy refuses 25, pyrefly 23 (21 with the bare preset). They differ on the first four of these:

| Mistake | mypy | pyrefly | loxodrome without either |
| --- | --- | --- | --- |
| `age_group == "toddler"`, a choice that does not exist | refuses | **nothing** | these are never the same: one is toddlers, all, the other toddler |
| A variable that changes its type | refuses | **nothing** | `best` is Length since line 11, and this is int |
| Two functions of one name | refuses | **nothing** | `_a` is there already |
| A variable set in one branch only | nothing | refuses | stops at another fault in the rule |
| `it.dept` for `it.depth` (both refuse) | maybe "depth"? | has no attribute `dept` | Pit has no `dept`. Did you mean `depth`? |

Ruff and our own compiler stop 28 of the 30 with no type checker at all, 5 of those for another fault in the same rule.
Their messages are the best of the three, yet the type checker speaks before them. That order matters more to a user than which checker it is.

## Time, size, releases

Medians of 5 runs through `python -m`, on 2 cores shared with other work. Compare the columns, not single figures.

| Rules | mypy, no cache | mypy, one rule edited | pyrefly, always |
| --- | --- | --- | --- |
| 1 | 0.85 s | 0.15 s | 0.15 s |
| 100 | 1.2 s | 0.13 s | 0.27 s |
| 1,000 in one process | 5.3 s | 0.31 s | 1.4 s |
| 1,000, 64 to a process as `lox` does (machine busier) | 10.4 s | 3.3 s | 6.8 s |

| | mypy | pyrefly |
| --- | --- | --- |
| Download, Linux Intel | 17 MB with what it needs | 17.5 MB, needs nothing |
| Installed | 57 MB | 39 MB |
| Wheels | one per Python; Linux Intel and ARM, Mac ARM. Mac Intel gets the slow pure one | one for every Python; also Mac Intel and Alpine on ARM |
| Python 3.12, 3.13, 3.14 | yes | yes, the same answers for all three |
| Licence | MIT | MIT |
| Output for programs | JSON lines, or text | JSON with line, column, kind and severity; also SARIF, GitHub |
| Releases since July | 6 | 11, and a new minor version about every month |

Its [README](https://pypi.org/project/pyrefly/) says that it does not follow strict semantic versioning.
[1.5.0](https://newreleases.io/project/github/pyrefly-org/pyrefly/release/1.5.0) renamed a kind of error and began to print warnings.
In practice it was steady for us: 1.2.1, 1.3.2 and 1.4.1 answered the 45 wrong and 72 good rules word for word as 1.5.3 does.

## If we swap the second one later

Users would see other words and other names in brackets. Good rules would still pass, and `# type: ignore` still works. Do not lose:

- **Mistakes in a helper file.** mypy also reports the files that a rule imports. pyrefly reports only the files it is given, so give it the helpers.
- **The hint about `nearest`.** `build.py` finds it in mypy's words, and `folder.py` reads `file:line:`. Read pyrefly's JSON instead.
- **The user's own settings must not count.** Ship a settings file, pass `--config` and `--search-path .`, and turn on the four extra checks.
- **An exact version**, raised only after these scripts ran. Then one process for all rules instead of groups of 64.

Again: `bench/pyrefly/compare.py` (answers side by side), `time.py`, `later.py` (loxodrome without a type checker), `mistakes.py`, `rules.toml`.
