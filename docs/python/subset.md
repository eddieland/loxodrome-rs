# Which Python compiles

A rule file is ordinary Python. `lox check` runs the examples in Python,
and says `ok` only if the rule also passes the type check, Ruff and the
compiler of `lox judge`. For {ref}`plain checks <plain-checks>`, it first reads the signature
and checks the rule with the same reader as the compiler. A plain rule
can therefore fail to load even if no example takes the offending path.
`lox check` can miss a computed `pct` reached through a second name for a
module (`q = lr`), which `lox judge` stops. It refuses an old rule with
`import *` and a variable called `s`, so import its names one by one.

`lox try` and `lox judge` compile the rule to WebAssembly. The compiler
knows only part of Python. It compiles the function under `@rule`, the
helpers that this function calls and the constants that they name.
`EXAMPLES` and unused helpers can use all of Python.

To find out quickly, run `lox try` on the file. Errors in a plain check
can appear before mypy and Ruff report ordinary mistakes. The compiler
names the line, the column and usually what to write.

```text
lox-compile: rules/bench_room.py:21:12: a compiled rule has no powers: write `x * x`. Here is `**`
```

A test compiles every snippet on this page and compares the answers with
Python. Each row can use these names. `bench` is the thing being judged.

```python
count = bench.seats  # 3
grade = bench.slope  # 2.5
sign = bench.sign  # the text "WET PAINT"
material = bench.material  # the choice "wood"
painted = bench.painted  # a year, or None as here
posts = bench.posts  # links to two posts
gap = mm(850)  # a Length
seats = [3, 1, 2]
sizes = {3: 9, 1: 7, 2: 4}
used: dict[Post, int] = {}
by_rest: dict[int, list[int]] = {}
total = 0
```

## What works

| For | Write |
| --- | --- |
| Names | `size = count + 1`, `size: int = count`, `first, last = seats[0], seats[-1]`, `first, *rest = seats` |
| Changing a number | `total += count`, `total -= 1`, `total *= 2`, `total //= 2`, `total %= 2`, `grade /= 2` |
| Changing a list | `seats.append(4)`, `seats.sort()`, `seats[0] = 9`, `seats[0] += 1` |
| Conditions | `if count > 2: total = 1`, `count if count > 2 else 0`, `0 < count < 5` |
| Joining conditions | `count > 2 and grade > 1.0`, `count > 9 or not seats` |
| A value that can be `None` | `painted is None`, `painted is not None and painted > 2000`, `painted or 2026` |
| `for` | `for seat in seats: total += seat`, `for at in range(count): total += at`, `for at in range(10, 0, -3): total += at` |
| `for` over pairs | `for at, seat in enumerate(seats): total += at * seat`, `list(zip(seats, posts, strict=False))` |
| `while` | `while total < count: total += 1` |
| Lists | `len(seats)`, `seats[1:]`, `seats[-2:]`, `seats[::-1]`, `seats + [4]`, `2 in seats`, `bench.posts[0] in posts` |
| Making a list | `[seat * 2 for seat in seats if seat > 1]`, `list(range(count))`, `list(reversed(seats))`, `sorted(seats)` |
| Tuples | `(count, grade)[1]`, `count in (1, 2, 3)`, `(size, wide), total = (1, 2.0), 3` |
| Over a list | `any(seat > 2 for seat in seats)`, `all(seat > 0 for seat in seats)`, `sum(seats)`, `sum([gap, gap], mm(0))` |
| Smallest and largest | `min(seats)`, `max(1, count)`, `min(seats, default=0)`, `max(seats, key=lambda seat: -seat)` |
| Numbers | `abs(-count)`, `round(grade)`, `int(grade)`, `float(count)`, `bool(count)` |
| From `math` | `ceil(grade)`, `floor(grade)`, `sqrt(grade)` |
| Quantities | `gap + mm(150)`, `gap * 2`, `gap / 2`, `gap > mm(300)`, `abs(gap)`, `gap.count("mm")`, `gap.part_of(mm(1700))` |
| Text | `sign == "DRY"`, `sign in ("WET PAINT", "DRY")`, `"PAINT" in sign`, `sign.startswith("WET")`, `sign.endswith("PAINT")` |
| Units | `m(5)`, `mm(300)`, `gap.count(mm)`, `gap / cm(25)`, `m2(2) / m2(1)`, `gap * m(3)`, `gap / s(2)` |
| Collections | `sum([gap, gap], Length.zero())`, `min([gap, m(1)])`, `max([gap, m(1)])`, `sorted([m(1), gap])` |
| Directions | `bearing(-1).count(deg)`, `bearing(359).turn_to(bearing(1))`, `(bearing(350) + deg(20)).count(deg)`, `mm_per_m(50).over(m(1))` |
| Constants at the top | `SPACING = 1200`, `SPACING: Length = mm(1200)`, `SIZES = (1, 2, 3)`, `DAY = 24 * 60` |

### Fixed tables

Write a dictionary in full in the function, at the top of the rule file or
in `words.py`. Give all keys the same type and all values the same type.
Write keys as literal whole numbers, text (including schema choices),
bools or tuples of these. Python finds the same entry for `True` and `1`, and
for `False` and `0`. This also holds inside a tuple. Write each key once.

| For | Write |
| --- | --- |
| At the top | `WIDTHS = {"shed": mm(900), "mower": mm(700)}` |
| In a function | `{"low": 1}`, `sizes[count]`, `count in sizes`, `len(sizes)`, `sizes.get(count)`, `sizes.get(8, 0)` |
| Text and choices | `{"WET PAINT": 2, "DRY": 0}[sign]`, `{"wood": 3, "steel": 5}[material]`, `{"shed": mm(900)}.get("mower", mm(700))` |
| Tuples | `{("shed", 1): (mm(900), count)}["shed", True]` |
| Result types | `width: Length = {"shed": mm(900)}["shed"]`, `open_gate: bool = {1: True}.get(1, False)`, `size: int \| None = sizes.get(8)` |
| Keys in order | `for key in sizes: total = 10 * total + key`, `for key in sizes.keys(): total = 10 * total + key` |
| Values and pairs | `for size in sizes.values(): total = 10 * total + size`, `for key, size in sizes.items(): total = 100 * total + 10 * key + size` |

Use `.get(key)` for a missing entry and test the result with `is None`.
With `.get(key, default)` Python works out the default even on a hit.
Use a default of the value type. A stored `None` stays `None`.
A local table can hold the same values as a list. At file scope keep
the values constant too, including every part of a tuple. Nobody can write
to a table at the top of a file or behind a `Mapping` annotation from
`collections.abc`. `Final` alone would still allow changing an entry.
A name can change from one table to another, as in `sizes = SMALL` and later
`sizes = LARGE`. It can also get a dict of the function then, but only to read.
Start with `sizes: Mapping[int, int] = {1: 9}` if the dict comes first.

Leave out `**` unpacking.
Keep limits in the rule signature or its TOML file. Reports and settings
need them before the rule looks anything up.

### Dicts that a rule fills

A dict that a function makes can grow. Say what an empty one holds, as in
`used: dict[Post, int] = {}`. Keys are whole numbers, text, schema choices,
bools, things of the map and tuples of these. Two things are one key if they
are the same row of the map, as with `==`.

| For | Write |
| --- | --- |
| Counting | `for post in posts: used[post] = used.get(post, 0) + 1`, `sizes[count] += 1` |
| Writing | `sizes[8] = 5`, `sizes.setdefault(8, 5)` |
| Grouping | `for seat in seats: by_rest.setdefault(seat % 2, []).append(seat)` |
| Making one | `{post: 0 for post in posts}`, `{seat: at for at, seat in enumerate(seats)}` |
| Leaving entries out | `{key: size for key, size in sizes.items() if size > 4}` |
| Starting again | `sizes = {}` |
| Largest and smallest | `max(sizes.values())`, `max(sizes, key=lambda key: sizes[key])`, `min(sizes.values(), default=0)` |
| Lists of it | `sorted(sizes)`, `list(sizes)`, `sum(sizes.values())` |
| In a helper | `def _seen(sizes: dict[int, int], key: int) -> int: return sizes.setdefault(key, 0)` |

Entries stay in the order of their first write. A second name, a dict in a
list or dict and the parameter of a helper are all the same dict. A helper
that only reads takes a `Mapping`. It can then also get a table from the top of
a file.

A new key under a loop over the same dict stops the rule, as in Python.
Writing to a key that is there is fine. Loop over `list(sizes)` to add keys.

Each read or write looks through the entries in order. With the usual budget
one judgement can count about 10,000 different things. Beyond that the rule
stops. See [what a table costs](https://github.com/eddieland/loxodrome-rs/blob/main/skills/lox-profile/references/cost.md).

### Checks

The conditions above compare ordinary values. In a plain rule, write
the defaults for limits and settings as literals so the reader can check
them before importing the file. Put each comparison with a limit directly
in `check`, separating comparisons with commas. The reader refuses chained
signs and joins with `and` or `or` because they can drop a reading. If a
reading can be `None`, test it first and return a `Gap` when missing
evidence prevents a verdict.

For a decision without limits, return `Pass()` or `Fail("survey missing", at=bench)`.
A rule with limits cannot use either, even on a separate path, because it
would bypass a comparison. Both kinds can return `Skip("bench closed")`
when the rule does not apply. Give `Fail` and `Skip` a nonempty string
literal of at most 512 UTF-8 bytes, with visible text and no control characters.
When a rule uses `emit`, finish with `return Done()` or a bare `return`.
Returning a separate failure or skip could discard the earlier findings.

`break`, `continue` and `pass` work too. A `lambda` works only where a function
asks for one, as `key=` does here.

A helper stands at the top of the rule file or in another file of the project.
Give each parameter and the result a type. A helper that takes a limit
must be in the same file as the rule. Give the limit the same type in
both signatures and pass all arguments in order, without defaults or
keyword arguments. Use `Checked` for a helper that always returns a check.
A helper that chooses between `Pass()` and `Fail("survey missing")` in
the rule file must declare `-> Result` for the rule to return its answer.

| For | Write |
| --- | --- |
| Plain values | `def _twice(size: int) -> int: return size * 2`, `def _is_dry(sign: str) -> bool: return sign == "DRY"` |
| Things and quantities | `def _room(bench: Bench) -> Length: return bench.length() / bench.seats` |
| Lists and tuples | `def _ends(seats: list[int]) -> tuple[int, int]: return seats[0], seats[-1]` |
| Nothing found | `def _large(size: int) -> int \| None: return size if size > 5 else None` |
| Defaults and names | `def _steep(grade: float, *, most: float = 2.0) -> bool: return grade > most` |

This `words.py` compiles as part of any rule that says
`from words import longest`. Call it as `longest(posts)`.

```python
from loxodrome.rules import Links

from kinds import Post

MOST = 5
SPACES = {"wood": 3, "steel": 5}


def longest(posts: Links[Post], most: int = MOST) -> int:
    """Count posts, but no more than `most`."""
    found = 0
    for _ in posts:
        if found == most:
            break
        found += 1
    return found
```

Import the table with `from words import SPACES`.

| For | Write |
| --- | --- |
| A table in another file | `SPACES[material]`, `SPACES.get("wood", 0)` |

## Answers that surprise people

These answers are the same in Python and in the compiled rule.

| Write | Answer |
| --- | --- |
| `round(2.5)` | 2 |
| `round(3.5)` | 4 |
| `int(-2.5)` | -2 |
| `-7 // 2` | -4 |
| `-7 % 3` | 2 |
| `count / 2` | 1.5 |
| `0.1 + 0.2 == 0.3` | False |
| `sizes.get(8)` | None |
| `sizes[True]` | 7 |
| `True in sizes` | True |
| `1 in {True: 7}` | True |
| `bool(seats)` | True |
| `bool(seats[3:])` | False |
| `bool("")` | False |
| `bool(painted)` | False |
| `mm(0.1) + mm(0.2) == mm(0.3)` | True |

An empty list, an empty text, `None` and zero count as false. A quantity
is neither true nor false.

## Where a rule stops

Whole numbers have 64 bits when compiled. One beyond 2⁵³ also cannot become
a float. The rule stops there and never gives a wrong number. Each judgement
also has a budget of steps, so a loop that never ends stops too.
A rule with a good reason can ask for more in `budgets.toml`.

| Snippet | In Python | Compiled |
| --- | --- | --- |
| `count * 4_000_000_000_000_000_000` | 12000000000000000000 | whole number out of range. Check the size of the calculation |
| `float(count + 9_007_199_254_740_990)` | 9007199254740992.0 | whole number out of range. Check the size of the calculation |
| `while count > 0: total += 1` | never ends | the rule ran out of steps |
| `sqrt(grade - 3)` | ValueError | arithmetic |
| `square_root(grade - 3, bench)` | arithmetic | arithmetic |
| `gap / Length.zero()` | arithmetic | arithmetic |
| `count // (count - 3)` | arithmetic | arithmetic |
| `raise NoVerdict("cannot_measure", bench)` | cannot_measure | cannot_measure |
| `sizes[8]` | KeyError | key missing from table. Check membership first or use .get(key, default) |
| `sizes[8] += 1` | KeyError | key missing from table. Check membership first or use .get(key, default) |
| `for key in sizes: sizes[key + 10] = 1` | RuntimeError | a dict got a new key while a loop went through it. Loop over a copy of the keys, such as list(counts) |
| `while count > 0: sizes[len(sizes) + 10] = 1` | never ends | the rule ran out of steps |
| `seats[3]` | IndexError | index out of bounds. Check the length before indexing |
| `max(seats[3:])` | ValueError | the list is empty. Check its length before taking a value |
| `first, last = seats` | ValueError | wrong number of values to unpack. Check the length of the list |

The single words are [gaps](gaps.md). They leave one thing without a verdict.
Any other message stops the whole rule. So does an error in Python, which is why
`square_root` is safer than `sqrt` if a value can be negative.

## What does not work

| Refused | Message | Instead |
| --- | --- | --- |
| `SPACES["wood"] = 5` | a table at the top of a file is read-only, and so is a `Mapping`. Fill a dict that a function makes, such as `counts: dict[str, int] = {}` | `{"wood": 5, "steel": 5}` |
| `del sizes[1]` | nothing has to be deleted. For a dict without some entries write `{k: n for k, n in counts.items() if n > 0}` | `{key: size for key, size in sizes.items() if key != 1}` |
| `sizes.pop(1)` | no `pop` here. A dict has `counts[key] = …`, `get`, `setdefault`, `keys`, `values` and `items`. To leave entries out write `{k: n for k, n in counts.items() if n > 0}` | `sizes.get(1)` |
| `{count: 1}` | write the key itself here, or in a line below: `sizes[key] = …`. Write whole numbers, text, choices, bools, things or tuples of these as keys. Floats and quantities can compare equal after rounding | `sizes[count] = 1` |
| `widths = {}` | say what the empty table holds, such as `sizes: dict[str, int] = {}` | `widths: dict[str, Length] = {}` |
| `{1: 2, True: 3}` | the same key occurs twice. Write each key once (True equals 1 and False equals 0) | `{1: 3}` |
| `{1.0: 3}`, `{mm(900): 3}` | write the key itself here, or in a line below: `sizes[key] = …`. Write whole numbers, text, choices, bools, things or tuples of these as keys. Floats and quantities can compare equal after rounding | `{900: 3}` |
| `{1: 3, 2: 4.0}` | a table holds values of one type, and here are int and float | `{1: 3.0, 2: 4.0}` |
| `{1, 2}` | a set has no order, so use a list. Here is `,` | `[1, 2]` |
| `count ** 2` | a compiled rule has no powers: write `x * x`. Here is `**` | `count * count` |
| `f"{count} seats"` | a compiled rule has no text with `f` before it | return the number |
| `sign + "!"`, `sign < "Z"`, `len(sign)`, `sign.split()` | compare two texts with `part in text`, `text.startswith(part)` or `text.endswith(part)`. Give one text without offsets | `"PAINT" in sign` |
| `sign[0]` | text cannot be sliced or indexed. Write `text.startswith(part)` for a prefix or `text.endswith(part)` for a suffix | `sign.startswith("W")` |
| `sign.lower()` | text tests match case. Fold both texts in the data first, then write `part in text` | change the data |
| `sign.startswith(("WET", "DRY"))` | test each text separately. Write `text.startswith("A") or text.startswith("B")` | `sign.startswith("WET") or sign.startswith("DRY")` |
| `str(count)` | a compiled rule has no `str`. Run the file as plain Python to look at values | return the number |
| `print(count)` | a compiled rule has no `print`. Run the file as plain Python to look at values | look at readings with [explain](commands.rst) |
| `sum([grade, grade])` | add floats in a loop. Python's `sum` corrects for rounding, so its last digits can differ | `for part in [grade, grade]: grade += part` |
| `sorted(seats, reverse=True)` | `sorted` has no `reverse=` in a compiled rule. Write a loop | `sorted(seats)[::-1]` |
| `sorted(posts, key=lambda post: post.place().distance_to(bench.start()))` | `sorted` has no `key=` in a compiled rule. Write a loop | `in_order(posts, key=lambda post: post.place().distance_to(bench.start()))` |
| `round(grade, 1)` | `round` takes one value in a compiled rule | `round(grade * 10) / 10` |
| `grade // 1` | `//` does not work with float and int. Both have to be int. For floats write `floor(a / b)` | `floor(grade / 1)` |
| `wide: float = count` | `wide` is float, and this is int. In Python it stays a whole number: write `2.0` or `float(…)` | `wide: float = float(count)` |
| `min(count, grade)` | `min` cannot mix int and float | `min(float(count), grade)` |
| `[count, grade]` | a list holds values of one type, and here are int and float | `[float(count), grade]` |
| `seats == [3, 1, 2]` | list[int] cannot be compared with list[int] | `all(a == b for a, b in zip(seats, [3, 1, 2], strict=True))` |
| `count and grade` | as a value, `and` joins only what is true or false. So does `or` after such a value. Write `… if … else …` | `grade if count else 0.0` |
| `6 / (2 * m)` | A number divided by Length gives an inverse unit. Divide two quantities of the same kind for a ratio. | `m(6 / 2)` |
| `gap / 2 * m` | This is already a Length, leave out * m. | `gap / 2` |
| `m * m` | Give each unit a number before multiplying, as in m(5) * m(2). | `m(5) * m(2)` |
| `bearing(350) < bearing(10)` | Use a.turn_to(b) for the signed turn between bearings. | `bearing(350).turn_to(bearing(10)) > deg(0)` |
| `bearing(350) - bearing(10)` | Use a.turn_to(b) for the signed turn between bearings. | `bearing(10).turn_to(bearing(350))` |
| `bearing(350) * 2` | Use a.turn_to(b) for the signed turn between bearings. | `bearing(350).turn_to(bearing(10)) * 2` |
| `gap.count()` | Give count a unit, as in d.count(mm) for millimetres. | `gap.count(mm)` |
| `m(5) < deg(2)` | Compare lengths with m(5) and angles with deg(5). | `m(5) < m(2)` |
| `m(3) * m(2) > m(5)` | Use one side for a length, or compare the area with m2(5). | `m(3) * m(2) > m2(5)` |
| `mm_per_m(10) > 5` | Compare a Slope with pct(5) for five percent, or use slope(fall, run). | `mm_per_m(10) > pct(5)` |
| `pct(mm(60) / m(1))` | Give a literal, a constant made of literals or a number column. For a grade, write slope(fall, run). | `slope(mm(60), m(1))` |
| `gap > 0` | Length cannot be compared with int. Give the number a unit, such as mm(300). For zero use Length.zero() | `gap > Length.zero()` |
| `m(2) == 2` | Length cannot be compared with int. Give the number a unit, such as mm(300). For zero use Length.zero() | `m(2) == m(2)` |
| `m(1) + 2` | `+` does not work with Length and int. Give the number a unit, such as mm(300) | `m(1) + m(2)` |
| `not gap` | Length is neither true nor false. Compare it with another one | `gap == mm(0)` |
| `count & 1` | the line should end here. Here is `&` | `count % 2` |
| `seats[::2]` | a compiled rule has only `[a:b]` and `[::-1]` | `[seats[at] for at in range(0, len(seats), 2)]` |
| `range(0, 10, count)` | a compiled rule has `range` only after `in`, or as `list(range(…))` | `list(range(0, 10, 3))` |
| `[a * b for a in seats for b in seats]` | a compiled rule has one `for` and one `if` in here; write a loop. Here is `for` | one loop in another |
| `seats += [4]` | `+=` changes a list wherever it is known. Write `append`, or `… = … + …` for a new list | `seats.append(4)` |
| `seats.pop()` | list[int] has no `pop`. It has: append(), sort() | `last = seats[-1]` |
| `tuple(seats)` | a compiled rule needs a list here: `list(…)` | `list(seats)` |
| `_, _ = seats[0], seats[1]` | `_` is there twice. Give each value a different name | `_, _other = seats[0], seats[1]` |
| `size = wide = count` | give each name its value in a line of its own. Here is `=` | `size = count` |
| `(size := count)` | a compiled rule has no such use of `:=` | `size = count` |
| `isinstance(count, int)` | a compiled rule knows no function `isinstance` | leave it out: each type is known |
| `sin(grade)` | a compiled rule cannot use `sin` of `math` | a [measurement](write.md#find-a-measurement) |
| `assert count > 2` | a rule ends with a value or with `raise NoVerdict(…)` | raise NoVerdict |
| `raise ValueError("count")` | a rule raises only `NoVerdict("missing_link", "ladder")` | raise NoVerdict |
| `bench.seats = 4` | a rule changes nothing on the map. Give the value a name of its own | `size = 4` |
| `LIMITS = [1, 2]` | keep nothing from one thing to the next: the result would depend on their order. So at the top of a file write a number, a text or a tuple of them | `LIMITS = (1, 2)` |
| `LOW, HIGH = 1, 2` | `=` is missing: outside of functions a file only gives names to values. Here is `,` | `LOW = 1` |
| `def _down(x: int) -> int: return _down(x - 1) if x > 0 else 0` | `_down` calls itself. A compiled rule needs a loop here | `while count > 0: count -= 1` |
| `def _most(*sizes: int) -> int: return max(sizes)` | a compiled rule takes no `*` with a name: name each argument. Here is `sizes` | `def _most(seats: list[int]) -> int: return max(seats)` |
| `def _all(posts: tuple[Post, ...]) -> int: return len(posts)` | a compiled rule cannot use `tuple[Post, ...]`. For a list of links, import `Links` from `loxodrome.rules` and write `Links[Post]` | `def _all(posts: Links[Post]) -> int: return len(posts)` |
| `def _kind(x: int) -> Literal["small"]: return "small"` | this function returns Literal["small"], and this is str | `def _kind(x: int) -> str: return "small"` |
| `class _Size(NamedTuple): seats: int` | a compiled rule knows classes with one base: a kind of thing, or `Quantity` | `(count, grade)` |

Also refused: `try`, `with`, `del`, `global`, `match`, `yield`, `@dataclass`,
a `def` inside a function and `else` after a loop.

At the top of a file the compiler also refuses `if`, `for`, `try`, `assert`
and `print(…)`, even if the rule never uses what they make. It does not run the
file, so it cannot follow them. `if __name__ == "__main__":` is fine.

[Languages](https://github.com/eddieland/loxodrome-rs/blob/main/docs/languages.md)
compares this with TypeScript and Rust.
