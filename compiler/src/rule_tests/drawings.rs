//! Words about what is drawn. The code of a rule has only numbers for these
//! things, and what matters is which of them it hands to which word.

use super::yard::Yard;
use super::{gives, made, refused};

/// What these lines ask, if the heights are known. The post is 0, its walk 1,
/// the pit 7, the rope 8 and the cable 9. The first place of a thing is 1000
/// and ten times its number, and the last one 3 more.
#[track_caller]
fn asks(lines: &str, wanted: &str) {
  asks_of(1, lines, wanted, "1");
}

#[track_caller]
fn asks_of(case: usize, lines: &str, wanted: &str, answer: &str) {
  let module = made("", lines).unwrap_or_else(|(_, text)| panic!("`{lines}`: {text}"));
  let mut yard = Yard::open(&module);
  assert_eq!(yard.judge(case), answer, "{lines}");
  assert_eq!(yard.asked(), wanted, "{lines}");
}

#[test]
fn a_word_of_a_thing_asks_about_that_thing() {
  asks("a = post.walk.nearest(post.place())", "line_nearest(1, 1000)");
  asks("a = post.walk.nearest(post.walk.end())", "line_nearest(1, 1013)");
  asks("a = post.pool.square_meters()", "area_size(7)");
  asks("a = post.pool.holds(post.walk.end())", "area_holds(7, 1013)");
}

#[test]
fn a_drawing_has_a_first_and_a_last_place() {
  asks(
    "a = post.geometry.place()",
    "geometry_of(0, 0, 3) geometry_vertex(3000, 0)",
  );
  asks(
    "a = post.walk.geometry.start()",
    "geometry_of(1, 1, 0) geometry_vertex(3000, 0)",
  );
  asks(
    "a = post.walk.geometry.end()",
    "geometry_of(1, 1, 0) geometry_vertex(3000, -1)",
  );
  asks(
    "a = post.walk.geometry.length()",
    "geometry_of(1, 1, 0) geometry_length(3000)",
  );
  asks(
    "a = post.pool.geometry.holds(post.place())",
    "geometry_of(7, 1, 4) geometry_holds(3000, 1000)",
  );
  asks(
    "a = post.pool.geometry.square_meters()",
    "geometry_of(7, 1, 4) geometry_size(3000)",
  );
}

#[test]
fn a_height_that_was_not_surveyed_leaves_a_gap() {
  let vertex = "geometry_of(8, 1, 1) geometry_vertex(3000, 0) vertex_height(4000, 1)";
  let lines = "a = post.number\nb = post.rope.geometry.start().height_um()";
  let of = "geometry_of(8, 2, 1) geometry_vertex(3000, 0) vertex_height(4000, 1)";
  asks("a = post.rope.geometry.start().height_um()", vertex);
  asks_of(1, lines, of, "1");
  asks_of(0, lines, of, "gap: missing_height");
  let lines = "a = post.number\nb = post.rope.geometry.height_at(post.place())";
  asks_of(1, lines, "geometry_of(8, 2, 1) geometry_height(3000, 1000)", "1");
  asks_of(
    0,
    lines,
    "geometry_of(8, 2, 1) geometry_height(3000, 1000)",
    "gap: missing_height",
  );
}

#[test]
fn a_height_that_may_be_missing_is_tested_first() {
  let height = "a = post.number\nb = post.cable.geometry.start().height_um()\n";
  let of = "geometry_of(9, 2, 2) geometry_vertex(3000, 0) vertex_height(4000, 2)";
  let lines = format!("{height}if b is None:\n    return Measured(5)\nreturn Measured(b)");
  asks_of(0, &lines, of, "5");
  asks_of(1, &lines, of, "1500");
  refused(&[(&format!("{height}c = b + 1"), "None")]);
  asks(
    "a = post.cable.geometry.knows_height(post.place())",
    "geometry_of(9, 1, 2) knows_height(3000, 1000)",
  );
}

#[test]
fn each_drawing_has_the_words_of_its_shape() {
  refused(&[
    ("a = post.walk.geometry.height_at(post.place())", "`height_at`"),
    ("a = post.geometry.length()", "`length`"),
    ("a = post.walk.geometry.start().height_um()", "`height_um`"),
    ("a = post.holds(post.place())", "`holds`"),
    ("a = post.walk.holds(post.place())", "`holds`"),
    ("a = post.walk.nearest(post)", "`nearest`"),
  ]);
}

#[test]
fn a_rule_can_ask_whether_a_thing_is_drawn() {
  let drawn = |thing: &str| format!("return Measured(1 if is_drawn({thing}) else 0)");
  asks_of(0, &drawn("post.rope"), "drawing_state(8, -1)", "1");
  asks_of(0, &drawn("post.cable"), "drawing_state(9, -1)", "0");
  asks_of(0, &drawn("post.walk"), "drawing_state(1, -1)", "0");
  refused(&[
    ("a = is_drawn(3)", "is_drawn"),
    ("a = is_drawn(post, post)", "is_drawn"),
  ]);
}

#[test]
fn a_rule_knows_what_the_data_has() {
  let knows = |thing: &str, what: &str| format!("return Measured(1 if {thing}.knows({what}) else 0)");
  asks_of(0, &knows("post.rope", "Rope.geometry"), "drawing_state(8, 1)", "1");
  asks_of(0, &knows("post.cable", "Cable.geometry"), "drawing_state(9, 1)", "0");
  // That it has none is known.
  asks_of(0, &knows("post.walk", "Walk.geometry"), "drawing_state(1, 1)", "1");
  gives(&[
    ("1 if post.knows(Post.load) else 0", "1"),
    ("1 if post.knows(Post.lost) else 0", "0"),
    // `None` is known.
    ("1 if post.knows(Post.spare) else 0", "1"),
    ("1 if post.knows(Post.words) else 0", "1"),
    ("1 if post.knows(Post.walks) else 0", "1"),
    ("1 if post.knows(Post.walk) else 0", "1"),
    ("1 if post.knows(Post.pit) else 0", "1"),
    // What it leads to is no frame.
    ("1 if post.knows(Post.frame) else 0", "0"),
    ("1 if post.knows(Post.load, Post.lost) else 0", "0"),
    ("1 if post.knows(Post.lost, Post.load) else 0", "0"),
    // The question alone leaves no gap.
    ("1 if post.knows(Post.frame) or post.number > 0 else 0", "1"),
  ]);
  refused(&[
    (
      "a = post.knows(Post.carries)",
      "knows needs a value, single link or forward list of this kind",
    ),
    (
      "a = post.knows(Walk.pace)",
      "knows needs a value, single link or forward list of this kind",
    ),
    ("a = post.knows(post.load)", "`Slide.height`"),
    ("a = post.knows(3)", "`Slide.height`"),
  ]);
}

#[test]
fn a_distance_asks_with_the_place_first() {
  // 1000 less 1 and 1013 less 1000, in meters.
  gives(&[
    ("distance(post.place(), post.walk)", "999000000 um"),
    ("distance(post.walk, post.place())", "999000000 um"),
    ("post.walk.end().distance_to(post.place())", "13000000 um"),
    ("post.distance_to(post.walk)", "1000000 um"),
  ]);
  refused(&[
    ("a = distance(post)", "give distance two arguments"),
    ("a = distance(post, 3)", "distance_to"),
    ("a = distance(post, post.load)", "distance_to"),
  ]);
}

#[test]
fn a_profile_pairs_the_left_side_with_the_right() {
  asks("a = paired_gap(post.walk, post.rope)", "along_open(0, 0, 1)");
  asks("a = nearest_gap(post.walk, post.rope)", "along_open(3, 0, 1)");
  asks("a = height_above(post.rope, post.cable)", "along_open(1, 0, 1)");
  asks("a = heights(post.rope)", "along_open(2, 0, -1)");
  refused(&[
    ("a = heights(post.walk)", "height profiles require a surveyed line"),
    (
      "a = height_above(post.rope, post.walk)",
      "height profiles require a surveyed line",
    ),
    ("a = paired_gap(post.walk)", "`paired_gap(left, right)`"),
    (
      "a = paired_gap(post.walk, post.rope, by=1)",
      "`paired_gap(left, right)`",
    ),
    ("a = heights(post.rope, post.rope)", "`heights(line)`"),
  ]);
}

#[test]
fn widths_and_heights_share_one_profile_type() {
  let top = "from loxodrome.rules import Profile";
  for lines in [
    "p = paired_gap(post.walk, post.rope)\np = heights(post.rope)",
    "ps = [paired_gap(post.walk, post.rope), heights(post.rope)]",
    "p: Profile = paired_gap(post.walk, post.rope)",
    "p = paired_gap(post.walk, post.rope)\np = heights(post.rope)\na = p.change_over(mm(5))",
  ] {
    super::compiles(top, lines);
  }
  let (_, reason) = made(
    top,
    "p: Profile = paired_gap(post.walk, post.rope)\na = p.change_over(mm(5))",
  )
  .unwrap_err();
  assert!(reason.contains("width"), "{reason}");
}

#[test]
fn invalid_computed_windows_stop_with_the_window_advice() {
  for length in ["mm(1) - mm(1)", "meters(1e308)", "mm(1 - 1)"] {
    let module = made("", &format!("a = heights(post.rope).change_over({length})")).unwrap();
    assert_eq!(Yard::open(&module).judge(1), "stops: window", "{length}");
  }
}

#[test]
fn a_stretch_of_a_profile_is_read_in_its_own_way() {
  let open = "along_open(2, 0, -1)";
  for (word, wanted) in [
    ("change_over(mm(5))", "along_change(5000, 5000)"),
    ("first(mm(5))", "along_slice(5000, 0, 5000, 0)"),
    ("trim(mm(5))", "along_slice(5000, 1, 5000, 0)"),
    ("between(mm(5), mm(7))", "along_slice(5000, 2, 5000, 7000)"),
    ("up_to(mm(5))", "along_slice(5000, 3, 5000, 0)"),
    ("min()", "along_read(5000, 0, 0)"),
    ("max()", "along_read(5000, 1, 0)"),
    ("at(mm(5))", "along_read(5000, 2, 5000)"),
    ("mean()", "along_stat(5000, 0, 0)"),
    ("max_rate()", "along_stat(5000, 1, 0)"),
    ("share_below(mm(5))", "along_stat(5000, 2, 5000)"),
    ("rate_at(mm(5))", "along_stat(5000, 3, 5000)"),
    ("length()", "along_stat(5000, 4, 0)"),
  ] {
    asks(&format!("a = heights(post.rope).{word}"), &format!("{open} {wanted}"));
  }
  for (part, wanted) in [
    ("value", "reading_length(6000, 0)"),
    ("after", "reading_length(6000, 1)"),
    ("at", "reading_place(6000, 0)"),
    ("beside", "reading_place(6000, 1)"),
  ] {
    let asked = format!("{open} along_read(5000, 0, 0) {wanted}");
    asks(&format!("a = heights(post.rope).min().{part}"), &asked);
  }
  refused(&[
    (
      "a = paired_gap(post.walk, post.rope).change_over(mm(5))",
      "heights(line)",
    ),
    (
      "width = nearest_gap(post.walk, post.rope).trim(mm(2))\na = width.change_over(mm(5))",
      "heights(line)",
    ),
    ("a = heights(post.rope).change_over()", "change_over(m(5))"),
    ("a = heights(post.rope).change_over(5)", "change_over(m(5))"),
    ("a = heights(post.rope).change_over(mm(0))", "positive"),
    ("a = heights(post.rope).change_over(mm(-5))", "positive"),
    ("a = heights(post.rope).first()", "`first`"),
    ("a = heights(post.rope).between(mm(1))", "`between`"),
    ("a = heights(post.rope).min(mm(1))", "`min`"),
    ("a = heights(post.rope).share_below(3)", "`share_below`"),
    ("a = heights(post.rope).swings()", "at_least"),
    ("a = heights(post.rope).swings(limit=mm(1))", "at_least"),
    ("a = heights(post.rope).swings(at_least=3)", "`swings`"),
    ("a = heights(post.rope).median()", "`median`"),
    ("a = heights(post.rope).min().left", "`left`"),
  ]);
}

#[test]
fn an_additional_answer_names_its_partner() {
  // Partner, value and place.
  asks("emit(post.walk, Measured(7))", "emit(1, 7, -1)");
  asks("emit(post.walk, Measured(7).at(post.walk.end()))", "emit(1, 7, 1013)");
  // Alone, and with a station: what goes wrong in it stays there.
  asks(
    "emit(post.walk, lambda: Measured(7))",
    "emit_begin(1, -1) emit(-1, 7, -1)",
  );
  asks(
    "emit(post.walk, lambda: Measured(7), post.walk.end())",
    "emit_begin(1, 1013) emit(-1, 7, -1)",
  );
  let lost = "emit(post.walk, lambda: Measured(int(post.lost.count(\"mm\"))))\nemit(post.rope, Measured(3))";
  asks(lost, "emit_begin(1, -1) emit_gap(0, 2, 0, 1) emit(8, 3, -1)");
  let divided = "emit(post.walk, lambda: Measured(3 // (post.number - 1)))\nemit(post.rope, Measured(3))";
  asks(divided, "emit_begin(1, -1) emit_gap(8, 1, 1, 0) emit(8, 3, -1)");
  refused(&[
    (
      "emit(3, Measured(7))",
      "emit needs a thing to identify this measurement",
    ),
    ("emit(post.walk, 7)", "emit; Measured; int"),
    ("emit(post.walk, Measured(7), post.walk.end())", "emit(other"),
    ("emit(post.walk)", "emit(other"),
    ("a = lambda: 3", "`lambda`"),
  ]);
}

#[test]
fn a_mistake_in_an_additional_answer_stops_the_whole_rule() {
  asks_of(
    0,
    "emit(post.walk, lambda: Measured([1][post.number + 3]))",
    "emit_begin(1, -1)",
    "stops: index",
  );
  asks_of(0, "emit(post.walk, Measured.nothing())", "", "stops: measured");
}
