//! What counts as true, and what `None` is equal to.

use super::{gives, refused};

#[test]
fn nought_and_what_is_empty_are_false() {
  gives(&[
    ("1 if n(0) else 0", "0"),
    ("1 if n(-1) else 0", "1"),
    ("1 if x(0.0) else 0", "0"),
    ("1 if x(-0.5) else 0", "1"),
    ("1 if post.walks else 0", "1"),
    ("1 if post.walk.beside else 0", "1"),
    ("1 if [w for w in post.walks if w.pace > 90] else 0", "0"),
    ("1 if post.words else 0", "1"),
    ("1 if post.pit else 0", "0"),
    ("1 if not n(0) else 0", "1"),
    ("1 if not post.walks else 0", "0"),
    ("1 if n(3) and n(0) else 0", "0"),
    ("1 if n(0) or n(3) else 0", "1"),
  ]);
}

#[test]
fn a_quantity_is_neither_true_nor_false() {
  refused(&[
    (
      "a = 1 if post.load else 0",
      "Weight is neither true nor false. Compare it with another one",
    ),
    (
      "a = 1 if post.spare else 0",
      "write `is not None`: Python takes no quantity as true or false",
    ),
    ("a = 1 if None else 0\nb = nothing", "there is no `nothing`"),
  ]);
}

#[test]
fn none_equals_only_none() {
  let found = |list: &str| format!("a = min([w.pace for w in post.walks if w.pace > {list}], default=None)\nreturn ");
  let (some, none) = (found("80"), found("99"));
  let case = |start: &str, condition: &str| format!("{start}1 if {condition} else 0");
  let cases = [
    (case(&some, "a == 90"), "1"),
    (case(&some, "a == 91"), "0"),
    (case(&some, "a != 90"), "0"),
    (case(&some, "90 == a"), "1"),
    (case(&some, "91 != a"), "1"),
    (case(&none, "a == 90"), "0"),
    (case(&none, "a != 90"), "1"),
    (case(&none, "90 != a"), "1"),
    (case(&none, "a == None"), "1"),
    (case(&some, "a == None"), "0"),
    (case(&some, "a != None"), "1"),
    (case(&none, "a is None"), "1"),
    (case(&some, "a is not None and a > 80"), "1"),
  ];
  gives(&cases.each_ref().map(|(lines, answer)| (lines.as_str(), *answer)));
  refused(&[
    (
      "a = 1 if post.spare == Weight(1, \"g\") else 0",
      "Weight | None can be None. Test it first with `is not None`",
    ),
    ("a = 1 if 3 is 3 else 0", "`is` compares only with None. Write `==`"),
  ]);
}

#[test]
fn a_number_and_a_fraction_compare_by_their_value() {
  gives(&[
    ("n(2) == x(2.0)", "true"),
    ("n(2) < x(2.5)", "true"),
    ("x(2.5) <= n(2)", "false"),
    ("n(3) >= x(2.5)", "true"),
    ("n(3) != x(3.0)", "false"),
  ]);
}

#[test]
fn text_and_truth_are_equal_or_not() {
  gives(&[
    ("post.made_of == \"wood\"", "true"),
    ("post.made_of != \"wood\"", "false"),
    ("post.is_wet == True", "true"),
    ("post.is_wet == (n(1) > 2)", "false"),
  ]);
}
