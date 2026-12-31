//! Functions: those of Python that a rule has, those of `loxodrome.rules`, and
//! its own.

use super::yard::Yard;
use super::{gives, gives_below, made, refused, refused_below};

#[test]
fn a_half_is_rounded_to_the_even_number() {
  gives(&[
    ("round(x(0.5))", "0"),
    ("round(x(1.5))", "2"),
    ("round(x(2.5))", "2"),
    ("round(x(-1.5))", "-2"),
    ("round(x(2.6))", "3"),
    ("floor(x(-1.5))", "-2"),
    ("ceil(x(-1.5))", "-1"),
    ("ceil(x(1.2))", "2"),
    ("int(x(-1.7))", "-1"),
    ("int(x(1.7))", "1"),
    ("round(n(7))", "7"),
    ("int(True) + int(n(1) == 2)", "1"),
    ("floor(x(1e19))", "stops: whole"),
  ]);
}

#[test]
fn a_function_of_python_takes_what_it_takes_there() {
  gives(&[
    ("abs(n(-3))", "3"),
    ("abs(n(3))", "3"),
    ("abs(x(-0.5)) == 0.5", "true"),
    ("abs(n(-9223372036854775807) - 1)", "stops: whole"),
    ("float(n(3)) == 3.0", "true"),
    ("sqrt(x(6.25)) == 2.5", "true"),
    ("sqrt(n(16)) == 4.0", "true"),
    ("bool(n(0))", "false"),
    ("bool(n(2))", "true"),
    ("len((1, 2, 3))", "3"),
    ("len(post.walks)", "4"),
  ]);
  refused(&[
    ("a = len(3)", "`len` takes a list, and this is int"),
    ("a = abs(post)", "`abs` takes a number or a quantity, and this is Post"),
    ("a = round(mm(3))", "`round` takes a number, and this is Length"),
    ("a = sqrt(mm(3))", "`sqrt` takes a number, and this is Length"),
    ("a = round(1.5, 1)", "`round` takes one value in a compiled rule"),
    ("a = round(number=1.5)", "`round` has no `number=`"),
    (
      "a = lenn([1])",
      "a compiled rule knows no function `lenn`. Did you mean `len`?",
    ),
    (
      "a = eln([1])",
      "a compiled rule knows no function `eln`. Did you mean `len`?",
    ),
    (
      "print(3)",
      "a compiled rule has no `print`. Run the file as plain Python to look at values",
    ),
    ("a = tuple([1])", "a compiled rule needs a list here: `list(…)`"),
    (
      "a = range(3)",
      "a compiled rule has `range` only after `in`, or as `list(range(…))`",
    ),
    ("a = Post(1)", "a rule makes no things: the map has them"),
    ("a = post(1)", "`post` is a value here, not a function"),
    ("a = Weight(1)", "write a number and a unit: `Weight(1, \"…\")`"),
    (
      "a = Weight(post, \"kg\")",
      "a quantity needs a number, and this is Post",
    ),
    ("a = mm(1, 2)", "`mm` takes one number"),
  ]);
}

#[test]
fn a_root_of_a_number_below_zero_leaves_a_gap() {
  gives(&[("int(sqrt(x(-1.0)))", "gap: arithmetic"), ("int(sqrt(x(0.0)))", "0")]);
}

#[test]
fn a_root_and_a_logarithm_name_the_thing_that_gives_no_number() {
  gives(&[
    ("floor(square_root(x(6.25), post) * 10)", "25"),
    ("floor(square_root(x(0.0), post))", "0"),
    ("floor(square_root(x(-0.5), post))", "gap: arithmetic"),
    ("floor(logarithm(x(1.0), post))", "0"),
    // There is none of 0.
    ("floor(logarithm(x(0.0), post))", "gap: arithmetic"),
    ("floor(logarithm(n(8), post))", "2"),
  ]);
  refused(&[
    ("a = square_root(2)", "write `square_root(value, thing)`"),
    ("a = logarithm(post, post)", "`logarithm` takes a number"),
    (
      "a = logarithm(2, 2)",
      "`logarithm` needs a thing to name if it gives no verdict",
    ),
  ]);
}

#[test]
fn the_smallest_and_the_largest_of_some_values() {
  gives(&[
    ("min(n(3), 2, 4)", "2"),
    ("max(n(3), 2, 4)", "4"),
    ("min([n(3), 2, 4])", "2"),
    ("max(i * i for i in range(-3, 3))", "9"),
    ("min(mm(3), mm(2))", "2000 um"),
    ("max([mm(3), mm(2)])", "3000 um"),
    ("min(i for i in range(0))", "stops: empty"),
    ("max((i for i in range(0)), default=7)", "7"),
    ("max((i for i in range(3)), default=7)", "2"),
    // Of two that are equal, the first.
    ("min([(n(1), 5), (1, 6)], key=lambda one: one[0])[1]", "5"),
    ("max([(n(1), 5), (1, 6)], key=lambda one: one[0])[1]", "5"),
    ("max(post.walks[:3], key=lambda one: one.width).pace", "70"),
    ("min(post.walks, key=lambda one: one.pace).pace", "50"),
  ]);
  refused(&[
    ("a = min(1, mm(2))", "min"),
    ("a = max(post.walks)", "`max` cannot compare Walk"),
    ("a = min([1], key=len)", "a compiled rule needs a `lambda` here"),
    ("a = min([1], key=lambda a, b: a)", "this `lambda` gets one value"),
    ("a = min(post.walks, key=lambda one: one)", "`min` cannot compare Walk"),
    (
      "a = max([1], default=mm(1))",
      "the default is Length, and the values are int",
    ),
  ]);
}

#[test]
fn a_list_is_sorted_from_the_smallest_on() {
  let digits = "\nresult = 0\nfor one in all:\n    result = 10 * result + one\nreturn result";
  let cases = [
    ("all = sorted([n(3), 1, 2, 1])", "1123"),
    ("all = [n(3), 1, 2]\nall.sort()", "123"),
    ("all = [n(5)]\nall.sort()", "5"),
    ("all = sorted(i % 3 for i in range(5))", "112"),
    ("before = [n(3), 1, 2]\nafter = sorted(before)\nall = before", "312"),
    ("all = list(reversed(sorted([n(3), 1, 2])))", "321"),
    (
      "all = [int(one.count(\"mm\")) for one in sorted([mm(n(3)), mm(1), mm(2)])]",
      "123",
    ),
  ];
  let cases = cases.map(|(lines, answer)| (format!("{lines}{digits}"), answer));
  let cases: Vec<_> = cases.iter().map(|(lines, answer)| (lines.as_str(), *answer)).collect();
  gives(&cases);
  refused(&[
    (
      "a = sorted(post.walks)",
      "a compiled rule sorts numbers and quantities, not Walk",
    ),
    (
      "a = sorted([1], key=lambda one: one)",
      "`sorted` has no `key=` in a compiled rule. Write a loop",
    ),
    (
      "a = [1]\na.sort(reverse=True)",
      "`sort` has no `reverse=` in a compiled rule",
    ),
  ]);
}

#[test]
fn a_sum_begins_with_nothing_of_the_same_kind() {
  gives(&[
    ("sum([n(1), 2, 3])", "6"),
    ("sum([n(1), 2], 10)", "13"),
    ("sum([n(1), 2], start=10)", "13"),
    ("sum([mm(n(1)), mm(2)], mm(0))", "3000 um"),
    ("sum(n(i) == 2 for i in range(4))", "1"),
  ]);
  refused(&[
    (
      "a = sum([mm(1)])",
      "Begin with 0 of its unit, such as `sum(values, mm(0))`",
    ),
    ("a = sum([1.5])", "add floats in a loop"),
    ("a = sum([1], 0.0)", "add floats in a loop"),
    ("a = sum([post])", "`sum` cannot add int and Post"),
  ]);
}

#[test]
fn any_and_all_stop_at_the_first_answer() {
  gives(&[
    ("any(1 // (2 - n(i)) == 1 for i in range(5))", "true"),
    ("all(1 // (2 - n(i)) == 1 for i in range(5))", "false"),
    ("any(i > 9 for i in range(3))", "false"),
    ("all(i < 9 for i in range(3))", "true"),
    ("any(i > 9 for i in range(0))", "false"),
    ("all(i > 9 for i in range(0))", "true"),
  ]);
}

#[test]
fn a_default_is_worked_out_with_the_names_of_its_file() {
  gives_below(
    "FAR = 4\ndef far(a: int, most: int = FAR + 1) -> int:\n    return a + most\n",
    &[("far(n(1))", "6"), ("FAR = 100\nreturn far(FAR)", "105")],
  );
}

#[test]
fn values_are_worked_out_in_the_order_in_which_they_are_written() {
  let top = "def next(seen: list[int]) -> int:\n    seen.append(1)\n    return len(seen)\n\n\
             def pair(a: int, b: int) -> int:\n    return 10 * a + b\n";
  gives_below(
    top,
    &[
      ("seen = [0]\nreturn pair(next(seen), next(seen))", "23"),
      ("seen = [0]\nreturn pair(b=next(seen), a=next(seen))", "32"),
      ("seen = [0]\nreturn 10 * next(seen) + next(seen)", "23"),
    ],
  );
}

#[test]
fn an_answer_can_say_that_nothing_was_measured() {
  gives(&[
    ("return Measured(n(4))", "4"),
    ("return Measured.nothing()", "nothing"),
    ("return Measured(n(4)).at(post.place())", "4"),
    (
      "return Measured(n(4)).show(foot=post.place(), other=post.walk.start())",
      "4",
    ),
  ]);
  refused(&[
    ("return Measured()", "`Measured` takes one value"),
    ("return Measured(mm(1))", "it measures Length, and the limit is int"),
    ("return Measured(1.5)", "it measures float, and the limit is int"),
    ("return Measured(None)", "it measures None, and the limit is int"),
    (
      "return Measured(1).show(post.place())",
      "give the place a name: `.show(foot=place)`",
    ),
    ("return Measured(1).at(post)", "Post"),
    ("return 3", "this function returns Measured, and this is int"),
    ("return", "return a value: Measured"),
  ]);
}

#[test]
fn a_bound_names_its_reason_and_the_thing_left_unknown() {
  refused(&[
    (
      "return Measured(1).lower_bound()",
      "name the reason and the thing left unknown",
    ),
    (
      "return Measured(1).lower_bound(3, post)",
      "name the reason and the thing left unknown",
    ),
    (
      "return Measured(1).upper_bound(\"far\", post)",
      "unknown reason for a bound",
    ),
    (
      "return Measured(1).upper_bound(\"too_short\", 3)",
      "a bound names a thing",
    ),
    ("return Measured(1).so_far(3)", "so_far needs no arguments"),
  ]);
  gives(&[
    (
      "return Measured(n(1)).lower_bound(\"too_short\", post).upper_bound(\"too_short\", post)",
      "stops: measured",
    ),
    (
      "return Measured.nothing().lower_bound(\"too_short\", post)",
      "stops: measured",
    ),
  ]);
}

#[test]
fn a_bound_is_told_by_the_rule_and_not_by_its_helpers() {
  let helper = "def least(post: Post) -> Measured:\n    return Measured(2).lower_bound(\"too_short\", post)\n";
  for (lines, wanted) in [
    ("return least(post)", 1),
    ("least(post)\nreturn Measured(1)", 0),
    ("a = least(post)\nreturn least(post)", 1),
  ] {
    let module = made(helper, lines).unwrap_or_else(|(_, text)| panic!("`{lines}`: {text}"));
    let mut yard = Yard::open(&module);
    yard.judge(0);
    assert_eq!(yard.asked().matches("rule_bound").count(), wanted, "{lines}");
  }
}

#[test]
fn a_word_of_a_thing_takes_what_it_measures_to() {
  gives(&[
    ("post.place().distance_to(post.walk.start())", "10000000 um"),
    ("post.walk.start().distance_to(post.walk.end())", "3000000 um"),
    ("post.distance_to(post.walk)", "1000000 um"),
    ("distance(post, post.walk)", "1000000 um"),
    ("post.walk.length()", "3000000 um"),
    ("len(post.walk.places())", "2"),
  ]);
  refused(&[
    ("a = post.place(1)", "`place` takes no value"),
    ("a = post.distance_to(3)", "distance_to takes a place or a thing"),
    ("a = post.distance_to()", "give distance_to one place or thing"),
    ("a = post.length()", "Post has no `length`"),
    ("a = post.walk.nearest(post)", "Post"),
    (
      "a = post.walk.nearst(post.place())",
      "Walk has no `nearst`. Did you mean `nearest`?",
    ),
    ("a = distance(post)", "give distance two arguments"),
    ("a = 3\nb = a.load", "int has no `load`"),
  ]);
}

#[test]
fn an_import_hidden_by_a_name_is_no_function() {
  refused(&[("mm = 3\na = mm(3)", "`mm` is a value here, not a function")]);
  refused_below("def len(a: int) -> int:\n    return a\n", &[("a = len([1])", "`a` is")]);
}
