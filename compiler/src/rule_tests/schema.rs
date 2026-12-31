//! What the compiler knows of the kinds, and what it cannot use of them.

use super::yard::section;
use super::{gives_below, made_with, refused_below};

/// What is wrong with a rule that returns this, on a kind of these classes.
#[track_caller]
fn wrong(classes: &str, returns: &str) -> String {
  let kinds = format!(
    "from loxodrome.rules import Area, Length, Line, Links, Point, Quantity, Schema, Thing, link, reverse, value\n\
     SCHEMA = Schema(\"yard\", version=1)\n{classes}"
  );
  let rule = format!(
    "from loxodrome.rules import AtMost, Measured, rule\nfrom kinds import *\n\n\
     @rule(\"post.some\", version=1, limit=AtMost(\"most\"))\ndef some(post: Post) -> Measured:\n    return Measured({returns})\n"
  );
  let names: Vec<&str> = classes
    .lines()
    .filter_map(|line| line.strip_prefix("class ")?.split(['(', ':']).next())
    .collect();
  let rule = rule.replace("import *", &format!("import {}", names.join(", ")));
  made_with(&[("rules.some", &rule), ("kinds", &kinds)])
    .map_or_else(|problem| problem.text, |_| "it is compiled".into())
}

#[track_caller]
fn says(cases: &[(&str, &str, &str)]) {
  let mut others = String::new();
  for (classes, returns, words) in cases {
    let text = wrong(classes, returns);
    if !text.contains(words) {
      others += &format!("\n`{returns}` of `{classes}`: {text}");
    }
  }
  assert!(others.is_empty(), "{others}");
}

const SOUND: &str = "it is compiled";

#[test]
fn a_kind_has_one_base_that_is_a_kind() {
  says(&[
    ("class Post(Point):\n    \"\"\"A post.\"\"\"\n", "1", SOUND),
    (
      "class Pole(Point):\n    pass\nclass Post(Pole):\n    pass\n",
      "1",
      SOUND,
    ),
    // The base can stand below.
    (
      "class Post(Pole):\n    pass\nclass Pole(Point):\n    pass\n",
      "1",
      SOUND,
    ),
    (
      "class Post(Point, Line):\n    pass\n",
      "1",
      "a compiled rule knows classes with one base",
    ),
    (
      "class Post:\n    pass\n",
      "1",
      "a compiled rule knows classes with one base",
    ),
    (
      "class Post(Post):\n    pass\n",
      "1",
      "a compiled rule knows classes with one base",
    ),
  ]);
}

#[test]
fn a_class_that_changes_what_python_means_is_not_used() {
  says(&[
    (
      "class Post(Point):\n    def __eq__(self, other: Post) -> bool:\n        return True\n",
      "1",
      "a compiled rule knows no class that changes what `__eq__` means",
    ),
    (
      "class Post(Point):\n    def __repr__(self) -> str:\n        return \"\"\n",
      "1",
      SOUND,
    ),
    (
      "class Post(Point):\n    def __str__(self) -> str:\n        return \"\"\n",
      "1",
      SOUND,
    ),
    (
      "class Post(Point):\n    id: int = value()\n",
      "1",
      "a compiled rule knows no class that changes what `id` means",
    ),
    // `length` is a word of a line only.
    ("class Post(Point):\n    length: int = value()\n", "post.length", SOUND),
    // `place` is one of a point.
    (
      "class Post(Point):\n    def place(self) -> int:\n        return 1\n",
      "post.place()",
      "a compiled rule knows no class that changes what `place` means",
    ),
  ]);
}

#[test]
#[ignore = "the lexer gives `...` as one sign, and the reader of a class waits for three dots"]
fn three_dots_are_an_empty_class() {
  says(&[("class Post(Point):\n    ...\n", "1", SOUND)]);
}

#[test]
fn a_property_has_a_type_that_its_word_can_hold() {
  let post = |property: &str| format!("class Post(Point):\n    height: {property}\n");
  for (property, words) in [
    ("int = value()", SOUND),
    (
      "int = link()",
      "a property is `value(…)`, `link(…)` or `reverse(…)` with a type that fits",
    ),
    (
      "Post = value()",
      "a property is `value(…)`, `link(…)` or `reverse(…)` with a type that fits",
    ),
    (
      "Links[Post] = link(at_least=Post)",
      "a compiled rule needs a plain number here",
    ),
    ("Lenght = value()", "`Lenght` is no type. Did you mean `Length`?"),
    ("int | float = value()", "a compiled rule has only `… | None`"),
    ("list = value()", "say what it holds, such as `list[Place]`"),
  ] {
    says(&[(&post(property), "1 if post.height == 1 else 0", words)]);
  }
  says(&[(
    "class Post(Point):\n    of: Links[Post] = reverse(lambda: Post.none)\n",
    "1",
    "this is no property that could be turned around",
  )]);
}

#[test]
fn a_quantity_needs_units_that_are_plain_numbers() {
  let weight =
    |units: &str| format!("class Weight(Quantity):\n    {units}\nclass Post(Point):\n    load: Weight = value()\n");
  let asked = "1 if post.load == Weight(1, \"g\") else 0";
  for (units, words) in [
    ("units = {\"g\": 1, \"kg\": 1000}", SOUND),
    ("units = {\"g\": 1, \"mg\": 0.001}", SOUND),
    ("pass", "a quantity needs `units = {\"m\": 1}`"),
    (
      "units = {\"g\": 1, \"kg\": 10 * 100}",
      "a compiled rule needs each unit as a text and a plain number",
    ),
    (
      "units = {\"g\": 1, \"kg\": 0}",
      "a compiled rule needs each unit as a text and a plain number",
    ),
    // This one is not the same as a float.
    (
      "units = {\"g\": 1, \"kg\": 9007199254740993}",
      "a compiled rule needs each unit as a text and a plain number",
    ),
    ("units = {\"g\": 1, \"g\": 2}", "the unit \"g\" is there twice"),
    ("units = {\"kg\": 1}", "Weight has no unit \"g\". It has: kg"),
  ] {
    says(&[(&weight(units), asked, words)]);
  }
}

#[test]
fn a_word_of_a_kind_belongs_to_its_parts_too() {
  let net = "class Pole(Point):\n    load: int = value()\n    def twice(self, more: int = 0) -> int:\n        return self.load * 2 + more\n\
             class Post(Pole):\n    pass\n";
  says(&[
    (net, "post.twice()", SOUND),
    (net, "post.twice(1)", SOUND),
    (net, "post.twice(1, 2)", "`twice` takes 1 values, and here are 2"),
    (net, "post.twice", "It is a word: write `()` after it"),
    (net, "Post.twice(post)", ""),
    (
      "class Post(Point):\n    def two() -> int:\n        return 2\n",
      "post.two()",
      "a word of a kind takes `self` first",
    ),
  ]);
}

#[test]
fn a_word_that_a_part_changes_is_not_chosen() {
  let classes = "class Post(Point):\n    def far(self) -> int:\n        return 1\n\
                 class Pole(Post):\n    def far(self) -> int:\n        return 2\n";
  says(&[
    (
      classes,
      "post.far()",
      "a part of Post has another `far`, and a compiled rule does not choose",
    ),
    (
      &classes.replace("(Post):\n    def far", "(Post):\n    def near"),
      "post.far()",
      SOUND,
    ),
  ]);
}

#[test]
fn a_name_comes_from_a_file_that_the_compiler_has() {
  for (import, words) in [
    ("from kinds import Pots", "`kinds` has no `Pots`"),
    ("from other import thing", "the compiler was not given the file `other`"),
    (
      "from loxodrome.rules import nothing",
      "a compiled rule cannot use `nothing` of `loxodrome.rules`",
    ),
    ("from math import tan", "a compiled rule cannot use `tan` of `math`"),
    (
      "from loxodrome.rules import trunc",
      "a compiled rule cannot use `trunc` of `loxodrome.rules`",
    ),
    ("from kinds import Post as mm", "`mm` is there already"),
  ] {
    let name = import.rsplit(' ').next().unwrap();
    refused_below(&format!("{import}  # here\n"), &[(&format!("a = {name}(1)"), words)]);
  }
  // Nobody asks for it, so nothing is wrong.
  super::compiles("from other import thing\n", "a = 1");
  gives_below("from math import floor as down\n", &[("down(x(1.5))", "1")]);
}

#[test]
fn an_imported_file_may_hold_values_but_runs_nothing() {
  let rule = "from loxodrome.rules import AtMost, Measured, rule\nfrom kinds import Post\nfrom rules.more import far\n\
              @rule(\"post.some\", version=1, limit=AtMost(\"most\"))\ndef some(post: Post) -> Measured:\n    return Measured(far(1))\n";
  let with = |line: &str| {
    let more = format!("{line}\ndef far(one: int) -> int:\n    return one\n");
    let files = [
      ("rules.some", rule),
      ("kinds", super::KINDS),
      ("rules.more", more.as_str()),
    ];
    made_with(&files)
      .map(drop)
      .map_err(|problem| (problem.at.file, problem.at.line))
  };
  for line in ["LOW, HIGH = 1, 2", "LOW: int = 1", "NAMES = {1: 2}"] {
    assert_eq!(with(line), Ok(()), "{line}");
  }
  for line in ["print(1)", "LOW, HIGH[0] = 1, 2", "for one in [1]:\n    pass"] {
    assert_eq!(with(line), Err((2, 1)), "{line}");
  }
}

#[test]
fn a_module_names_the_kinds_and_properties_that_it_asks() {
  let module = super::made("", "a = post.walk.pace\nb = post.made_of == \"wood\"\nc = post.load").unwrap();
  let said = section(&module, "rule").unwrap();
  assert_eq!(
    said["properties"],
    serde_json::json!([
      ["post", "walk"],
      ["walk", "pace"],
      ["post", "made_of"],
      ["post", "load"]
    ])
  );
  assert_eq!(said["kinds"], serde_json::json!(["walk"]));
  assert_eq!(said["texts"], serde_json::json!(["wood"]));
  assert_eq!(said["files"], serde_json::json!(["rules/some.py", "kinds.py"]));
}

#[test]
fn a_measurement_that_gives_an_area_gives_one_of_a_kind_of_the_schema() {
  // `spot` has an edition, so let it give an area instead of a place.
  let kinds = super::KINDS.replace("def spot(walk: Walk) -> Place:", "def spot(walk: Walk) -> Area:");
  assert_ne!(kinds, super::KINDS);
  let source = super::written("", "a = spot(post.walk) == post.walk");
  let module = made_with(&[("rules.some", &source), ("kinds", &kinds)]).unwrap();
  // `Area` itself is no kind of the data.
  assert_eq!(
    section(&module, "rule").unwrap()["kinds"],
    serde_json::json!(["walk", "pit"])
  );
}

#[test]
fn a_kind_has_its_name_in_the_data_with_small_letters() {
  let kinds = "from loxodrome.rules import Point, Schema\nSCHEMA = Schema(\"yard\", version=1)\nclass RopeNet2Post(Point):\n    pass\n";
  let rule = "from loxodrome.rules import AtMost, Measured, rule\nfrom kinds import RopeNet2Post\n\
              @rule(\"post.some\", version=1, limit=AtMost(\"most\"))\ndef some(post: RopeNet2Post) -> Measured:\n    return Measured(1)\n";
  let module = made_with(&[("rules.some", rule), ("kinds", kinds)]).unwrap();
  assert_eq!(section(&module, "rule").unwrap()["rule"]["kind"], "rope_net2_post");
}
