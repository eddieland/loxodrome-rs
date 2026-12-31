//! What a loop goes through.

use super::{gives, gives_below, refused, refused_below};

/// The values of a loop as one number in base 100, each with 50 added.
fn seen(list: &str) -> String {
  format!("all = 0\nfor one in {list}:\n    all = 100 * all + 50 + one\nreturn all")
}

#[track_caller]
fn goes_through(cases: &[(&str, &[i64])]) {
  let cases: Vec<(String, String)> = cases
    .iter()
    .map(|(list, all)| {
      (
        seen(list),
        all.iter().fold(0, |sum, one| 100 * sum + 50 + one).to_string(),
      )
    })
    .collect();
  let cases: Vec<(&str, &str)> = cases.iter().map(|(case, all)| (case.as_str(), all.as_str())).collect();
  gives(&cases);
}

#[test]
fn a_function_of_the_file_hides_the_one_of_python() {
  let top = "def range(count: int) -> list[int]:\n    return [count, 7]\n";
  gives_below(
    top,
    &[("sum(range(n(3)))", "10"), ("sum(i for i in range(n(3)))", "10")],
  );
  let shift = "def shift(range: int) -> int:\n    return sum(i for i in range(3))  # here\n";
  refused_below(shift, &[("a = shift(1)", "`range` is a value here, not a function")]);
}

#[test]
fn a_range_ends_before_its_end() {
  goes_through(&[
    ("range(n(3))", &[0, 1, 2]),
    ("range(n(0))", &[]),
    ("range(n(-3))", &[]),
    ("range(n(2), 5)", &[2, 3, 4]),
    ("range(n(5), 2)", &[]),
    ("range(n(0), 7, 3)", &[0, 3, 6]),
    ("range(n(0), 6, 3)", &[0, 3]),
    ("range(n(5), 0, -2)", &[5, 3, 1]),
    ("range(n(4), 0, -2)", &[4, 2]),
    ("range(n(0), 4, -1)", &[]),
    ("reversed(range(n(0), 7, 3))", &[6, 3, 0]),
    ("list(range(n(3)))[1:]", &[1, 2]),
  ]);
  refused(&[
    (
      "for i in range(1, 5, 0):  # here\n    pass",
      "the step of a compiled rule is a number such as 2 or -1",
    ),
    (
      "for i in range(1, 5, post.number):  # here\n    pass",
      "the step of a compiled rule is a number",
    ),
    (
      "for i in range(1.5):  # here\n    pass",
      "a range ends with int, and this is float",
    ),
    (
      "for i in range(mm(1), 2):  # here\n    pass",
      "a range starts with int, and this is Length",
    ),
  ]);
}

#[test]
fn a_loop_goes_through_a_list_or_a_tuple() {
  goes_through(&[
    ("[n(3), 1]", &[3, 1]),
    ("(n(3), 1)", &[3, 1]),
    ("reversed([n(3), 1])", &[1, 3]),
    ("[i * 2 for i in range(3)]", &[0, 2, 4]),
    ("[i for i in range(6) if i % 2 == 0 and i > 0]", &[2, 4]),
    ("[walk.pace - 70 for walk in post.walks]", &[0, 0, -20, 20]),
  ]);
  refused(&[
    (
      "for i in 3:  # here\n    pass",
      "a loop goes through a list or a range, and this is int",
    ),
    (
      "for i in post:  # here\n    pass",
      "a loop goes through a list or a range, and this is Post",
    ),
    (
      "for i in post.words:  # here\n    pass",
      "compare two texts with `part in text`",
    ),
    (
      "for i in (j for j in range(3)):  # here\n    pass",
      "put this in square brackets",
    ),
    (
      "for i in enumerate([1], 2, 3):  # here\n    pass",
      "only after `in`, or as `list(enumerate(…))`",
    ),
    (
      "for a, b in [1, 2]:  # here\n    pass",
      "there are several names for one value, int",
    ),
  ]);
}

#[test]
fn a_loop_sees_what_it_adds_to_its_list() {
  gives(&[(
    "all = [n(1)]\nfor one in all:\n    if len(all) < 4:\n        all.append(one * 2)\nreturn sum(all)",
    "15",
  )]);
}

#[test]
fn counting_begins_where_it_is_told() {
  goes_through(&[
    ("[10 * i + one for i, one in enumerate([n(3), 1])]", &[3, 11]),
    ("[10 * i + one for i, one in enumerate([n(3), 1], 1)]", &[13, 21]),
    ("[10 * i + one for i, one in enumerate([n(3), 1], start=2)]", &[23, 31]),
  ]);
  refused(&[
    (
      "for i, a in enumerate([1], begin=2):  # here\n    pass",
      "`enumerate` takes a list and `start=`",
    ),
    (
      "for i, a in enumerate([1], start=1.5):  # here\n    pass",
      "the start is int, and this is float",
    ),
  ]);
}

#[test]
fn lists_side_by_side_end_with_the_shortest() {
  goes_through(&[
    ("[10 * a + b for a, b in zip([n(1), 2, 3], [4, 5])]", &[14, 25]),
    ("[10 * a + b for a, b in zip([n(1)], [4, 5])]", &[14]),
    (
      "[10 * a + b for a, b in zip([n(1), 2], range(2), strict=True)]",
      &[10, 21],
    ),
    ("[a + b + c for a, b, c in zip([n(1), 2], [3, 4], [5, 6])]", &[9, 12]),
  ]);
  gives(&[
    (
      "sum(a + b for a, b in zip([n(1), 2], [3], strict=True))",
      "stops: unequal",
    ),
    (
      "sum(a + b for a, b in zip([n(1)], [3, 4], strict=True))",
      "stops: unequal",
    ),
    ("sum(a + b for a, b in zip([n(1)], [3, 4], strict=False))", "4"),
  ]);
  refused(&[
    (
      "for a in zip([1], [2], strict=1):  # here\n    pass",
      "`strict=True` or `strict=False`",
    ),
    (
      "for a in zip(zip([1], [2], strict=True), [3]):  # here\n    pass",
      "a compiled rule has `zip(…, strict=True)` only outside",
    ),
    (
      "for a in reversed(zip([1], [2])):  # here\n    pass",
      "only a list or a range can be turned round",
    ),
  ]);
}

#[test]
fn a_name_in_a_list_does_not_leave_its_brackets() {
  gives(&[
    ("i = 7\na = [i for i in range(3)]\nreturn i", "7"),
    ("i = 7\na = sum(i for i in range(3))\nreturn 10 * i + a", "73"),
    ("i = 7\nfor i in range(3):\n    pass\nreturn i", "2"),
  ]);
  refused(&[("a = [i for i in range(3)]\nb = i", "there is no `i`")]);
}

#[test]
fn a_part_is_looked_for_in_a_list() {
  gives(&[
    ("n(2) in [1, 2]", "true"),
    ("n(3) in [1, 2]", "false"),
    ("n(3) not in (1, 2)", "true"),
    ("n(4) in range(0, 9, 2)", "true"),
    ("n(5) in range(0, 9, 2)", "false"),
    ("post.walk in post.walks", "true"),
    ("mm(3) in [mm(1), mm(3)]", "true"),
    ("n(1) in [i for i in range(0)]", "false"),
  ]);
  refused(&[
    ("a = mm(3) in [1, 2]", "Length cannot be compared with int"),
    ("a = 1 in 3", "int"),
    ("a = 1 < 2 in [3]", "write `in` as a comparison of its own"),
  ]);
}
