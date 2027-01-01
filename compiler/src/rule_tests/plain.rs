//! Rules that return `check(…)`, with their limits in the signature.

use super::yard::Yard;
use super::{made_of, made_with};

const HEAD: &str = "\
from loxodrome.rules import Above, AtLeast, AtMost, Below, Done, Gap, Input, Length, Result, Skip
from loxodrome.rules import check, distance, emit, limit, m, mm, pairs, rule, setting
from kinds import Post, Walk

";

/// A rule on a post with these limits and lines.
fn rule(limits: &str, lines: &str) -> String {
  let lines = lines.replace('\n', "\n    ");
  format!("{HEAD}@rule(\"post.some\", version=1)\ndef some(post: Post, {limits}) -> Result:\n    {lines}\n")
}

const MOST: &str = "most: AtMost[int] = limit(3)";
const TWO: &str = "most: AtMost[int] = limit(3), wide_mm: AtLeast[Length] = limit(round_to=mm(1))";

#[track_caller]
fn refused(cases: &[(&str, &str, &str)]) {
  let mut wrong = String::new();
  for (limits, lines, words) in cases {
    match made_of(&rule(limits, lines)) {
      Ok(_) => wrong += &format!("\n`{limits}` with `{lines}` is compiled"),
      Err((_, text)) if !super::tells(&text, words) => {
        wrong += &format!("\n`{limits}` with `{lines}` is refused with: {text}")
      }
      Err(_) => {}
    }
  }
  assert!(wrong.is_empty(), "{wrong}");
}

#[track_caller]
fn gives(limits: &str, lines: &str, answer: &str, also: &[(i32, f64)]) {
  let module = made_of(&rule(limits, lines)).unwrap_or_else(|(_, text)| panic!("`{lines}`: {text}"));
  let mut yard = Yard::open(&module);
  assert_eq!(yard.judge(0), answer, "{lines}");
  assert_eq!(yard.also(), also, "{lines}");
}

#[test]
fn a_check_gives_the_reading_beside_its_limit() {
  gives(MOST, "return check(post.walk.pace <= most)", "70", &[]);
  gives(MOST, "return check(most >= post.walk.pace)", "70", &[]);
  gives(
    MOST,
    "if post.is_wet:\n    return Done()\nreturn check(2 <= most)",
    "nothing",
    &[],
  );
  let skips = |why: &str| format!("if post.is_wet:\n    return Skip({why})\nreturn check(2 <= most)");
  assert!(made_of(&rule(MOST, &skips("\"it rains\""))).is_ok());
  refused(&[(MOST, &skips("\" \""), ""), (MOST, &skips(""), "")]);
  gives(MOST, "return Gap(\"too_short\", post)", "gap: too_short", &[]);
  refused(&[(MOST, "return Gap(\"too_short\")", "")]);
  // A setting is a number of the rule, and the yard has 7 for each.
  let with_input = format!("{MOST}, some: int = setting(4)");
  gives(&with_input, "return check(some <= most)", "7", &[]);
}

#[test]
fn a_check_gives_each_other_limit_its_own_reading() {
  gives(TWO, "return check(2 <= most, mm(5) >= wide_mm)", "2", &[(0, 5000.0)]);
  // The first limit of the signature is the one that is reported.
  gives(TWO, "return check(mm(5) >= wide_mm, 2 <= most)", "2", &[(0, 5000.0)]);
  gives(TWO, "return check(wide_mm <= mm(5), 2 <= most)", "2", &[(0, 5000.0)]);
}

#[test]
fn a_limit_is_compared_in_its_own_direction() {
  refused(&[
    (MOST, "return check(2 >= most)", "most; <=; >="),
    (MOST, "return check(2 < most)", "most; <=; <"),
    (MOST, "return check(most <= 2)", "most; >=; <="),
    ("low: AtLeast[int] = limit(3)", "return check(2 <= low)", "low; >=; <="),
    ("low: Below[int] = limit(3)", "return check(2 <= low)", "low; <; <="),
    ("low: Above[int] = limit(3)", "return check(low > 2)", "low; <; >"),
  ]);
  gives("low: Below[int] = limit(3)", "return check(2 < low)", "2", &[]);
  gives("low: Above[int] = limit(3)", "return check(low < 2)", "2", &[]);
}

#[test]
fn a_check_leaves_no_limit_out_and_takes_none_twice() {
  refused(&[
    (TWO, "return check(2 <= most)", "wide_mm"),
    (TWO, "return check(mm(2) >= wide_mm)", "this check leaves out most"),
    (
      MOST,
      "return check(2 <= most, 3 <= most)",
      "this check compares with most twice",
    ),
    (MOST, "return check(2 <= 3)", "give a comparison with one limit"),
    (
      MOST,
      "return check(1 <= 2 <= most)",
      "two signs in a row. Give check(…) two comparisons",
    ),
    (MOST, "return check(post.is_wet)", "give a comparison with one limit"),
    (MOST, "return 3", "a check"),
  ]);
}

#[test]
fn a_limit_says_how_it_compares() {
  let one = "return check(mm(1) <= far_mm)";
  refused(&[
    ("far_mm: AtMost[Length] = limit()", one, "far_mm; exact=True; round_to"),
    ("far_mm: AtMost[Length] = 3", one, "far_mm"),
    ("far_mm: AtMost[Length] = setting()", one, "far_mm"),
    (
      "most: AtMost[int] = limit(3, exact=True)",
      "return check(1 <= most)",
      "exact; round_to",
    ),
  ]);
  for sound in ["exact=True", "round_to=mm(1)", "round_to=Length(1, \"mm\")"] {
    let limits = format!("far_mm: AtMost[Length] = limit({sound})");
    assert!(made_of(&rule(&limits, one)).is_ok(), "{sound}");
  }
}

#[test]
fn a_helper_gets_the_limits_by_their_type() {
  let with = |kind: &str, call: &str| {
    let helper = format!("def far(post: Post, one: {kind}) -> Result:\n    return check(2 <= one)\n\n\n");
    let source = rule(MOST, &format!("return {call}"));
    let made = made_of(&source.replace("@rule", &format!("{helper}@rule")));
    made
      .map(|module| Yard::open(&module).judge(0))
      .map_err(|(_, text)| text)
  };
  assert_eq!(with("AtMost[int]", "far(post, most)"), Ok("2".into()));
  let text = with("Below[int]", "far(post, most)").unwrap_err();
  assert!(super::tells(&text, "most; AtMost[int]; one; far("), "{text}");
  let text = with("AtMost[int]", "far(post)").unwrap_err();
  assert!(
    text.contains("pass each helper argument once in order, including its limits"),
    "{text}"
  );
}

#[test]
fn all_numbers_stand_in_the_signature() {
  let source = rule(MOST, "return check(2 <= most)");
  let with = |old: &str, new: &str| {
    let source = source.replace(old, new);
    made_with(&[("rules.some", &source), ("kinds", super::KINDS)])
      .unwrap_err()
      .text
  };
  let text = with("version=1", "version=1, limit=AtMost(\"most\")");
  assert!(text.contains("keep all numbers in the signature"), "{text}");
}

#[test]
fn a_pair_has_two_things_and_one_length() {
  let pair = |each: &str, takes: &str| {
    let source = rule(
      "far_mm: AtLeast[Length] = limit(round_to=mm(1))",
      "return check(distance(one, two) >= far_mm)",
    );
    let source = source
      .replace("version=1", &format!("version=1, each={each}"))
      .replace("post: Post", takes);
    made_of(&source).map(drop).map_err(|(_, text)| text)
  };
  let posts = "one: Post, two: Post";
  assert_eq!(pair("pairs(Post, within=m(2))", posts), Ok(()));
  assert_eq!(pair("pairs(Post, Walk, within=m(2))", "one: Post, two: Walk"), Ok(()));
  for (each, takes, words) in [
    ("pairs(Post)", posts, "pairs; within="),
    ("pairs(Post, far=m(2))", posts, "pairs(Post, within="),
    ("pairs(Post, Post, within=m(2))", posts, "pairs; once"),
    ("pairs(Post, Walk, within=m(2))", posts, "two: Walk"),
    ("pairs(1, within=m(2))", "one: 1, two: 1", "pairs needs one"),
    ("pairs(Post, within=m(2))", "one: Post", "both; pair"),
    ("pairs(Post.walks, within=m(2))", posts, "each=Post.walks"),
    ("pairs(Post, within=m(2)), reach=m(3)", posts, "within; pairs"),
  ] {
    let text = pair(each, takes).unwrap_err();
    assert!(super::tells(&text, words), "{each}: {text}");
  }
}

#[test]
fn a_check_pins_its_reading_and_shows_places() {
  let asked = |lines: &str| {
    let module = made_of(&rule(MOST, lines)).unwrap_or_else(|(_, text)| panic!("`{lines}`: {text}"));
    let mut yard = Yard::open(&module);
    assert_eq!(yard.judge(0), "2", "{lines}");
    yard.asked()
  };
  assert_eq!(
    asked("emit(post.walk, check(1 <= most, at=post))\nreturn check(2 <= most)"),
    "emit(1, 1, 1000)"
  );
  assert_eq!(
    asked("emit(post.walk, check(1 <= most, at=post.walk.end(), beside=post))\nreturn check(2 <= most)"),
    "emit(1, 1, 1013) emit_show(0, 1000)"
  );
  assert_eq!(
    asked("emit(post.walk, lambda: check(1 <= most), along=post.place())\nreturn check(2 <= most)"),
    "emit_begin(1, 1000) emit(-1, 1, -1)"
  );
  refused(&[
    (MOST, "return check(2 <= most, at=3)", "place"),
    (
      MOST,
      "return check(2 <= most, self=post)",
      "self is reserved in check(…)",
    ),
    (MOST, "emit(post.walk)\nreturn Done()", "emit needs an answer"),
    (
      MOST,
      "emit(post.walk, 3)\nreturn Done()",
      "give a check or a call to a helper",
    ),
    (
      TWO,
      "emit(post.walk, check(2 <= most, mm(1) >= wide_mm))\nreturn Done()",
      "from a helper before emitting it",
    ),
  ]);
}

#[test]
fn a_reading_that_could_grow_names_its_gap() {
  let sound = rule(MOST, "return check(2 <= most, could_grow=Gap(\"too_short\", post))");
  assert!(made_of(&sound).is_ok());
  refused(&[
    (MOST, "return check(2 <= most, could_grow=3)", "could_grow"),
    (
      MOST,
      "return check(2 <= most, could_grow=Gap(\"too_short\"))",
      "could_grow",
    ),
    (
      TWO,
      "return check(2 <= most, mm(1) >= wide_mm, could_grow=Gap(\"too_short\", post))",
      "could_grow",
    ),
  ]);
}

#[test]
fn a_helper_has_one_set_of_limits() {
  let helper = "def far(post: Post, one: AtMost[int]) -> Result:\n    return check(2 <= one)\n\n\n";
  let with = |more: &str, lines: &str| {
    let limits = format!("most: AtMost[int] = limit(3), more: AtMost[int] = limit({more})");
    made_of(&rule(&limits, lines).replace("@rule", &format!("{helper}@rule")))
  };
  let (_, text) = with(
    "4",
    "if post.is_wet:\n    return far(post, more)\nreturn far(post, most)",
  )
  .unwrap_err();
  assert_eq!(text, "use a separate helper for each set of limits");
}

#[test]
fn a_wrong_signature_says_what_to_write() {
  let said = |takes: &str, each: &str| {
    let source = rule(MOST, "return check(2 <= most)").replace("post: Post", takes);
    let source = source.replace("version=1", &format!("version=1{each}"));
    let source = source.replace(
      "import Post, Walk",
      "import Frame, Pit, Post, Rope, Slide, Walk, Weight",
    );
    made_of(&source).map(drop).map_err(|(_, text)| text)
  };
  for (takes, each, words) in [
    ("post: Pots", "", "the type of `post` is a kind by its own name"),
    (
      "frame: Frame, post: Post",
      "",
      "link, take frame: Frame, post: Post and write each=Frame.posts on @rule",
    ),
    (
      "walk: Walk, other: Walk",
      "",
      "link, take walk: Walk, other: Walk and write each=Walk.beside on @rule",
    ),
    (
      "post: Post, pit: Pit",
      "",
      "write each=Post.pit on @rule, or take post: Post, pit: Pit and write each=Post.pool on @rule",
    ),
    // The link begins at the other kind, or at the kind that a slide is too.
    (
      "pit: Pit, post: Post",
      "",
      "take post: Post, pit: Pit and write each=Post.pit",
    ),
    (
      "slide: Slide, post: Post",
      "",
      "take slide: Frame, post: Post and write each=Frame.posts",
    ),
    (
      "post: Post, slide: Slide",
      "",
      "take post: Post, slide: Frame and write each=Post.frame",
    ),
    (
      "post: Post, other: Post",
      "",
      "no link joins them. For neighbours write each=pairs(Post, within=m(2))",
    ),
    (
      "pit: Pit, walk: Walk",
      "",
      "no link joins them. For neighbours write each=pairs(Pit, Walk, within=m(2))",
    ),
    (
      "post: Post, walk: Walk",
      ", each=Frame.posts",
      "write each=Post.walks on @rule",
    ),
    ("post: Post", ", each=Post.pit", "takes one Post, so leave out each="),
    (
      "post: Post, load: Weight",
      "",
      "loxodrome does not fill in load. Measure it in the rule",
    ),
    ("post: Post, share: float", "", "loxodrome does not fill in share"),
    ("post: Post, is_wet: bool", "", "loxodrome does not fill in is_wet"),
  ] {
    let text = said(takes, each).unwrap_err();
    assert!(super::tells(&text, words), "{takes}: {text}");
  }
  // Pairs of overlapping kinds would be refused next.
  let text = said("slide: Slide, frame: Frame", "").unwrap_err();
  assert!(
    text.ends_with("the rule takes Slide and Frame, and no link joins them"),
    "{text}"
  );
  for (takes, each) in [
    ("post: Post, pit: Pit", ", each=Post.pool"),
    ("slide: Frame, post: Post", ", each=Frame.posts"),
    ("pit: Pit, walk: Walk", ", each=pairs(Pit, Walk, within=m(2))"),
  ] {
    assert_eq!(said(takes, each), Ok(()), "{takes}");
  }
}
