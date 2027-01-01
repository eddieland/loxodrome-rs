//! Dicts that a rule fills itself. Each answer is what Python gives.

use loxodrome_digest::module::Fault;

use super::{Yard, compiles, gives, gives_below, made, refused, refused_below};

#[test]
fn a_rule_counts() {
  gives(&[
    (
      "counts: dict[int, int] = {}\nfor w in post.walks: counts[w.pace] = counts.get(w.pace, 0) + 1\nreturn counts[70]",
      "2",
    ),
    (
      "counts = {50: 0, 70: 0, 90: 0}\nfor w in post.walks: counts[w.pace] += 1\nreturn counts[70] * 10 + counts[90]",
      "21",
    ),
    (
      "counts: dict[int, int] = {}\nfor w in post.walks: counts[w.pace] = counts.get(w.pace, 0) + 1\nreturn max(counts.values())",
      "2",
    ),
    (
      "counts: dict[int, int] = {}\nfor w in post.walks: counts[w.pace] = counts.get(w.pace, 0) + 1\nreturn max(counts, key=lambda pace: counts[pace])",
      "70",
    ),
    (
      "counts: dict[str, int] = {}\ncounts[post.made_of] = 3\ncounts['wood'] += 4\nreturn len(counts) * 10 + counts['wood']",
      "17",
    ),
    ("counts: dict[int, int] = {}\ncounts[3] += 1\nreturn 0", "stops: key"),
    (
      "counts: dict[bool, int] = {}\ncounts[post.is_wet] = 3\nreturn counts[1 == n(1)] if post.is_wet else 3",
      "3",
    ),
    (
      "seen: dict[tuple[int, bool], int] = {}\nseen[7, True] = 1\nseen[7, False] = 2\nseen[7, True] += 4\nreturn seen[7, True] * 10 + len(seen)",
      "52",
    ),
  ]);
}

#[test]
fn things_are_keys() {
  gives(&[
    (
      "used: dict[Walk, int] = {}\nfor w in post.walks: used[w] = used.get(w, 0) + 1\nfor w in post.walks: used[w] += 1\nreturn min(used.values()) * 10 + len(used)",
      "24",
    ),
    (
      "used: dict[Walk, int] = {post_walk: 3 for post_walk in post.walks}\nreturn used[post.walk]",
      "3",
    ),
    (
      "used: dict[tuple[Walk, int], int] = {}\nused[post.walk, 1] = 5\nreturn used[post.walk, 1]",
      "5",
    ),
    ("used: dict[Walk, int] = {}\nreturn 1 if post.walk in used else 2", "2"),
    (
      "used: dict[Walk, int] = {}\nfor w in post.walks: used[w] = w.pace\ntotal = 0\nfor w in used: total = total * 100 + w.pace\nreturn total",
      "70705090",
    ),
  ]);
  // A slide is a frame.
  compiles(
    "",
    "used: dict[Frame, int] = {}\nfor one in near(Slide, post, mm(5)): used[one] = used.get(one, 0) + 1",
  );
}

#[test]
fn a_rule_groups_into_lists() {
  gives(&[
    (
      "by: dict[int, list[Walk]] = {}\nfor w in post.walks: by.setdefault(w.pace, []).append(w)\nreturn len(by) * 10 + len(by[70])",
      "32",
    ),
    (
      "by: dict[int, list[int]] = {}\nfor w in post.walks:\n    if w.pace not in by: by[w.pace] = []\n    by[w.pace].append(w.pace)\nreturn sum([sum(one) for one in by.values()])",
      "280",
    ),
    (
      "by: dict[int, list[int]] = {}\nnew: list[int] = []\nby[1] = new\nnew.append(4)\nreturn by[1][0]",
      "4",
    ),
    (
      "by: dict[int, int] = {}\nfirst = by.setdefault(3, 5)\nreturn first * 10 + by.setdefault(3, 6)",
      "55",
    ),
    // Python works out the default also on a hit.
    ("by = {3: 5}\nreturn by.setdefault(3, 1 // n(0))", "gap: arithmetic"),
    (
      "by: dict[int, int | None] = {}\nby[2] = None\nreturn 1 if by.setdefault(2, 7) is None else 0",
      "1",
    ),
  ]);
}

#[test]
fn a_comprehension_makes_one() {
  gives(&[
    (
      "place = {w: at for at, w in enumerate(post.walks)}\nreturn place[post.walks[2]]",
      "2",
    ),
    (
      "last = {w.pace: at for at, w in enumerate(post.walks)}\ntotal = 0\nfor pace, at in last.items(): total = total * 1000 + pace * 10 + at\nreturn total",
      "701502903",
    ),
    (
      "big = {k: v for k, v in {1: 5, 2: 6, 3: 7}.items() if v > 5}\nreturn len(big) * 10 + big[3]",
      "27",
    ),
    (
      "by: dict[int, list[int]] = {k: [] for k in range(3)}\nby[1].append(8)\nreturn len(by[0]) * 10 + by[1][0]",
      "8",
    ),
    (
      "x = 5\nmade = {x: x + 1 for x in range(3)}\nreturn x * 10 + made[2]",
      "53",
    ),
    (
      "made = {k: k for k in range(3)}\nmade[9] = 4\nreturn sum(made.values()) * 10 + sum(made)",
      "82",
    ),
    // A wrong key comes first, then the value.
    (
      "made = {1 // n(0): post.spare for k in range(1)}\nreturn len(made)",
      "gap: arithmetic",
    ),
    (
      "bends = {(k, 'shed'): mm(k) for k in range(4)}\nreturn bends[3, 'shed']",
      "3000 um",
    ),
  ]);
}

#[test]
fn the_order_is_that_of_the_first_write() {
  let digits = "for k in sizes: total = total * 10 + k\nreturn total";
  gives(&[
    (
      &format!("total = 0\nsizes = {{3: 1, 1: 1}}\nsizes[2] = 1\nsizes[3] = 5\n{digits}"),
      "312",
    ),
    (
      &format!("total = 0\nsizes = {{k % 4: k for k in range(7, 0, -1)}}\n{digits}"),
      "3210",
    ),
    (
      "sizes = {3: 1, 1: 1}\nsizes[2] = 8\nreturn sorted(sizes)[1] * 10 + list(sizes)[2]",
      "22",
    ),
    (
      "sizes = {3: 1}\nsizes[2] = 8\nreturn list(sizes.values())[1] * 10 + list(sizes.items())[1][0]",
      "82",
    ),
  ]);
}

#[test]
fn two_names_are_one_dict() {
  let fills = "def add(sizes: dict[int, int], key: int) -> None:\n    sizes[key] = sizes.get(key, 0) + 1\n\n\
               def same(sizes: dict[int, int]) -> dict[int, int]:\n    return sizes\n\n\
               def most(sizes: Mapping[int, int]) -> int:\n    return max(sizes.values())";
  gives_below(
    &format!("from collections.abc import Mapping\n{fills}"),
    &[
      ("one: dict[int, int] = {}\ntwo = one\ntwo[3] = 4\nreturn one[3]", "4"),
      (
        "one: dict[int, int] = {}\nfor k in range(20): add(one, k % 3)\nreturn one[0] * 10 + len(one)",
        "73",
      ),
      (
        "one: dict[int, int] = {}\nsame(one)[5] = 6\nreturn one[5] * 10 + most(one)",
        "66",
      ),
      (
        "one: dict[int, int] = {}\nall: list[dict[int, int]] = [one, one]\nall[0][1] = 7\nreturn all[1][1]",
        "7",
      ),
      (
        "out: dict[str, dict[int, int]] = {}\nout['shed'] = {}\nout['shed'][2] = 3\nin_shed = out['shed']\nin_shed[2] += 1\nreturn out['shed'][2]",
        "4",
      ),
      (
        "out: dict[str, dict[int, int]] = {}\nout.setdefault('shed', {})[2] = 5\nreturn out['shed'][2]",
        "5",
      ),
      // A view follows its dict, and a copy does not.
      (
        "one = {1: 2}\nkeys = one.keys()\ncopy = {k: v for k, v in one.items()}\none[4] = 5\nreturn len(keys) * 10 + len(copy)",
        "21",
      ),
      // Each time the line runs there is a new dict.
      (
        "total = 0\nfor k in range(3):\n    one: dict[int, int] = {}\n    one[k] = 1\n    total += len(one)\nreturn total",
        "3",
      ),
      (
        "one = {1: 2}\ntwo = one\none = {}\none[5] = 6\nreturn len(two) * 10 + one[5]",
        "16",
      ),
      (
        "one = {1: 2}\ntwo = one\none = {3: 4}\none[5] = 6\nreturn len(two) * 10 + len(one)",
        "12",
      ),
    ],
  );
}

/// Python works out the value first, then the dict, then the key.
#[test]
fn a_write_keeps_the_order_of_python() {
  let notes = "def note(all: list[int], one: int) -> int:\n    all.append(one)\n    return one\n\n\
               def grow(one: dict[int, int], key: int) -> int:\n    one[key] = 9\n    return 1";
  gives_below(
    notes,
    &[
      (
        "all: list[int] = []\none: dict[int, int] = {}\none[note(all, 2)] = note(all, 1)\nreturn all[0] * 10 + all[1]",
        "12",
      ),
      // For `+=` the key comes first, and once.
      (
        "all: list[int] = []\none = {2: 0}\none[note(all, 2)] += note(all, 1)\nreturn all[0] * 100 + all[1] * 10 + len(all)",
        "212",
      ),
      (
        "one: dict[int, int] = {}\none[3] = one.get(3, 5) + grow(one, 3)\nreturn one[3] * 10 + len(one)",
        "61",
      ),
      ("one = {3: 4}\none[3] += grow(one, 3)\nreturn one[3]", "5"),
      ("one: dict[int, int] = {}\nreturn one.setdefault(3, grow(one, 3))", "9"),
      (
        "one: dict[int, int] = {}\none[3] += grow(one, 3)\nreturn 0",
        "stops: key",
      ),
    ],
  );
}

#[test]
fn a_new_key_ends_the_loop_over_it() {
  let add = "def add(one: dict[int, int], key: int) -> int:\n    one[key] = 1\n    return key";
  gives_below(
    add,
    &[
      (
        "one = {1: 2}\nfor k in one: one[k + 1] = 3\nreturn len(one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nfor k in one.values(): one[7] = 3\nreturn len(one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nfor k, v in one.items(): one.setdefault(9, 1)\nreturn len(one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nreturn len([add(one, k + 1) for k in one])",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nreturn sum(add(one, k + 1) for k in one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nfor at, k in enumerate(one): one[k + 1] = 3\nreturn len(one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nmade = {k: add(one, k + 1) for k in one}\nreturn len(made)",
        "stops: changed",
      ),
      // A known key changes only its value.
      (
        "one = {1: 2, 3: 4}\nfor k in one: one[k] = k * 2\nreturn one[1] * 10 + one[3]",
        "26",
      ),
      // Nobody asks for the next key.
      (
        "one = {1: 2}\nfor k in one:\n    one[k + 1] = 3\n    break\nreturn len(one)",
        "2",
      ),
      (
        "one = {1: 2}\nreturn 1 if any(add(one, 2) == 2 for k in one) else 0",
        "1",
      ),
      ("one = {1: 2}\nfor k in list(one): one[k + 1] = 3\nreturn len(one)", "2"),
      // `zip` asks from left to right, and stops at the first that has ended.
      (
        "one = {1: 2}\nfor k, v in zip([1], one): one[k + 1] = 3\nreturn len(one)",
        "2",
      ),
      (
        "one = {1: 2}\nfor k, v in zip(one, [1]): one[k + 1] = 3\nreturn len(one)",
        "stops: changed",
      ),
      (
        "one = {1: 2}\nfor k, v in zip(one, one.values()): one[k] = 5\nreturn one[1]",
        "5",
      ),
      // Python begins with the keys before it works out the default.
      (
        "one = {1: 2}\nreturn max((k for k in one), default=add(one, 5))",
        "stops: changed",
      ),
      ("one = {1: 2}\nreturn max(one, default=add(one, 5))", "5"),
      (
        "one = {1: 2}\nkeys = one.keys()\none[4] = 1\nreturn len([k for k in keys])",
        "2",
      ),
    ],
  );
}

/// The reader sees it too, whatever its annotation is called.
#[test]
fn a_mapping_can_grow_under_another_name() {
  let both = "from collections.abc import Mapping\ndef both(read: Mapping[int, int], fill: dict[int, int]) -> int:\n    \
              for k in read: fill[k + 1] = 0\n    return len(read)";
  gives_below(
    both,
    &[
      ("one = {1: 2}\nreturn both(one, one)", "stops: changed"),
      ("one = {1: 2}\nreturn both(one, {1: 3})", "1"),
    ],
  );
}

#[test]
fn a_dict_grows_until_a_plain_stop() {
  gives(&[
    (
      "one: dict[int, int] = {}\nfor k in range(1000): one[k * 7 % 1000] = k\ntotal = 0\nfor k, at in one.items():\n    if k == at * 7 % 1000: total += 1\nreturn total",
      "1000",
    ),
    (
      "one: dict[int, int] = {}\nk = 0\nwhile len(one) < 100000:\n    one[k] = k\n    k += 1\nreturn k",
      "stops: steps",
    ),
    (
      "all: list[dict[int, int]] = []\nwhile len(all) >= 0: all.append({1: 2, 3: 4, 5: 6, 7: 8})\nreturn 0",
      "stops: memory",
    ),
  ]);
}

#[test]
fn a_gap_stays_a_gap() {
  gives(&[
    (
      "one: dict[Length, int] | None = None\nreturn 1 if one is None else 0",
      "1",
    ),
    (
      "one: dict[int, Length] = {}\none[1] = post.lost\nreturn len(one)",
      "gap: missing_value",
    ),
    ("spare = {1: post.lost}\nreturn len(spare)", "gap: missing_value"),
  ]);
}

#[test]
fn what_stays_refused() {
  refused(&[
    ("counts = {}", "say what the empty table holds; dict[str, int]"),
    ("counts: dict[float, int] = {}", "rounding"),
    ("counts: dict[Length, int] = {}", "rounding"),
    ("counts: dict[int, int] = {}\ncounts[1.5] = 2", "rounding"),
    ("counts: dict[int, int] = {}\ncounts[post.spare] = 2", "None"),
    (
      "counts: dict[int, int] = {}\ncounts['shed'] = 2",
      "a key of this dict is int; str",
    ),
    (
      "counts: dict[int, int] = {}\ncounts[post.is_wet] = 2",
      "True or False; int(",
    ),
    (
      "counts: dict[int, int] = {}\ncounts[1] = 2.5",
      "this dict holds int; float",
    ),
    (
      "counts: dict[int, int] = {}\ncounts.setdefault(1)",
      "setdefault(key, default)",
    ),
    ("counts = {1: 2}\ndel counts[1]", "nothing has to be deleted; if n > 0"),
    ("counts = {1: 2}\ncounts.pop(1)", "pop; if n > 0"),
    ("counts = {1: 2}\ncounts.keys()[0] = 1", "only show what a dict holds"),
    (
      "counts = {1: 2}\ncounts.values().append(3)",
      "only show what a dict holds",
    ),
    ("counts = {1: 2}\nother = dict(counts)", "no `dict(…)`; For a copy"),
    ("counts = {1: 2}\ncounts |= {3: 4}", "counts[key] = …"),
    ("count = 1\ncount |= 2", "`|=` does not work with int"),
    ("same = {1: 2} == {1: 2}", "dict"),
    ("used = {post: 1}", "sizes[key] = …"),
    (
      "used: dict[Walk, int] = {}\nused[post] = 1",
      "a key of this dict is Walk; Post",
    ),
    ("by: dict[int, list[int]] = {}\nby[1] = [1.5]", "list[int]; list[float]"),
    ("by = {k: [] for k in range(3)}", "say what the empty list holds"),
    ("by = {k: {} for k in range(3)}", "say what the empty table holds"),
    ("by = {w.width: 1 for w in post.walks}", "rounding"),
    ("by = {k: 1, **{2: 3}}", "without unpacking"),
    ("by = {k: j for k in range(3) for j in range(2)}", "one `for`"),
  ]);
  refused_below(
    "from typing import Literal",
    &[(
      "counts: dict[Literal['wood', 'steel'], int] = {}\ncounts['shed'] = 2",
      "a key of this dict is; wood",
    )],
  );
  compiles(
    "from typing import Literal",
    "counts: dict[tuple[Literal['wood', 'steel'], int], int] = {}\ncounts['wood', post.number] = 2\ncounts['wood', 1] += 2",
  );
}

/// What would stay from one thing to the next.
#[test]
fn nobody_fills_a_table_of_the_file() {
  let top = "SIZES: dict[int, int] = {1: 3}\ndef add(sizes: dict[int, int]) -> None:\n    sizes[2] = 5\n\n\
             def give() -> dict[int, int]:\n    return {1: 2}";
  refused_below(
    top,
    &[
      ("SIZES[1] = 4", "read-only; counts: dict[str, int]"),
      ("SIZES[1] += 4", "read-only"),
      ("SIZES |= {3: 4}", "read-only; counts: dict[str, int]"),
      ("SIZES.setdefault(1, 4)", "read-only"),
      ("other = SIZES\nother[1] = 4", "read-only"),
      ("other: dict[int, int] = SIZES", "Mapping"),
      ("add(SIZES)", "Mapping"),
      ("all: list[dict[int, int]] = []\nall.append(SIZES)", "Mapping"),
      ("by: dict[int, dict[int, int]] = {}\nby[1] = SIZES", "Mapping"),
      ("all = [SIZES, {1: 2}]\nall[1][3] = 4", "read-only"),
    ],
  );
  compiles(top, "one = give()\none[4] = 5\nadd(one)\nadd({3: 4})");
  for (top, why) in [
    ("SIZES = {k: k for k in range(3)}", "write each table entry out in full"),
    (
      "def size(sizes: dict[int, int] = {}) -> int:\n    return 1\nSIZES = {1: size()}",
      "keep nothing",
    ),
  ] {
    let (_, text) = made(top, "size = SIZES[1]").unwrap_err();
    assert!(text.contains(why), "{text}");
  }
}

/// `| None` in its annotation changes nothing: it is a table of the file.
#[test]
fn nobody_fills_a_table_of_the_file_that_could_be_none() {
  for top in [
    "SIZES: dict[int, int] | None = {}",
    "SIZES: dict[int, int] | None = {1: 3}",
  ] {
    refused_below(
      top,
      &[
        ("SIZES[1] = 5", "read-only; counts: dict[str, int]"),
        ("SIZES[1] += 5", "read-only"),
        ("if SIZES is not None: SIZES[1] = 5", "read-only"),
        ("SIZES |= {1: 5}", "read-only; counts: dict[str, int]"),
        ("SIZES.setdefault(1, 5)", "read-only"),
        ("other = SIZES\nother[1] = 5", "read-only"),
        ("other: dict[int, int] | None = SIZES", "Mapping"),
      ],
    );
  }
}

#[test]
fn a_table_of_the_file_can_say_none() {
  gives_below(
    "SIZES: dict[int, int] | None = {1: 2}\nEMPTY: dict[int, int] | None = {}",
    &[
      ("return 0 if SIZES is None else SIZES[1]", "2"),
      ("return 7 if SIZES is not None else 8", "7"),
      (
        "total = 0\nfor k, v in SIZES.items(): total += k * 10 + v\nreturn total",
        "12",
      ),
      ("return 5 if EMPTY is None else len(EMPTY)", "0"),
    ],
  );
}

#[test]
fn a_new_list_can_hold_mappings() {
  let top = "from collections.abc import Mapping\ndef first(all: list[Mapping[int, int]]) -> int:\n    return all[0][1]\n\n\
             def give(x: int) -> list[Mapping[int, int]]:\n    return [{1: x}]\nSIZES = {1: 9}";
  gives_below(
    top,
    &[
      ("x: list[Mapping[int, int]] = [{1: 2}]\nreturn x[0][1]", "2"),
      (
        "x: list[Mapping[int, int]] = [{1: 2}]\nx = [{1: 3}, {4: 5}]\nreturn x[0][1]",
        "3",
      ),
      (
        "one = {1: 2}\nx: list[Mapping[int, int]] = [one]\none[1] = 6\nreturn x[0][1]",
        "6",
      ),
      (
        "x: list[Mapping[int, int]] = [{1: k} for k in range(3, 5)]\nreturn x[1][1]",
        "4",
      ),
      ("x: list[Mapping[int, int]] = [{1: 2}, SIZES]\nreturn x[1][1]", "9"),
      (
        "x: list[list[Mapping[int, int]]] = [[{1: 2}], []]\nx.append([{1: 8}])\nreturn x[2][0][1]",
        "8",
      ),
      ("x: list[Mapping[int, int]] | None = [{1: 2}]\nreturn len(x)", "1"),
      (
        "x: list[Mapping[int, int]] = [{1: 2}] if post.is_wet else [{1: 2}, {1: 4}]\nreturn x[0][1]",
        "2",
      ),
      (
        "x: dict[int, list[Mapping[int, int]]] = {5: [{1: 2}]}\nx[6] = [{1: 7}]\nreturn x[6][0][1]",
        "7",
      ),
      (
        "x: tuple[list[Mapping[int, int]], int] = ([{1: 2}], 3)\nreturn x[0][0][1]",
        "2",
      ),
      ("return first([{1: 4}]) * 10 + first(give(3))", "43"),
    ],
  );
  refused_below(
    top,
    &[
      (
        "x = [{1: 2}]\none = first(x)",
        "`list[dict[int, int]]` as the type there",
      ),
      (
        "x = [{1: 2}]\ny: list[Mapping[int, int]] = x",
        "`list[dict[int, int]]` as the type there",
      ),
      (
        "x: list[dict[int, int]] = give(1)",
        "`list[Mapping[int, int]]` as the type there",
      ),
      // Otherwise the table of the file could be written through the list.
      (
        "x = [{1: 2}]\ny: list[list[Mapping[int, int]]] = [x]",
        "list[dict[int, int]]",
      ),
      ("x: list[dict[int, int]] = [SIZES]", "list[Mapping[int, int]]"),
    ],
  );
}

/// Whether a loop in a module asks if its dict has changed: it has the stop
/// for it, at any line.
fn asks_for_growth(module: &[u8]) -> bool {
  (0..40).any(|line| {
    // `i32.const`, and the number in parts of seven bits.
    let (mut wanted, mut rest) = (vec![0x41], (Fault::Changed as u32) << 24 | line);
    while rest > 63 {
      wanted.push((rest & 127) as u8 | 128);
      rest >>= 7;
    }
    wanted.push(rest as u8);
    module.windows(wanted.len()).any(|part| part == wanted)
  })
}

/// A rule that fills no dict keeps its module.
#[test]
fn only_a_rule_that_fills_looks_for_growth() {
  let add = "SIZES = {1: 3, 2: 4}\ndef add(one: dict[int, int]) -> None:\n    one[5] = 6\n";
  let loops = "total = 0\nfor k in SIZES: total += k\n";
  for (asks, more) in [
    (false, ""),
    (false, "one = [1, 2]\none[0] = 3\none[1] += 3\n"),
    (false, "one = {k: 1 for k in range(3)}\n"),
    // The write can come after the loop, and in a helper.
    (true, "one = {1: 2}\none[1] = 3\n"),
    (true, "one = {1: 2}\none[1] += 3\n"),
    (true, "one = {1: 2}\none.setdefault(1, 3)\n"),
    (true, "add({1: 2})\n"),
  ] {
    let bytes = made(add, &format!("{loops}{more}return Measured(total)")).unwrap();
    assert_eq!(asks_for_growth(&bytes), asks, "{more}");
    assert_eq!(Yard::open(&bytes).judge(0), "3", "{more}");
  }
}

/// A view and a dict look the same in memory, but a loop reads other parts.
#[test]
fn a_new_dict_never_becomes_a_view() {
  let top =
    "from collections.abc import Mapping\nSIZES = {1: 9}\ndef give(x: dict[int, int]) -> dict[int, int]:\n    return x";
  let new = [
    "{k: v for k, v in d.items()}",
    "{1: 10}",
    "{1: 10} if post.is_wet else {2: 20}",
    "give({k: v for k, v in d.items()})",
    "d",
    "SIZES",
  ];
  for (view, words) in [
    ("values", "the values of dict[int, int]; and this is"),
    ("keys", "the keys of dict[int, int]; and this is"),
    ("items", "the items of dict[int, int]; and this is"),
  ] {
    for one in new {
      let again = format!("d = {{1: 10}}\nx = d.{view}()\nx = {one}");
      let added = format!("d = {{1: 10}}\nx = [d.{view}()]\nx.append({one})");
      let put = format!("d = {{1: 10}}\nx = [d.{view}()]\nx[0] = {one}");
      let all = format!("d = {{1: 10}}\nx = [d.{view}()]\nx = [{one}]");
      let inside = format!("d = {{1: 10}}\nx = {{1: d.{view}()}}\nx[1] = {one}");
      let default = format!("d = {{1: 10}}\nx = {{1: d.{view}()}}\nx.setdefault(2, {one})");
      for lines in [again, added, put, all, inside, default] {
        refused_below(top, &[(&lines, words)]);
      }
    }
  }
  // Nor does a view become a dict.
  refused_below(
    top,
    &[
      ("x = {1: 10}\nx = x.values()", "`x` is dict[int, int]; the values of"),
      ("one = give({1: 2}.values())", "dict[int, int]; the values of"),
      ("x = {1: 2}.values()\nx = {}", "say what the empty table holds"),
      (
        "x = {1: 2}.values() if post.is_wet else {1: 2}",
        "the values of dict[int, int]; the other is dict[int, int]",
      ),
    ],
  );
  gives(&[
    (
      "d = {1: 10}\nx = d.values()\nd = {k: v + 1 for k, v in d.items()}\nx = d.values()\nreturn sum(x)",
      "11",
    ),
    (
      "d = {1: 10}\nx = [d.values()]\nx.append({k: v for k, v in {2: 5}.items()}.values())\nreturn sum(x[1])",
      "5",
    ),
  ]);
}

const TWO: &str = "from collections.abc import Mapping\nSMALL = {1: 9}\nLARGE: dict[int, int] = {1: 20, 2: 30}\n\
                   def pick(big: bool) -> Mapping[int, int]:\n    return LARGE if big else SMALL\n\
                   def fill(one: dict[int, int]) -> int:\n    one[1] = 50\n    return one[1]\n\
                   def size(one: Mapping[int, int] = SMALL, big: bool = True) -> int:\n    if big:\n        one = LARGE\n    return one[1]";

/// Only to read, a name can go from one table to another.
#[test]
fn a_name_changes_its_table() {
  gives_below(
    TWO,
    &[
      ("x = SMALL\nif len(SMALL) == 1: x = LARGE\nreturn x[1]", "20"),
      ("x = SMALL\nif len(SMALL) == 2: x = LARGE\nreturn x[1]", "9"),
      (
        "x = SMALL\ntotal = 0\nfor k in range(3):\n    total = total * 100 + x[1]\n    x = LARGE if k == 0 else SMALL\nreturn total",
        "92009",
      ),
      // The loop goes on over the table that it began with.
      (
        "x = LARGE\ntotal = 0\nfor k in x:\n    total = total * 100 + x[1] + k\n    x = SMALL\nreturn total",
        "2111",
      ),
      ("x, y = SMALL, LARGE\nx, y = y, x\nreturn x[1] * 100 + y[1]", "2009"),
      ("x = SMALL.values()\nx = LARGE.values()\nreturn sum(x)", "50"),
      (
        "x = SMALL\nx = {k: v + 1 for k, v in x.items()}\nreturn x[1] + SMALL[1]",
        "19",
      ),
      ("x = pick(False)\nx = pick(True)\nreturn x[1]", "20"),
      (
        "return size() * 10000 + size(big=False) * 100 + size({1: 7}, False)",
        "200907",
      ),
      // Python sees what is written through the other name.
      (
        "x = SMALL\nd = {1: 2}\nx = d\nd[1] = 5\nreturn x[1] * 10 + fill(d) + x[1]",
        "150",
      ),
      ("x: Mapping[int, int] = {1: 2}\nx = SMALL\nreturn x[1]", "9"),
    ],
  );
  let (_, stop) = made(
    TWO,
    "x = SMALL\nd = {1: 2}\nx = d\nfor k in x: d[k + 1] = 1\nreturn Measured(1)",
  )
  .map(|bytes| ((), Yard::open(&bytes).judge(0)))
  .unwrap();
  assert_eq!(stop, "stops: changed");
  refused_below(
    TWO,
    &[
      ("x = SMALL\nx = 5", "`x` is Mapping[int, int] since line; this is int"),
      (
        "x = SMALL.values()\nx = {k: v for k, v in SMALL.items()}",
        "the values of Mapping[int, int] since line; this is dict[int, int]",
      ),
    ],
  );
}

/// A name that can hold a table of the file is never one to write through.
#[test]
fn nobody_writes_through_a_name_that_changes_its_table() {
  let read = "read-only";
  let first = "`x` is dict[int, int] since line; Start it with `x: Mapping[int, int] = …`";
  let mapping = "dict[int, int], and this is Mapping[int, int]";
  refused_below(
    TWO,
    &[
      ("x = SMALL\nif post.is_wet: x = {1: 4}\nx[1] = 7", read),
      ("x = SMALL\nx = {1: 4}\nx[1] += 7", read),
      ("x = SMALL\nx = {1: 4}\nx |= {2: 7}", read),
      ("x = SMALL\nx = {1: 4}\nx.setdefault(2, 7)", read),
      ("x = SMALL\nx = {1: 4}\ny = x\ny[1] = 7", read),
      ("x = SMALL\nx = {1: 4}\none = fill(x)", mapping),
      ("if post.is_wet:\n    x = SMALL\nelse:\n    x = {1: 4}\nx[1] = 7", read),
      (
        "if post.is_wet:\n    x = {1: 4}\n    x[1] = 7\nelse:\n    x = SMALL",
        first,
      ),
      ("x = {1: 4}\nx[1] = 7\nif post.is_wet: x = SMALL", first),
      ("x = {1: 4} if post.is_wet else SMALL\nx[1] = 7", read),
      ("x = {1: 4}\nfor k in range(3):\n    x[1] = k\n    x = SMALL", first),
      ("x = SMALL\nfor k in range(3):\n    x = {1: 4}\n    x[1] = k", read),
      ("x = SMALL\nfor x in [{1: 4}]: x[1] = 7", read),
      ("for x in [{1: 4}, SMALL]: x[1] = 7", read),
      ("x, n = SMALL, 1\nx, n = {1: 4}, 2\nx[1] = 7", read),
      (
        "x = None\nif post.is_wet:\n    x = SMALL\nelse:\n    x = {1: 4}\nx[1] = 7",
        read,
      ),
      (
        "x = None\nif post.is_wet:\n    x = {1: 4}\n    x[1] = 7\nelse:\n    x = SMALL",
        "this is Mapping[int, int]",
      ),
      ("x = (SMALL, 1)\nx = ({1: 4}, 1)\nx[0][1] = 7", read),
      ("x = [SMALL]\nx = [{1: 4}]\nx[0][1] = 7", read),
      ("by = {1: {1: 4}}\nby.get(2, SMALL)[1] = 7", read),
      ("by = {1: {1: 4}}\nby.setdefault(2, SMALL)[1] = 7", mapping),
      ("x = pick(True)\nx[1] = 7", read),
      ("one = fill(pick(True))", mapping),
    ],
  );
  for (top, why) in [
    (
      "def add(one: dict[int, int] = SMALL) -> int:\n    one[1] = 7\n    return 1",
      mapping,
    ),
    (
      "def add(one: Mapping[int, int] = SMALL) -> int:\n    one = {1: 4}\n    one[1] = 7\n    return 1",
      read,
    ),
  ] {
    let (_, text) = made(&format!("{TWO}\n{top}"), "one = add()").unwrap_err();
    assert!(text.contains(why), "{text}");
  }
}

#[test]
fn a_parameter_that_could_be_none_says_what_to_write() {
  let top = "from collections.abc import Mapping\nSIZES = {1: 9}\n\
             def many(all: list[Mapping[int, int]] | None) -> int:\n    return 0 if all is None else len(all)\n\
             def add(one: dict[int, int] | None) -> int:\n    return 1";
  let words = "`list[dict[int, int]] | None` as the type there";
  refused_below(
    top,
    &[
      ("x = [{1: 2}]\none = many(x)", words),
      ("x = [{1: 2}]\ny: list[Mapping[int, int]] | None = x", words),
      ("x = [{1: 2}] if post.is_wet else None\none = many(x)", words),
      ("one = add(SIZES)", "Take it as `Mapping[…]`"),
    ],
  );
  gives_below(top, &[("return many([{1: 2}, SIZES]) + many(None)", "2")]);
}

/// Run with `cargo test -p loxodrome-compiler time_dict -- --ignored
/// --nocapture`.
#[test]
#[ignore = "local timing of a warm module"]
fn time_dict() {
  for (keys, writes) in [(10, 10_000), (100, 10_000), (1_000, 10_000), (4_000, 4_000)] {
    let bytes = made(
      "",
      &format!(
        "counts: dict[int, int] = {{}}\nfor i in range({writes}): counts[i % {keys}] = counts.get(i % {keys}, 0) + 1\nreturn Measured(len(counts))"
      ),
    )
    .unwrap();
    let mut yard = Yard::open(&bytes);
    let mut times = [std::time::Duration::ZERO; 5];
    for elapsed in &mut times {
      let start = std::time::Instant::now();
      assert_eq!(yard.judge(0), keys.to_string());
      *elapsed = start.elapsed();
    }
    times.sort();
    eprintln!("{writes} counts of {keys} keys: median {:?}", times[2]);
  }
}
