//! Fixed tables in a park rule.

use super::{KINDS, Yard, compiles, gives, gives_below, made, made_with, refused, written};

#[test]
fn a_table_keeps_the_type_of_its_values() {
  gives_below(
    r#"WIDTHS = {"wood": mm(900), "steel": mm(700)}"#,
    &[
      ("WIDTHS[post.made_of]", "900000 um"),
      ("WIDTHS.get(post.words, mm(500))", "500000 um"),
      ("post.made_of in WIDTHS", "true"),
      ("post.words not in WIDTHS", "true"),
      ("len(WIDTHS)", "2"),
      ("WIDTHS.get(post.words) is None", "true"),
      (
        "width = WIDTHS.get(post.made_of)\nreturn width if width is not None else mm(0)",
        "900000 um",
      ),
      ("int(WIDTHS[post.words].count(\"mm\"))", "stops: key"),
      ("{1: post.walk}[1].pace", "70"),
      ("{1: [3, 4]}[1][0]", "3"),
      ("{1: (post.walk, mm(7))}[1][1]", "7000 um"),
      ("{1: None, 2: 4}.get(1, 8) is None", "true"),
      ("{1: None, 2: 4}.get(3) is None", "true"),
      ("{1: 2}.get(1, n(1) // n(0))", "gap: arithmetic"),
      ("sizes: dict[str, int] = {}\nreturn sizes.get('shed', 7)", "7"),
      ("{1: True}.get(1, False)", "true"),
      ("sizes: dict[int, int] = {}\nif sizes: return 1\nreturn 0", "0"),
      ("bool({1: 3})", "true"),
      (
        "if post.words: sizes = {1: 3}\nelse: sizes = {1: 3}\nreturn sizes[1]",
        "3",
      ),
      ("{1: 0.25}[1] == post.share", "true"),
    ],
  );
}

#[test]
fn only_whole_numbers_and_bools_share_numeric_keys() {
  gives(&[
    ("{1: 3}[True]", "3"),
    ("{False: 7}[0]", "7"),
    ("1 in {True: 7}", "true"),
    ("False in {0: 1}", "true"),
    ("{False: 4, True: 9}.get(2, 8)", "8"),
    ("{('wood', True): 4}[post.made_of, 1]", "4"),
    ("(1, 'shed') in {(True, 'shed'): 5}", "true"),
    ("{9007199254740993: 4}.get(9007199254740992, 5)", "5"),
    ("{-1: 5, 1: 8}[-1]", "5"),
  ]);
}

#[test]
fn loops_keep_the_order_on_the_page() {
  gives_below(
    "SIZES = {3: 7, 1: 9, 2: 4}",
    &[
      ("total = 0\nfor k in SIZES: total = total * 10 + k\nreturn total", "312"),
      (
        "total = 0\nfor k in SIZES.keys(): total = total * 10 + k\nreturn total",
        "312",
      ),
      (
        "total = 0\nfor v in SIZES.values(): total = total * 10 + v\nreturn total",
        "794",
      ),
      (
        "total = 0\nfor k, v in SIZES.items(): total = total * 100 + k * 10 + v\nreturn total",
        "371924",
      ),
      (
        "total = 0\nfor k in range(4): total = total * 10 + SIZES.get(k, 0)\nreturn total",
        "947",
      ),
      (
        "table = {1: (mm(9), 3)}\nfor k, (width, n) in table.items(): return width * n\nreturn mm(0)",
        "27000 um",
      ),
    ],
  );
}

#[test]
fn a_table_can_live_with_the_words_of_a_project() {
  let words = "from collections.abc import Mapping\nSIZES: Mapping[str, int] = {'shed': 5}";
  let rule = written("from words import SIZES", "return Measured(SIZES['shed'])");
  let bytes = made_with(&[("rules.some", &rule), ("kinds", KINDS), ("words", words)]).unwrap();
  assert_eq!(Yard::open(&bytes).judge(0), "5");
  gives_below(
    "from typing import Literal\nSIZES: dict[Literal['wood', 'steel'], int] = {'wood': 7, 'steel': 5}",
    &[("SIZES[post.made_of]", "7")],
  );
  gives_below(
    "from collections.abc import Mapping\ndef width(t: Mapping[str, int | None]) -> int | None:\n    return t['wood']",
    &[("width({'wood': 1}) == 1", "true")],
  );
  let (_, why) = made("from typing import Final\nSIZES: Final = {1: 2}", "size = SIZES[1]").unwrap_err();
  assert!(why.contains("Mapping"), "{why}");
  compiles("WIDTHS: dict[str, Length] = {}", "width = WIDTHS.get('shed', mm(900))");
}

#[test]
fn tables_are_fixed_and_unambiguous() {
  refused(&[
    (
      "t = {1: []}  # here\nx = t[1]\nx.append(5)\nz = list(t[1])\nz.append(3)\nreturn Measured(z[0])",
      "say what",
    ),
    (
      "note: str | None = post.words if post.words else None\nx = {'wood': 7}.get(note)",
      "is not None",
    ),
    ("sizes = {**other}", "write each table entry"),
    ("sizes = {i: i for i in range(3)}", "comprehension"),
    ("sizes = {1: 3}\nsizes |= {2: 5}", "read-only"),
    ("sizes = {}", "empty table; dict[str, int]"),
    ("sizes = {True: 3, 1: 4}", "same key"),
    ("sizes = {(False, 2): 3, (0, 2): 4}", "same key"),
    ("sizes = {'shed': 3, 'shed': 3}", "same key"),
    ("sizes = {1.0: 3}", "rounding"),
    ("sizes = {(mm(5), 2): 3}", "rounding"),
    ("sizes = {post: 3}", "keys"),
    ("size: int = {1: 3}.get(1)", "None"),
    ("size: int = {1: True}[1]", "True or False"),
    ("size: float = {1: 3}.get(1, 5)", "whole number"),
    ("sizes: dict[float, int] = {}", "rounding"),
    ("sizes = {1: 3, 2: 4.0}", "one type; int; float"),
    ("sizes = {1: 3}\nx = sizes[1.0]", "rounding"),
    ("sizes = {1: 3}\nx = post in sizes", "keys"),
    ("sizes = {1: 3}\nx = sizes.get(1, 2.0)", "int; float"),
    ("sizes = {1: 3}\nsizes[1] = 5", "read-only"),
    ("sizes = {1: 3}\nsizes[1] += 5", "read-only"),
    ("sizes = {1: 3}\nsizes = {2: 4}", "read-only"),
    ("sizes = {1: 3}\nother = sizes\nother.update({2: 5})", "read-only"),
    ("sizes = {1: 3}\nsizes.clear()", "read-only"),
  ]);
  for change in [
    "OLD = SIZES.pop(1)",
    "IGNORED = change(SIZES)",
    "SIZES[1] = 4",
    "SIZES.clear()",
    "def change() -> int:\n    SIZES[1] = 4\n    return 0\nOLD = change()",
    "def change() -> int:\n    return SIZES.pop(1)\ndef run() -> int:\n    return change()\nOLD = run()",
  ] {
    let (_, why) = made(&format!("SIZES = {{1: 3}}\n{change}"), "size = SIZES[1]").unwrap_err();
    assert!(why.contains("table"), "{change}: {why}");
  }
  assert!(made("SIZES = {1: ([2], 3)}", "sizes = SIZES").is_err());
  assert!(made("SIZES = {1: 3}", "other = SIZES\nother[1] = 5").is_err());
}

/// Run with `cargo test -p loxodrome-compiler time_table -- --ignored
/// --nocapture`.
#[test]
#[ignore = "local timing of a warm module"]
fn time_table() {
  let entries = (0..200).map(|i| format!("{i}: {i}")).collect::<Vec<_>>().join(", ");
  let bytes = made(
    &format!("SIZES = {{{entries}}}"),
    "total = 0\nfor i in range(10000): total += SIZES[i % 200]\nreturn Measured(total)",
  )
  .unwrap();
  let mut yard = Yard::open(&bytes);
  assert_eq!(yard.judge(0), "995000");
  let mut times = [std::time::Duration::ZERO; 11];
  for elapsed in &mut times {
    let start = std::time::Instant::now();
    assert_eq!(yard.judge(0), "995000");
    *elapsed = start.elapsed();
  }
  times.sort();
  eprintln!("{} bytes, median {:?} for 10,000 lookups", bytes.len(), times[5]);
}
