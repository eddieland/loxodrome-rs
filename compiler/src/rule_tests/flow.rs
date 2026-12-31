//! Statements: which way a rule takes, and where it has to end.

use super::{gives, gives_below, refused, refused_below};

#[test]
fn the_first_case_that_holds_is_taken() {
  let ways = |number: i32| {
    format!(
      "a = n({number})\nif a < 1:\n    return 1\nelif a < 2:\n    return 2\nelif a < 2:\n    return 3\nelse:\n    return 4"
    )
  };
  gives(&[(&ways(0), "1"), (&ways(1), "2"), (&ways(2), "4")]);
}

#[test]
fn a_loop_can_be_left_and_a_round_skipped() {
  gives(&[
    (
      "a = 0\nfor i in range(9):\n    if i == 3:\n        break\n    a += i\nreturn a",
      "3",
    ),
    (
      "a = 0\nfor i in range(4):\n    if i == 2:\n        continue\n    a += i\nreturn a",
      "4",
    ),
    ("a = 0\nwhile a < 5:\n    a += 2\nreturn a", "6"),
    (
      "a = 0\nwhile True:\n    a += 1\n    if a == 4:\n        break\nreturn a",
      "4",
    ),
    // Only the inner loop is left.
    (
      "a = 0\nfor i in range(3):\n    for j in range(3):\n        if j == 1:\n            break\n        a += 1\nreturn a",
      "3",
    ),
    (
      "a = 0\nwhile a < 9:\n    a += 1\n    if a < 5:\n        continue\n    break\nreturn a",
      "5",
    ),
  ]);
  refused(&[
    ("break", "this stands in no loop"),
    ("continue", "this stands in no loop"),
    ("for i in range(3):\n    pass\nbreak", "this stands in no loop"),
  ]);
}

#[test]
fn a_loop_without_end_uses_up_the_steps() {
  gives(&[("a = 0\nwhile a >= 0:\n    a = 1 - a\nreturn a", "stops: steps")]);
}

#[test]
fn a_function_returns_on_every_way() {
  for body in [
    "    if a == 1:\n        return 1\n",
    "    for i in range(a):\n        return i\n",
    "    while a == 1:\n        return 1\n",
    "    while True:\n        break\n",
    "    pass\n",
  ] {
    let top = format!("def one(a: int) -> int:  # here\n{body}");
    refused_below(&top, &[("a = one(1)", "`one` can come to its end without `return`")]);
  }
  gives_below(
    "def one(a: int) -> int:\n    if a == 1:\n        return 10\n    else:\n        raise NoVerdict(\"missing_link\", \"ladder\")\n\n\
     def two(a: int) -> int:\n    while True:\n        a += 1\n        if a > 4:\n            return a\n",
    &[("one(1)", "10"), ("one(2)", "gap: missing_link"), ("two(1)", "5")],
  );
}

#[test]
fn a_line_that_does_nothing_is_a_mistake() {
  refused(&[
    ("post.load", "this line does nothing with its value"),
    ("1 + 1", "this line does nothing with its value"),
    ("Measured(1)", "this value is lost. Write `return` before it"),
    ("NoVerdict(\"missing_link\", \"ladder\")", "write `raise` before it"),
  ]);
}

#[test]
fn a_rule_raises_only_a_gap_with_a_known_reason() {
  gives(&[
    ("raise NoVerdict(\"missing_value\", \"ladder\")", "gap: missing_value"),
    ("raise NoVerdict(\"too_short\", post)", "gap: too_short"),
    ("raise NoVerdict(\"not_in_data\", post)", "gap: not_in_data"),
    ("raise NoVerdict(\"arithmetic\", post)", "gap: arithmetic"),
    ("raise NoVerdict(\"cannot_measure\", post)", "gap: cannot_measure"),
  ]);
  refused(&[
    ("raise ValueError(\"no\")", "a rule raises only `NoVerdict("),
    (
      "raise NoVerdict(\"lost\", \"ladder\")",
      "NoVerdict needs one of these reasons: missing_value",
    ),
    (
      "raise NoVerdict(\"too_short\", 3)",
      "name what is missing with a text or a thing",
    ),
  ]);
}

#[test]
fn a_function_does_not_call_itself() {
  let top = "def one(a: int) -> int:\n    return two(a)\n\ndef two(a: int) -> int:\n    return one(a)  # here\n";
  let Err((_, text)) = super::made(top, "a = one(1)") else {
    panic!("compiled")
  };
  assert!(
    text.contains("calls itself. A compiled rule needs a loop here"),
    "{text}"
  );
}

#[test]
fn a_list_is_shared_and_not_copied() {
  gives(&[
    ("a = [n(1)]\nb = a\nb.append(2)\nreturn len(a)", "2"),
    (
      "a = [n(1)]\nb = a + [2]\nb.append(3)\nreturn 10 * len(a) + len(b)",
      "13",
    ),
    ("a = [n(1), 2]\nb = a[:]\nb.append(3)\nreturn len(a)", "2"),
    ("a = [n(1), 2]\na[0] = 5\nreturn a[0]", "5"),
  ]);
  gives_below(
    "def more(all: list[int]) -> int:\n    all.append(7)\n    return 0\n",
    &[("a = [n(1)]\nb = more(a)\nreturn len(a) + b", "2")],
  );
}

#[test]
fn an_empty_list_says_what_it_holds() {
  gives(&[
    ("a: list[int] = []\nreturn len(a)", "0"),
    ("a = []\na.append(n(4))\nreturn a[0]", "4"),
  ]);
  refused(&[
    (
      "a = []  # here\nfor i in a:\n    b = i",
      "say what the list `a` holds, such as `a: list[Length] = []`",
    ),
    (
      "a: list[int] = []\na.append(mm(1))",
      "this list holds int, and this is Length",
    ),
  ]);
}

#[test]
fn a_name_keeps_the_type_that_it_began_with() {
  refused(&[
    ("a = None\nb = a + 1", "None"),
    ("a: int = mm(1)", "int"),
    (
      "a: int = 1.5",
      "`round(…)`, `floor(…)` and `int(…)` give a whole number",
    ),
  ]);
  // What `c` holds is known only after two rounds.
  gives(&[(
    "a = None\nb = None\nc = None\nfor i in range(n(4)):\n    c = b\n    b = a\n    a = i\nif c is None:\n    return 9\nreturn c",
    "1",
  )]);
  gives(&[(
    "a: Length | None = None\nfor i in range(3):\n    if a is None or mm(i) > a:\n        a = mm(i)\nif a is None:\n    return 0\nreturn int(a.count(\"mm\"))",
    "2",
  )]);
}
