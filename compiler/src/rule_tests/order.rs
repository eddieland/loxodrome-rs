//! Things in a stable order, and those that links lead to.
//!
//! The walks of the yard have the ids f, b, d, a and z, and in this order the
//! numbers from 1 to 5. The first one lies beside 3 and 2, and the third one
//! beside 4 and 1.

use super::{gives, refused};

/// The widths of the walks with a width, or their place in the list.
const SHOW: &str = "\nresult = 0\nfor walk in all:\n    result = 10 * result + [i for i in range(1, 6) if walk == known[i - 1]][0]\nreturn result";

#[track_caller]
fn lists(cases: &[(&str, &str)]) {
  // The fourth walk has no link from the post.
  let known = "known = [post.walks[0], post.walks[2], post.walks[1], post.walks[1].beside[0], post.walks[3]]\n";
  let cases: Vec<(String, &str)> = cases
    .iter()
    .map(|(list, all)| (format!("{known}all = {list}{SHOW}"), *all))
    .collect();
  let cases: Vec<(&str, &str)> = cases.iter().map(|(case, all)| (case.as_str(), *all)).collect();
  gives(&cases);
}

#[test]
fn things_are_in_the_order_of_their_ids() {
  lists(&[
    ("post.walks", "1325"),
    ("in_order(post.walks)", "2315"),
    ("in_order(known)", "42315"),
    ("in_order([post.walk])", "1"),
    ("in_order(known + known)", "4422331155"),
    ("in_order([walk for walk in known if walk == post])", "0"),
  ]);
}

#[test]
fn equal_readings_are_in_the_order_of_the_ids() {
  let paces = "[post.walks[3], post.walks[0], post.walks[1], post.walks[2]]";
  lists(&[
    (&format!("in_order({paces}, lambda walk: walk.pace)"), "2315"),
    (&format!("in_order({paces}, key=lambda walk: 0 - walk.pace)"), "5312"),
    (&format!("in_order({paces}[1:], lambda walk: walk.width)"), "231"),
    (&format!("in_order({paces}, lambda walk: 0)"), "2315"),
  ]);
}

#[test]
fn a_reading_that_is_no_number_leaves_a_gap() {
  gives(&[
    (
      "len(in_order(post.walks, lambda walk: walk.width))",
      "gap: missing_value",
    ),
    (
      "len(in_order([post.walk], lambda walk: x(1e300) * 1e300))",
      "gap: arithmetic",
    ),
  ]);
}

#[test]
fn an_order_needs_things_and_a_reading() {
  refused(&[
    ("a = in_order([1, 2])", "in_order takes a list of things"),
    (
      "a = in_order()",
      "write in_order(things) or in_order(things, lambda one: reading)",
    ),
    (
      "a = in_order(post.walks, by=lambda one: one.pace)",
      "write in_order(things)",
    ),
    ("a = in_order(post.walks, len)", "write a lambda taking one thing"),
    (
      "a = in_order(post.walks, lambda a, b: a.pace)",
      "this lambda takes one thing",
    ),
    (
      "a = in_order(post.walks, lambda one: one)",
      "order by a number or quantity",
    ),
  ]);
}

#[test]
fn neighbours_come_in_layers_without_the_start() {
  lists(&[
    ("reachable(post.walk, lambda walk: walk.beside)", "234"),
    ("reachable(known[2], lambda walk: walk.beside)", "412"),
    ("reachable(known[3], lambda walk: walk.beside)", "0"),
    ("reachable(known[4], lambda walk: [])", "0"),
    // A link to itself or to the start is no new one.
    ("reachable(known[4], lambda walk: [walk])", "0"),
  ]);
}

#[test]
fn a_search_that_would_need_more_steps_leaves_a_gap() {
  let steps = |count: i32| format!("len(reachable(post.walk, lambda walk: walk.beside, steps=n({count})))");
  gives(&[
    (&steps(2), "3"),
    (&steps(3), "3"),
    (&steps(1), "gap: cannot_measure"),
    (&steps(0), "gap: cannot_measure"),
    (&steps(-1), "gap: cannot_measure"),
    ("len(reachable(post.walk, lambda walk: walk.beside, 2))", "3"),
  ]);
}

#[test]
fn a_search_starts_at_a_thing_and_stays_with_its_kind() {
  refused(&[
    ("a = reachable(3, lambda one: [one])", "start reachable at a thing"),
    (
      "a = reachable(post, lambda one: one.walks)",
      "give a list of Post neighbours",
    ),
    (
      "a = reachable(post.walk, lambda one: one)",
      "give a list of Walk neighbours",
    ),
    (
      "a = reachable(post.walk)",
      "write reachable(start, lambda one: one.links) with optional steps",
    ),
    (
      "a = reachable(post.walk, lambda one: one.beside, 1.5)",
      "the step limit is int, and this is float",
    ),
  ]);
}
