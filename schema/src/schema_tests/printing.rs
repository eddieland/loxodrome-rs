//! What is printed for Python, Rust and TypeScript. Each case looks for the
//! line that says one thing.

use super::{YARD, yard};
use crate::{python, read, rust, typescript};

#[track_caller]
fn has(printed: &str, lines: &[&str]) {
  let missing: Vec<_> = lines.iter().filter(|line| !printed.contains(**line)).collect();
  assert!(missing.is_empty(), "{missing:#?} is not in:\n{printed}");
}

/// What stands between a line and the next one that begins like it.
#[track_caller]
fn part<'a>(printed: &'a str, from: &str, to: &str) -> &'a str {
  let start = printed.find(from).unwrap_or_else(|| panic!("no {from} in:\n{printed}"));
  let rest = &printed[start..];
  &rest[..rest[1..].find(to).map_or(rest.len(), |end| end + 1)]
}

#[test]
fn python_has_a_class_for_each_kind_below_its_base() {
  let printed = python::print(&yard());
  has(
    &printed,
    &[
      "class Weight(Quantity):",
      "    units = {\"kg\": 1000, \"g\": 1}",
      "class Frame(Line):",
      "class Slide(Frame):",
      "class Post(Point):",
      "SCHEMA = Schema(\"yard\", version=3, limits_by=(\"made_of\",))",
    ],
  );
  // It has the others of the frame.
  let slide = part(&printed, "class Slide", "\nclass ");
  assert!(
    slide.contains("height: Length = value(unit=\"mm\")") && !slide.contains("posts"),
    "{slide}"
  );
}

#[test]
fn python_says_what_a_property_holds_and_whether_it_can_be_none() {
  has(
    &python::print(&yard()),
    &[
      "    drawing: GeoLine = value()\n",
      "    posts: Links[Post] = link(at_least=2)\n",
      "    spot: GeoPoint | None = value()\n",
      "    steps: int = value()\n",
      "    load: Weight | None = value(unit=\"kg\")\n",
      "    made_of: Literal[\"wood\", \"hard steel\", \"2x4\"] = value()\n    \"Its \\\"stuff\\\".\"\n",
      "    next_post: Post | None = link()\n",
      "    carries: Links[Frame] = reverse(lambda: Frame.posts)\n",
      "@measurement\ndef sag(frame: Frame, loads: Iterable[Weight], times: int) -> Length | None:\n",
    ],
  );
}

#[test]
fn python_imports_what_it_names_and_no_more() {
  let imports = |text: &str| {
    let printed = python::print(&read("yard.toml", text).unwrap());
    let line = printed
      .lines()
      .find(|line| line.starts_with("from loxodrome.rules"))
      .unwrap();
    let names = line
      .trim_start_matches("from loxodrome.rules import ")
      .split(", ")
      .map(str::to_owned);
    (
      names.collect::<Vec<_>>(),
      printed.contains("from typing import Literal"),
    )
  };
  let (names, literal) = imports(YARD);
  for name in [
    "GeoLine",
    "GeoPoint",
    "Links",
    "Quantity",
    "Length",
    "link",
    "reverse",
    "value",
    "measurement",
  ] {
    assert!(names.contains(&name.to_owned()), "{name} is not in {names:?}");
  }
  assert!(literal);
  let small = "name = \"a\"\nversion = 1\ncrs = \"OGC:CRS84\"\n[kind.Bin]\nabout = \"b\"\n[kind.Bin.full]\nabout = \"b\"\nholds = \"yes or no\"";
  let (names, literal) = imports(small);
  for name in ["GeoLine", "Links", "Quantity", "link", "reverse", "measurement"] {
    assert!(!names.contains(&name.to_owned()), "{name} is in {names:?}");
  }
  assert!(!literal);
}

#[test]
fn a_text_of_the_schema_cannot_leave_its_quotes() {
  let about = |text: &str| YARD.replace("\"Steps on it.\"", &format!("'''{text}'''"));
  let printed = python::print(&read("yard.toml", &about(r#"a \ b """ c"#)).unwrap());
  has(&printed, &[r#"    "a \\ b \"\"\" c""#]);
  let printed = typescript::print(&read("yard.toml", &about("a */ b")).unwrap());
  has(&printed, &["/** a * / b */"]);
}

#[test]
fn rust_reads_each_property_by_its_number() {
  let printed = rust::print(&yard());
  has(
    &printed,
    &[
      "  Weight,\n  &[(\"kg\", 1000.0), (\"g\", 1.0)]\n",
      "pub struct Slide(i32);",
      "impl loxodrome_rules::Line for Slide {}",
      "impl loxodrome_rules::Point for Post {}",
      "impl ::std::convert::From<Slide> for Frame {",
    ],
  );
  let slide = part(&printed, "impl Slide {", "\n}\n");
  has(
    slide,
    &[
      "pub fn drawing(self) -> loxodrome_rules::GeoLine {\n    printed::drawn(loxodrome_rules::GeoLine::read(self.0, 0))\n",
      "pub fn posts(self) -> loxodrome_rules::Known<Vec<Post>> {\n    printed::several(self.0, 1, 2)\n",
      "pub fn height(self) -> loxodrome_rules::Known<loxodrome_rules::Length> {\n    printed::known(self.0, 2)\n",
    ],
  );
  let post = part(&printed, "impl Post {", "\n}\n");
  has(
    post,
    &[
      "pub fn spot(self) -> Option<loxodrome_rules::GeoPoint> {\n    loxodrome_rules::GeoPoint::read(self.0, 3)\n",
      "pub fn steps(self) -> loxodrome_rules::Known<i64> {\n    printed::known(self.0, 4)\n",
      "pub fn load(self) -> loxodrome_rules::Known<Option<Weight>> {\n    printed::maybe(self.0, 5)\n",
      "printed::one_of(self.0, 6, 0, &[PostMadeOf::Wood, PostMadeOf::HardSteel, PostMadeOf::Is2x4])",
      "pub fn next_post(self) -> loxodrome_rules::Known<Option<Post>> {\n    printed::maybe_linked(self.0, 7)\n",
      "pub fn carries(self) -> loxodrome_rules::Known<Vec<Frame>> {\n    printed::several(self.0, 8, 0)\n",
    ],
  );
}

#[test]
fn nothing_printed_for_rust_panics_by_itself() {
  // The place of a panic goes into the module, and this file lies in Cargo's
  // build folder.
  let printed = rust::print(&read("yard.toml", &(YARD.to_owned() + "\n[quantity.Angle]\n")).unwrap());
  assert!(printed.contains("pub fn turns("));
  for call in [".expect(", ".unwrap(", "panic!", "assert", "unreachable!"] {
    assert!(!printed.contains(call), "{call}");
  }
}

#[test]
fn rust_has_one_type_for_the_choices_of_a_kind_and_its_parts() {
  let choices = "\n[kind.Frame.age]\nabout = \"For whom.\"\nchoice = [\"all\", \"toddlers\"]\n";
  let printed = rust::print(&read("yard.toml", &(YARD.to_owned() + choices)).unwrap());
  for (name, count) in [("PostMadeOf", 1), ("FrameAge", 1), ("SlideAge", 0)] {
    assert_eq!(printed.matches(&format!("pub enum {name} {{")).count(), count, "{name}");
  }
}

#[test]
fn rust_covers_a_kind_by_the_numbers_of_its_parts() {
  let printed = rust::print(&yard());
  let kinds = |class: &str| {
    let one = part(&printed, &format!("impl loxodrome_rules::Thing for {class} "), "\n}\n");
    one
      .lines()
      .find(|line| line.contains("const KINDS"))
      .unwrap()
      .trim()
      .to_owned()
  };
  assert_eq!(kinds("Frame"), "const KINDS: &'static [i32] = &[0];");
  assert_eq!(kinds("Slide"), "const KINDS: &'static [i32] = &[0];");
  assert_eq!(kinds("Post"), "const KINDS: &'static [i32] = &[1];");
}

#[test]
fn rust_hands_a_measurement_what_it_takes_in_order() {
  has(
    &rust::print(&yard()),
    &[
      "pub fn sag(frame: Frame, loads: &[Weight], times: i64) -> loxodrome_rules::Known<Option<loxodrome_rules::Length>> {",
      "measure::sag(printed::Passed::out(frame), printed::Passed::out(loads), printed::Passed::out(times))",
      // A list goes as its number, and what is counted as a float.
      "      sag(frame: i32, loads: i32, times: f64) -> f64;",
      "  pub type sag = fn(Frame, Vec<Weight>, i64) -> loxodrome_rules::Known<Option<loxodrome_rules::Length>>;",
    ],
  );
}

#[test]
fn typescript_reads_each_property_by_its_number() {
  let printed = typescript::print(&yard());
  has(
    &printed,
    &[
      "export class Weight extends lox.Quantity<\"Weight\", \"kg\" | \"g\"> {\n  static readonly units = { \"kg\": 1000, \"g\": 1 };",
      "export class Frame extends lox.Line {",
      "export class Slide extends Frame {",
      "export class Post extends lox.Point {",
      "    return lox._geometry(this, 0, 0, lox.GeoLine)!;",
      "  get posts(): readonly Post[] {\n    return lox._several(this, 1, Post, 2);",
      "  get height(): lox.Length {\n    return lox._there(lox._number(this, 2, (count) => new lox.Length(count)), \"missing_value\", this, 2);",
      "  get spot(): lox.GeoPoint | null {\n    return lox._geometry(this, 3, 3, lox.GeoPoint);",
      "  get steps(): number {\n    return lox._there(lox._number(this, 4, Number), \"missing_value\", this, 4);",
      "  get load(): Weight | null {\n    return lox._number(this, 5, (count) => new Weight(count));",
      "  get madeOf(): \"wood\" | \"hard steel\" | \"2x4\" {",
      "lox._text(this, 6, 0, [\"wood\", \"hard steel\", \"2x4\"])",
      "  get nextPost(): Post | null {\n    return lox._one(this, 7, Post);",
      "  static readonly posts: lox.Link<Frame, Post> = { name: \"posts\", number: 1, from: Frame, to: () => Post, minimum: 2 };",
      "  static readonly carries: lox.Link<Post, Frame> = { name: \"carries\", number: 8, from: Post, to: () => Frame };",
    ],
  );
}

#[test]
fn typescript_opens_a_drawing_with_the_heights_that_it_has() {
  let heights = "\"\nunit = \"mm\"\ndatum = \"yard\"";
  for (holds, end, survey, class) in [
    ("line", "\"", 0, "GeoLine"),
    ("line_z", heights, 1, "GeoLineZ"),
    ("line_maybe_z", heights, 2, "GeoLineMaybeZ"),
  ] {
    let text = YARD.replacen("holds = \"line\"", &format!("holds = \"{holds}{end}"), 1);
    let layout = crate::read("yard.toml", &text).unwrap();
    let wanted = format!("    return lox._geometry(this, 0, {survey}, lox.{class})!;");
    has(&typescript::print(&layout), &[&wanted]);
  }
}

#[test]
fn typescript_puts_a_class_below_the_one_that_it_extends() {
  // The part comes first in the file only if its whole is a part too.
  let more = "\n[kind.Chute]\nis = \"Slide\"\nabout = \"Closed.\"\n[kind.Bin]\nabout = \"A bin.\"\n";
  let printed = typescript::print(&read("yard.toml", &format!("{YARD}{more}")).unwrap());
  let at = |class: &str| printed.find(&format!("export class {class} ")).unwrap();
  assert!(at("Frame") < at("Slide") && at("Slide") < at("Chute"));
}

#[test]
fn typescript_hands_a_measurement_what_it_takes_in_order() {
  has(
    &typescript::print(&yard()),
    &[
      "export const sag = (frame: Frame, loads: readonly Weight[], times: number): lox.Length | null => \
       lox._measuredOrNone(\"measure.sag\", \"iid-d\", [frame, loads, lox._whole(times)], (raw) => new lox.Length(raw));",
    ],
  );
}
