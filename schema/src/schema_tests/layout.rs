//! How the kinds and their properties are numbered, and what changes that.

use serde_json::{Value, json};

use super::{YARD, yard};
use crate::layout::{Layout, camel, table};
use crate::read;

#[test]
fn a_kind_with_parts_has_no_number_and_each_property_one() {
  let said: Value = serde_json::from_str(&yard().json()).unwrap();
  let kinds = said["kinds"].as_array().unwrap();
  let kinds: Vec<_> = kinds
    .iter()
    .map(|one| (one["name"].as_str().unwrap(), one["number"].clone()))
    .collect();
  assert_eq!(kinds, [("frame", json!(null)), ("slide", json!(0)), ("post", json!(1))]);
  let mut numbers = Vec::new();
  for kind in said["kinds"].as_array().unwrap() {
    for one in kind["properties"].as_array().unwrap() {
      numbers.push(format!(
        "{}.{} {}",
        kind["name"].as_str().unwrap(),
        one["name"].as_str().unwrap(),
        one["number"]
      ));
    }
  }
  let wanted = [
    "frame.drawing 0",
    "frame.posts 1",
    // What it has of the frame has its number already.
    "slide.height 2",
    "post.spot 3",
    "post.steps 4",
    "post.load 5",
    "post.made_of 6",
    "post.next_post 7",
    "post.carries 8",
  ];
  assert_eq!(numbers, wanted);
}

#[test]
fn a_part_has_the_shape_and_the_properties_of_its_whole() {
  let yard = yard();
  let slide = &yard.kinds["slide"];
  assert_eq!(
    (slide.shape.as_str(), slide.is.as_slice()),
    ("line", &["frame".to_owned()][..])
  );
  assert_eq!(
    slide.properties.keys().collect::<Vec<_>>(),
    ["drawing", "posts", "height"]
  );
  assert_eq!(yard.kinds["post"].shape, "point");
  assert!(yard.is("slide", "frame") && yard.is("slide", "slide"));
  assert!(!yard.is("frame", "slide") && !yard.is("post", "frame") && !yard.is("rope", "rope"));
}

#[test]
fn only_what_a_module_relies_on_changes_the_digest() {
  let before = yard();
  let with = |was: &str, now: &str| {
    assert_eq!(YARD.matches(was).count(), 1, "{was}");
    read("yard.toml", &YARD.replace(was, now)).unwrap()
  };
  for (was, now) in [
    ("version = 3", "version = 4"),
    ("\"Steps on it.\"", "\"Its steps.\""),
    ("\"What a rope hangs from.\"", "\"It carries a rope.\""),
    ("\"How far a frame hangs down.\"", "\"Its sag.\""),
    ("{ kg = 1000, g = 1 }", "{ g = 1, kg = 1000 }"),
  ] {
    assert_eq!(with(was, now).digest(), before.digest(), "{now}");
  }
  for (was, now) in [
    ("{ kg = 1000, g = 1 }", "{ kg = 1001, g = 1 }"),
    ("unit = \"mm\"", "unit = \"cm\""),
    ("at_least = 2", "at_least = 1"),
    (
      "[\"wood\", \"hard steel\", \"2x4\"]",
      "[\"hard steel\", \"wood\", \"2x4\"]",
    ),
    ("[kind.Post.steps]", "[kind.Post.rungs]"),
    ("limits_by = [\"made_of\"]", "limits_by = []"),
  ] {
    assert_ne!(with(was, now).digest(), before.digest(), "{now}");
  }
}

#[test]
fn a_measurement_counts_by_what_it_takes_and_not_by_the_names() {
  let declared = |was: &str, now: &str| read("yard.toml", &YARD.replace(was, now)).unwrap().declared();
  let before = yard().declared();
  assert_eq!(declared("takes = { frame = ", "takes = { beam = "), before);
  assert_eq!(declared("How far a frame hangs down.", "Its sag."), before);
  assert_ne!(declared("times = \"whole number\"", "times = \"number\""), before);
  assert_ne!(declared("{ list = \"Weight\" }", "\"Weight\""), before);
  assert_ne!(
    declared("gives = \"Length\"\nmay_be_none = true", "gives = \"Length\""),
    before
  );
  assert_ne!(
    declared(
      "frame = \"Frame\", loads = { list = \"Weight\" }",
      "loads = { list = \"Weight\" }, frame = \"Frame\""
    ),
    before
  );
}

#[test]
fn a_measurement_of_the_schema_hides_the_one_of_the_engine() {
  let from = |layout: &Layout| -> Vec<_> {
    let all = layout.callable().into_iter();
    all
      .map(|one| (one.name, one.from))
      .filter(|one| ["sag", "crossings"].contains(&one.0.as_str()))
      .collect()
  };
  let own = "\n[measure.crossings]\nabout = \"Its own.\"\ntakes = { frame = \"Frame\" }\ngives = \"Length\"\n";
  let own = read("yard.toml", &(YARD.to_owned() + own)).unwrap();
  let named = |all: &[(&str, &'static str)]| all.iter().map(|one| (one.0.to_owned(), one.1)).collect::<Vec<_>>();
  assert_eq!(from(&yard()), named(&[("sag", "measure"), ("crossings", "core")]));
  assert_eq!(from(&own), named(&[("sag", "measure"), ("crossings", "measure")]));
}

#[test]
fn a_required_list_has_at_least_one() {
  let posts = |said: &str| {
    read("yard.toml", &YARD.replace("at_least = 2", said)).unwrap().kinds["frame"].properties["posts"].minimum()
  };
  assert_eq!(posts("at_least = 2"), 2);
  assert_eq!(posts("required = true"), 1);
  assert_eq!(posts("required = true\nat_least = 3"), 3);
  assert_eq!(posts("at_least = 0"), 0);
}

#[test]
fn a_name_has_one_form_in_the_data_and_one_in_code() {
  for (class, name) in [
    ("RopeNet", "rope_net"),
    ("Post", "post"),
    ("Net2Go", "net2_go"),
    ("ABCar", "abcar"),
  ] {
    assert_eq!(table(class), name);
  }
  for (name, class) in [("age_group", "AgeGroup"), ("a__b", "AB"), ("end_", "End"), ("n2", "N2")] {
    assert_eq!(camel(name), class);
  }
}
