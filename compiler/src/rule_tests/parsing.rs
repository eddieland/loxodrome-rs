//! Which sentences of Python a rule has, and what to write in place of others.

use super::{compiles, gives, gives_below, made, refused, refused_below};

#[test]
fn signs_bind_as_in_python() {
  gives(&[
    ("2 + 3 * 4", "14"),
    ("(2 + 3) * 4", "20"),
    ("10 - 4 - 3", "3"),
    ("100 // 10 // 5", "2"),
    ("2 * 7 % 4", "2"),
    ("-7 // 2", "-4"),
    ("-n(7) // 2", "-4"),
    ("n(7) - -1", "8"),
    ("not 1 == 2", "true"),
    ("n(1) == 1 or n(1) == 1 and n(1) == 2", "true"),
    ("not n(1) == 1 or n(2) == 2", "true"),
    ("1 if n(1) == 1 else 2 if n(1) == 1 else 3", "1"),
    ("(1 if n(1) == 2 else 2) + 1", "3"),
    ("1 + 1 if n(1) == 2 else 2 + 2", "4"),
  ]);
}

#[test]
fn a_word_that_no_rule_needs_is_refused_with_another_way() {
  refused(&[
    (
      "assert post.is_wet",
      "a rule ends with a value or with `raise NoVerdict(…)`",
    ),
    ("del post", "nothing has to be deleted"),
    ("global post", "keep nothing from one thing to the next"),
    ("with post:  # here\n    pass", "a rule has nothing to open"),
    (
      "try:  # here\n    pass",
      "a missing value ends the rule by itself, with the reason",
    ),
    ("a = await post", "a rule has nothing to wait for"),
    ("yield 1", "return a list"),
    ("class Inner:  # here\n    pass", "classes stand at the top of a schema"),
    ("import math", "import at the top of the file"),
    (
      "def inner() -> int:  # here\n    return 1",
      "write this function at the top of the file",
    ),
    ("a = 2 ** 3", "a compiled rule has no powers: write `x * x`"),
    ("a = 2 @ 3", "@"),
    ("a = 2 & 3", "the line should end here. Here is `&`"),
    ("a = ~2", "~"),
    ("(a := 3)", ":="),
    ("a = {1, 2}", "a set has no order, so use a list"),
    ("a = eval(\"1\")", "a compiled rule knows no function `eval`"),
    (
      "setattr(post, \"load\", 1)",
      "a compiled rule knows no function `setattr`",
    ),
    ("a = [1, 2, 3][::2]", "a compiled rule has only `[a:b]` and `[::-1]`"),
    ("a = b = 1", "give each name its value in a line of its own"),
    ("a: int", "give it a value at once"),
    ("a = len(*[1])", "write the values one by one"),
    ("for i in range(3):\n    pass\nelse:  # here\n    pass", "else"),
    (
      "match post:  # here\n    case 1:\n        pass",
      "the line should end here. Here is `post`",
    ),
  ]);
}

#[test]
fn a_call_names_each_value_once() {
  let top = "def wide(a: int, b: int = 2) -> int:\n    return 10 * a + b\n";
  gives_below(
    top,
    &[
      ("wide(1)", "12"),
      ("wide(1, 3)", "13"),
      ("wide(b=4, a=1)", "14"),
      ("wide(1, b=5)", "15"),
      ("wide(\n  1,\n  6,\n)", "16"),
    ],
  );
  for (call, words) in [
    ("wide()", "`wide` needs `a`"),
    ("wide(1, 2, 3)", "`wide` takes 2 values, and here are 3"),
    ("wide(1, a=2)", "`a` is there twice"),
    ("wide(a=1, a=2)", "this value is there twice"),
    ("wide(a=1, 2)", "values with a name come last"),
    ("wide(1, c=2)", "`wide` has no `c`"),
    ("wide(1, mm(1))", "int"),
  ] {
    refused_below(top, &[(&format!("a = {call}"), words)]);
  }
}

#[test]
fn a_function_says_what_it_takes_and_returns() {
  for (top, words) in [
    (
      "def one(a):  # here\n    return 1\n",
      "say what `a` is, such as `a: Length`",
    ),
    (
      "def one(a: int = 1, b: int) -> int:  # here\n    return 1\n",
      "parameters with a default come last",
    ),
    (
      "def one(**a: int) -> int:  # here\n    return 1\n",
      "a compiled rule has no `**`: name each argument",
    ),
    (
      "def one(*a: int) -> int:  # here\n    return 1\n",
      "a compiled rule takes no `*` with a name",
    ),
    ("from kinds import *  # here\n", "name what the file uses"),
  ] {
    let Err((_, text)) = made(top, "a = one(1)") else {
      panic!("compiled: {top}")
    };
    assert!(text.contains(words), "{top}{text}");
  }
}

#[test]
fn a_value_with_a_name_may_come_after_a_default() {
  let top = "def one(*, a: int = 1, b: int) -> int:\n    return 10 * a + b\n";
  gives_below(top, &[("one(b=2)", "12"), ("one(b=2, a=3)", "32")]);
  refused_below(top, &[("a = one(a=3)", "`one` needs `b`")]);
}

#[test]
fn only_names_can_get_a_value() {
  gives(&[
    ("a, b = 1, 2\na, b = b, a\nreturn 10 * a + b", "21"),
    ("(a, b), c = (1, 2), 3\nreturn 100 * a + 10 * b + c", "123"),
    ("first, *rest = [n(1), 2, 3]\nreturn 10 * first + len(rest)", "12"),
    ("*rest, last = [n(1), 2, 3]\nreturn 10 * last + len(rest)", "32"),
    ("a = 1\na += 2\na *= 5\na -= 1\na //= 3\nreturn a", "4"),
    ("a, b = [n(1), 2, 3]\nreturn a", "stops: count"),
    ("a, b, *c = [n(1)]\nreturn a", "stops: count"),
  ]);
  refused(&[
    ("a, b = 1, 2, 3", "here are 3 values and 2 of them named"),
    ("a, a = 1, 2", "`a` is there twice"),
    ("*a, *b = [1, 2]", "only one name can have a `*`"),
    ("post.load = 3", "a rule changes nothing on the map"),
    ("3 = 1", "only names can stand here"),
    ("a = 1\na = mm(1)", "`a` is int since line"),
    ("a = 1\na = 1.5", "Start it as a float, such as `a = 0.0`"),
  ]);
}

#[test]
fn a_file_may_be_nested_only_so_deep() {
  let nested = |depth: usize| format!("a = {}1{}", "(".repeat(depth), ")".repeat(depth));
  compiles("", &nested(20));
  refused(&[(&nested(300), "this is nested too deeply")]);
  let added = |parts: usize| format!("a = 1{}", " + 1".repeat(parts));
  compiles("", &added(100));
  refused(&[(&added(1000), "this has too many parts. Use a list and `sum`")]);
  let cases = |more: usize| {
    format!(
      "if post.is_wet:\n    pass\n{}",
      "elif post.is_wet:\n    pass\n".repeat(more)
    )
  };
  compiles("", &cases(20));
  let Err((_, text)) = made("", &cases(100)) else {
    panic!("compiled")
  };
  assert!(text.contains("this has too many cases"), "{text}");
}

#[test]
fn a_generator_stands_in_brackets_of_its_own() {
  gives(&[
    ("sum(i for i in range(4))", "6"),
    ("sum(i for i in range(4) if i % 2 == 1)", "4"),
    ("len([i for i in range(4)])", "4"),
    ("sum((i for i in range(4)), 1)", "7"),
  ]);
  refused(&[
    ("a = sum(i for i in range(4), 1)", "in brackets of its own"),
    (
      "a = [i for i in range(4) for j in range(4)]",
      "a compiled rule has one `for` and one `if` in here",
    ),
    (
      "a = [i for i in range(4) if i if i]",
      "a compiled rule has one `for` and one `if` in here",
    ),
  ]);
}

#[test]
fn a_value_at_the_top_of_a_file_never_changes() {
  gives_below(
    "FAR = mm(3)\nWAYS = (1, 2)\nMINUS = -4\n",
    &[
      ("FAR", "3000 um"),
      ("WAYS[1]", "2"),
      ("MINUS", "-4"),
      ("FAR = 7\nreturn FAR", "7"),
    ],
  );
  for top in ["ALL = [1, 2]  # here\n", "ALL = {1: 2}  # here\n"] {
    let Err((_, text)) = made(top, "a = ALL") else {
      panic!("compiled: {top}")
    };
    assert!(text.contains("keep nothing from one thing to the next"), "{text}");
  }
  let Err((_, text)) = made("A = 1\nA = 2\n", "a = A") else {
    panic!("compiled")
  };
  assert!(text.contains("`A` is there already"), "{text}");
}
