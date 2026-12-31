//! Measurements of the schema, and searches on the map.

use super::{gives, refused};

#[test]
fn a_measurement_can_answer_with_none() {
  gives(&[
    (
      "a = sag(post.walk, n(3))\nif a is None:\n    return mm(0)\nreturn a",
      "30000 um",
    ),
    ("sag(post.walks[2], 3) is None", "true"),
    ("sag(times=2, walk=post.walk) is None", "false"),
    ("heaviest([post.load, Weight(2, \"kg\")]) == Weight(2, \"kg\")", "true"),
    ("heaviest(post.load for i in range(2)) == post.load", "true"),
    ("heaviest([]) == Weight(0, \"g\")", "true"),
  ]);
}

#[test]
fn an_answer_that_no_measurement_may_give_stops_the_rule() {
  gives(&[
    ("1 if spot(post.walk).distance_to(post.place()) > mm(1) else 0", "1"),
    (
      "1 if spot(post.walks[2]).distance_to(post.place()) > mm(1) else 0",
      "stops: measured",
    ),
  ]);
}

#[test]
fn a_number_that_another_module_cannot_hold_stops_the_rule() {
  gives(&[
    ("1 if sag(post.walk, n(9007199254740991)) is None else 0", "0"),
    (
      "1 if sag(post.walk, n(9007199254740992)) is None else 0",
      "stops: whole",
    ),
    (
      "1 if sag(post.walk, n(-9007199254740992)) is None else 0",
      "stops: whole",
    ),
  ]);
}

#[test]
fn a_measurement_takes_each_value_once_and_of_its_type() {
  refused(&[
    ("a = sag(post.walk)", "`sag`"),
    ("a = sag(post.walk, 1, 2)", "`sag`; 2; 3"),
    ("a = sag(post.walk, walk=post.walk)", "`walk`"),
    ("a = sag(post.walk, time=1)", "`sag`; `time`; `times`"),
    ("a = sag(post, 1)", "`walk`; Walk; Post"),
    ("a = sag(post.walk, 1.5)", "`times`; int; float"),
    ("a = heaviest(post.load)", "Weight"),
    ("a = heaviest([mm(1)])", "`weights`; Weight; Length"),
  ]);
}

#[test]
fn a_search_finds_things_of_a_kind_within_a_length() {
  let paces = |search: &str| format!("a = 0\nfor walk in {search}:\n    a += 1\nreturn a");
  gives(&[
    ("len(near(Walk, post, meters(3)))", "3"),
    ("len(near(Walk, post.place(), meters(2)))", "2"),
    // A slide is a frame, and a frame is no slide.
    ("len(near(Frame, post, meters(9)))", "1"),
    ("len(near(Slide, post, meters(9)))", "1"),
    ("len(near(Rope, post, meters(7)))", "0"),
    ("near_if_covered(Walk, post, meters(500)) is None", "true"),
    ("near_if_covered(Walk, post, meters(5)) is None", "false"),
    (&paces("near(Walk, post, meters(3))"), "3"),
    // Each pair once: only those whose id comes later.
    (&paces("near(Walk, post.walk, meters(9), once_per_pair=True)"), "1"),
    (&paces("near(Walk, post.walk, meters(9))"), "4"),
  ]);
  refused(&[
    ("a = near(Walk, post)", "`near(…, …, …)`"),
    ("a = near(post, Walk, mm(3))", "`near`"),
    ("a = near(Point, post, mm(3))", "`near`"),
    ("a = near(Walk, 3, mm(3))", "`near`"),
    ("a = near(Walk, post, 3)", "`near`"),
    (
      "a = near(Walk, post.walk, mm(3), once_per_pair=True)",
      "once_per_pair=True",
    ),
    (
      "for walk in near(Walk, post, mm(3), once_per_pair=True):  # here\n    pass",
      "once_per_pair",
    ),
    (
      "for walk in near(Walk, post.walk, mm(3), once_per_pair=post.is_wet):  # here\n    pass",
      "once_per_pair=True",
    ),
  ]);
}

#[test]
fn a_line_through_places_needs_two_that_differ() {
  let walk = "post.walk";
  gives(&[
    (
      &format!("line_through([{walk}.start(), {walk}.end()]).length()"),
      "6000000000 um",
    ),
    (
      &format!("1 if line_through([{walk}.start()]).length() > mm(1) else 0"),
      "stops: short line",
    ),
    (
      &format!("1 if line_through([{walk}.start(), {walk}.start()]).length() > mm(1) else 0"),
      "gap: too_short",
    ),
  ]);
  refused(&[
    ("a = line_through([1, 2])", "line_through"),
    ("a = line_through()", "line_through"),
  ]);
}

#[test]
fn links_are_asked_with_their_kind() {
  gives(&[
    ("len(post.walk.beside)", "2"),
    ("post.links_to(Post.walks, post.walk)", "true"),
    ("post.walk.links_to(Walk.beside, post.walk)", "false"),
    ("len(post.carries)", "1"),
  ]);
  refused(&[
    ("a = post.links_to(post.walk)", "give a link and its target"),
    ("a = post.links_to(Post.load, post)", "give a link here"),
    ("a = post.links_to(Post.walks, post)", "Post"),
    ("a = incoming(post)", "`incoming(post, Post.carries)`"),
    ("a = incoming(3, Post.carries)", "give the thing the links point to"),
  ]);
}
