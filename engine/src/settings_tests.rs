//! Tests of the numbers of a rule: what its file and a profile can set, in
//! which unit, and how far. A thing has to be wide enough, and may stand by a
//! path of some width.

use serde_json::{Value, json};
use toml::de::DeTable;

use crate::rule::{Section, Unit, named_count};
use crate::schema::Schema;
use crate::settings::{Settings, fill, shared, validation, whole};
use crate::tests::{schema, signed};

const FILE: &str = "severity = \"warning\"\nmin_width_mm = 100\nrange = [50, 200]\nwhy = \"a pram\"\n";

/// The schema with two numbers that several rules share.
fn layout() -> Value {
  let mut schema = schema();
  schema["limits_by"] = json!(["sort"]);
  schema["shared"] = json!({
    "pram_mm": {"of": "Length", "value": 80, "range": [70, 90], "why": "the widest pram"},
    "rope_um": {"of": "Length", "value": 80, "why": "a rope"},
    "guests": {"of": null, "value": 4, "range": [1, 9], "why": "a table"},
  });
  signed(schema)
}

fn rule() -> Value {
  json!({
    "format": 3, "words_of_core": 3, "schema": layout()["digest"], "words": {}, "properties": [["thing", "width"]],
    "rule": {
      "id": "thing.wide", "version": 7, "text": "Wide.", "kind": "thing", "link": null, "numbers": [],
      "limit": {"name": "min_width_mm", "of": "Length", "stricter": -1},
    },
    "examples": [],
  })
}

/// A rule whose further numbers are these, and more that it says.
fn with(numbers: Value, more: Value) -> Value {
  let mut rule = rule();
  rule["rule"]["numbers"] = numbers;
  for (name, value) in more.as_object().unwrap() {
    rule["rule"][name] = value.clone();
  }
  rule
}

/// What holds with this file beside the rule and with this profile.
fn laid(rule: &Value, file: &str, profile: &str) -> Result<Settings, String> {
  let schema = Schema::read(&layout().to_string())?;
  let section = Section::read(&schema, &fill(&layout().to_string(), &rule.to_string(), file)?)?;
  let name = rule["rule"]["limit"]["name"].as_str().unwrap();
  let unit = Unit::named(&schema, name, if name.ends_with("_mm") { "Length" } else { "" })?;
  let mut settings = Settings::of(&schema, &section.rule, &unit, &[2])?;
  settings.lay(&schema, &section, &unit, &[2], profile)?;
  Ok(settings)
}

/// The number that the rule compares with.
fn limit(settings: &Settings) -> Option<f64> {
  settings.limit.into()
}

#[track_caller]
fn refused(rule: &Value, cases: &[(&str, &str, &str)]) {
  for (file, profile, words) in cases {
    match laid(rule, file, profile) {
      Ok(_) => panic!("`{file}` with `{profile}` is taken"),
      Err(text) => assert!(
        text.contains(words),
        "`{file}` with `{profile}` is refused with: {text}"
      ),
    }
  }
}

#[test]
fn a_shared_number_brings_its_reason_and_its_range() {
  let file = "severity = \"error\"\nmin_width_mm = \"pram_mm\"\n";
  assert_eq!(limit(&laid(&rule(), file, "").unwrap()), Some(80.0));
  let said: Value = serde_json::from_str(&fill(&layout().to_string(), &rule().to_string(), file).unwrap()).unwrap();
  assert_eq!(said["rule"]["limit"]["why"], "the widest pram");
  assert_eq!(
    (&said["rule"]["limit"]["shared"], &said["rule"]["range"]),
    (&json!("pram_mm"), &json!([70, 90]))
  );
  refused(
    &rule(),
    &[
      (
        &format!("{file}why = \"mine\""),
        "",
        "Keep why and range with pram_mm in schema.toml",
      ),
      (
        &format!("{file}range = [1, 100]"),
        "",
        "Keep why and range with pram_mm in schema.toml",
      ),
      (
        "severity = \"error\"\nmin_width_mm = \"cart_mm\"",
        "",
        "give a whole number or a name in [shared] of schema.toml, not \"cart_mm\"",
      ),
      (
        "severity = \"error\"\nmin_width_mm = \"guests\"",
        "",
        "min_width_mm and guests must have the same quantity and unit",
      ),
      (
        "severity = \"error\"\nmin_width_mm = \"rope_um\"",
        "",
        "min_width_mm and rope_um must have the same quantity and unit",
      ),
    ],
  );
}

#[test]
fn a_profile_changes_a_shared_number_in_each_rule_that_names_it() {
  let seats = json!([{"name": "max_seats", "of": null, "stricter": 1}]);
  let both = with(seats, json!({}));
  let file = "severity = \"error\"\nmin_width_mm = \"pram_mm\"\n[numbers]\nmax_seats = \"guests\"\n";
  let profile = |lines: &str| format!("[shared]\nversion = 1\nwhy = \"twins\"\n{lines}\n");
  let numbers = |profile: &str| {
    let settings = laid(&both, file, profile).unwrap();
    (limit(&settings).unwrap(), settings.slots()[0].value.unwrap())
  };
  assert_eq!(numbers(""), (80.0, 4));
  assert_eq!(numbers(&profile("pram_mm = 90")), (90.0, 4));
  assert_eq!(numbers(&profile("guests = 9")), (80.0, 9));
  // What it says of the rule itself goes before.
  let own = "[\"thing.wide\"]\nversion = 7\nwhy = \"here\"\nmin_width_mm = 75\n";
  assert_eq!(numbers(&(profile("pram_mm = 90\nguests = 2") + own)), (75.0, 2));
  refused(
    &both,
    &[
      (file, &profile("pram_mm = 91"), "pram_mm = 91, and it can be 70 to 90"),
      (
        file,
        &profile("cart_mm = 90"),
        "No shared number cart_mm in schema.toml",
      ),
      (file, &profile("pram_mm = 80.5"), "Use a whole number for pram_mm"),
      (
        file,
        "[shared]\nversion = 1\npram_mm = 90",
        "Give [shared] a why for the review",
      ),
      (
        file,
        "[shared]\nversion = 2\nwhy = \"twins\"\npram_mm = 90",
        "set version = 1",
      ),
      (file, "[shared]\nwhy = \"twins\"\npram_mm = 90", "set version = 1"),
    ],
  );
  // Also one that this rule does not use.
  refused(
    &rule(),
    &[(FILE, &profile("guests = 10"), "guests = 10, and it can be 1 to 9")],
  );
}

#[test]
fn a_shared_number_is_one_whole_number_with_a_reason() {
  let read = |name: &str, lines: &str| {
    let table = DeTable::parse(lines).unwrap();
    shared(name, table.get_ref()).map(drop)
  };
  assert_eq!(
    read("pram_mm", "of = \"Length\"\nvalue = 80\nwhy = \"so\"\nrange = [1, 90]"),
    Ok(())
  );
  for (name, lines, words) in [
    ("pram_mm", "value = 80", "pram_mm needs why"),
    ("pram_mm", "why = \"so\"", "pram_mm needs a whole value"),
    (
      "pram_mm",
      "value = 80\nwhy = \"so\"\nseverity = \"error\"",
      "Use of, value, why and range for shared number pram_mm",
    ),
    (
      "pram_mm",
      "of = 3\nvalue = 80\nwhy = \"so\"",
      "Name a quantity for pram_mm",
    ),
    (
      "pram-mm",
      "value = 80\nwhy = \"so\"",
      "Give `pram-mm` a shared name with letters, digits and underscores",
    ),
    ("version", "value = 80\nwhy = \"so\"", "Give `version` a shared name"),
  ] {
    assert!(read(name, lines).unwrap_err().contains(words), "{name}: {lines}");
  }
}

#[test]
fn a_profile_is_made_for_one_version_and_stays_in_the_range() {
  let profile = |lines: &str| format!("[\"thing.wide\"]\nwhy = \"narrow\"\n{lines}\n");
  for value in [50, 200] {
    let settings = laid(&rule(), FILE, &profile(&format!("version = 7\nmin_width_mm = {value}")));
    assert_eq!(limit(&settings.unwrap()), Some(f64::from(value)));
  }
  // Another severity needs no version.
  assert_eq!(
    laid(&rule(), FILE, &profile("severity = \"info\""))
      .unwrap()
      .severity
      .name(),
    "info"
  );
  refused(
    &rule(),
    &[
      (
        FILE,
        &profile("version = 7\nmin_width_mm = 49"),
        "min_width_mm = 49, and it can be 50 to 200",
      ),
      (
        FILE,
        &profile("version = 7\nmin_width_mm = 201"),
        "min_width_mm = 201, and it can be 50 to 200",
      ),
      (
        FILE,
        &profile("min_width_mm = 60"),
        "a number is chosen for one version of a rule: add `version = 7`",
      ),
      (
        FILE,
        &profile("version = 6\nmin_width_mm = 60"),
        "Update the profile for version 7 of the rule because it specifies version 6.",
      ),
      (
        &FILE.replace("range = [50, 200]\n", ""),
        &profile("version = 7\nmin_width_mm = 60"),
        "nobody else may set min_width_mm",
      ),
      (FILE, "[\"thing.wide\"]\nseverity = \"info\"", "it needs `why`"),
      (
        &FILE.replace("100", "201"),
        "",
        "min_width_mm = 201 lies outside of its own range",
      ),
    ],
  );
}

#[test]
fn a_file_has_only_words_that_a_rule_knows() {
  refused(
    &rule(),
    &[
      (
        &FILE.replace("warning", "fatal"),
        "",
        "`severity` is \"error\", \"warning\" or \"info\", not \"fatal\"",
      ),
      (
        &FILE.replace("[50, 200]", "[200, 50]"),
        "",
        "`range` is the smallest and the largest number that others may set",
      ),
      (
        &FILE.replace("[50, 200]", "[50, 50]"),
        "",
        "`range` is the smallest and the largest number that others may set",
      ),
      (
        &FILE.replace("a pram", "  "),
        "",
        "`why` is a text, for whoever reviews it",
      ),
      (&format!("{FILE}trial = 1"), "", "`trial` is true or false"),
      (
        &format!("{FILE}when = \"later\""),
        "",
        "`when` is one of instant, debounced, on demand, batch",
      ),
      (
        &format!("{FILE}width = 1"),
        "",
        "there is no `width` here. There are: min_width_mm, severity",
      ),
      (&format!("{FILE}version = 7"), "", "there is no `version` here"),
      (
        &FILE.replace("100", "100.5"),
        "",
        "Use a whole number for `min_width_mm` in its named unit",
      ),
      (
        "severity = \"error\"\nwhy = \"so\"",
        "",
        "it needs `min_width_mm`. The smallest file is",
      ),
    ],
  );
  for when in ["instant", "debounced", "on demand", "batch"] {
    assert_eq!(
      laid(&rule(), &format!("{FILE}when = \"{when}\""), "").unwrap().when,
      when
    );
  }
  assert!(laid(&rule(), &format!("{FILE}trial = true"), "").unwrap().trial);
}

#[test]
fn a_comparison_is_chosen_once_for_each_limit() {
  let exact = |more: Value, file: &str| laid(&with(json!([]), more), &format!("{FILE}{file}"), "").map(|one| one.exact);
  let limit = |exact: Value| json!({"limit": {"name": "min_width_mm", "of": "Length", "stricter": -1, "exact": exact}});
  assert_eq!(exact(json!({}), ""), Ok(false));
  assert_eq!(exact(json!({}), "[comparison]\nmin_width_mm = \"exact\""), Ok(true));
  assert_eq!(exact(json!({}), "[comparison]\nmin_width_mm = \"rounded\""), Ok(false));
  assert_eq!(exact(limit(json!(true)), ""), Ok(true));
  assert_eq!(
    exact(limit(json!(true)), "[comparison]\nmin_width_mm = \"exact\""),
    Ok(true)
  );
  for (more, file, words) in [
    (
      limit(json!(true)),
      "[comparison]\nmin_width_mm = \"rounded\"",
      "The comparison for min_width_mm disagrees with the rule",
    ),
    (
      limit(json!(false)),
      "[comparison]\nmin_width_mm = \"exact\"",
      "The comparison for min_width_mm disagrees with the rule",
    ),
    (
      json!({}),
      "[comparison]\nmin_width_mm = \"about\"",
      "Choose exact or rounded for min_width_mm",
    ),
    (
      json!({}),
      "[comparison]\nwidth = \"exact\"",
      "Choose a limit or the first name of a band under [comparison], not width",
    ),
    (
      json!({}),
      "comparison = \"exact\"",
      "Give each limit a choice under [comparison]",
    ),
    (limit(json!(1)), "", "Give exact as true or false for min_width_mm"),
  ] {
    let text = exact(more, file).unwrap_err();
    assert!(text.contains(words), "`{file}`: {text}");
  }
}

#[test]
fn each_further_number_has_a_value_and_a_reason() {
  let rule = with(
    json!([
      {"name": "ahead_mm", "of": "Length", "stricter": 0},
      {"name": "max_seats", "of": null, "stricter": 1},
    ]),
    json!({}),
  );
  let file = |numbers: &str| format!("{FILE}[numbers]\n{numbers}");
  let ahead = "ahead_mm = { value = 80, why = \"a look\" }\n";
  let sound = file(&format!(
    "{ahead}max_seats = {{ value = 2, why = \"room\", range = [1, 5] }}"
  ));
  let settings = laid(&rule, &sound, "").unwrap();
  assert_eq!(
    settings.slots().iter().map(|one| one.value).collect::<Vec<_>>(),
    [Some(80), Some(2)]
  );
  let profile = |lines: &str| format!("[\"thing.wide\"]\nversion = 7\nwhy = \"more\"\n{lines}");
  assert_eq!(
    laid(&rule, &sound, &profile("max_seats = 5")).unwrap().slots()[1].value,
    Some(5)
  );
  refused(
    &rule,
    &[
      (&sound, &profile("max_seats = 6"), "max_seats = 6, and it can be 1 to 5"),
      (
        &sound,
        &profile("ahead_mm = 81"),
        "nobody else may set ahead_mm: its file has no range",
      ),
      (
        &file(ahead),
        "",
        "Add max_seats = { value = …, why = … } under [numbers]",
      ),
      (&file("ahead_mm = { value = 80 }"), "", "ahead_mm needs why"),
      (&file("ahead_mm = { why = \"a look\" }"), "", "ahead_mm needs a value"),
      (
        &file("ahead_mm = { value = 80, why = \"a look\", unit = \"mm\" }"),
        "",
        "ahead_mm has no `unit`. Use value, why and range",
      ),
      (
        &file("ahead_mm = { value = 80, why = \"a look\", range = [1, 79] }"),
        "",
        "ahead_mm = 80, and it can be 1 to 79",
      ),
      (
        &file("ahead_mm = \"pram_mm\""),
        "",
        "Give input ahead_mm its own value and why",
      ),
      (
        &file("behind_mm = { value = 1, why = \"so\" }"),
        "",
        "Remove `behind_mm` from [numbers] or declare it in the rule",
      ),
      (
        &file("ahead_mm = { value = 9007199254741, why = \"far\" }"),
        "",
        "ahead_mm is too large in its smallest unit",
      ),
    ],
  );
}

#[test]
fn a_rule_declares_numbers_that_can_be_compared() {
  let numbers = "[numbers]\nn_mm = { value = 1, why = \"so\" }";
  for (number, words) in [
    (
      json!({"name": "n_mm", "of": "Length", "stricter": 2}),
      "n_mm: stricter must be -1, 0 or 1",
    ),
    (
      json!({"name": "n_mm", "of": "Length", "stricter": 0, "exact": true}),
      "Choose exact on a limit, not input n_mm",
    ),
    (
      json!({"name": "n_mm", "of": "Length", "stricter": 0, "break_at": true}),
      "Use break_at on a single limit, not n_mm",
    ),
    (
      json!({"name": "n_mm", "of": "Length", "stricter": 1, "break_at": true, "upper": "m_mm"}),
      "Use break_at on a single limit, not n_mm",
    ),
    (
      json!({"name": "why", "of": null, "stricter": 0}),
      "Rename `why` in the rule and in [numbers] because it is reserved",
    ),
    (
      json!({"name": " ", "of": null, "stricter": 0}),
      "Give each number a name in the rule and in [numbers]",
    ),
    (
      json!({"name": "min_width_mm", "of": "Length", "stricter": 0}),
      "Declare `min_width_mm` only once in the rule",
    ),
    (
      json!({"name": "n_mm", "of": "Weight", "stricter": 0}),
      "the schema has no quantity Weight",
    ),
  ] {
    refused(
      &with(json!([number]), json!({})),
      &[(&format!("{FILE}{numbers}"), "", words)],
    );
  }
}

#[test]
fn a_band_leaves_room_between_its_ends() {
  let band = |exact: bool| json!({"limit": {"name": "min_width_mm", "of": "Length", "stricter": 1, "upper": "max_width_mm", "exact": exact}});
  let file = |low: i64, high: i64, more: &str| {
    format!(
      "severity = \"error\"\nmin_width_mm = {low}\nwhy = \"so\"\n{more}\n[numbers]\nmax_width_mm = {{ value = {high}, why = \"so\" }}"
    )
  };
  let check = |exact: bool, file: &str| laid(&with(json!([]), band(exact)), file, "").map(drop);
  // Rounded to whole numbers one has to lie between, and an exact one can
  // always lie there.
  assert_eq!(check(false, &file(10, 12, "")), Ok(()));
  assert_eq!(check(true, &file(10, 11, "")), Ok(()));
  let text = check(false, &file(10, 11, "")).unwrap_err();
  assert_eq!(
    text,
    "Leave at least one whole value between min_width_mm = 10 and max_width_mm = 11 for everywhere"
  );
  let text = check(true, &file(10, 10, "")).unwrap_err();
  assert_eq!(text, "min_width_mm = 10 must be below max_width_mm = 10 for everywhere");
  // An exception moves one end alone.
  let text = check(
    false,
    &file(10, 20, "except = [{ where = { sort = \"x\" }, min_width_mm = 19 }]"),
  )
  .unwrap_err();
  assert!(
    text.ends_with("min_width_mm = 19 and max_width_mm = 20 for sort = \"x\""),
    "{text}"
  );
  let both = "except = [{ where = { sort = \"x\" }, min_width_mm = 19, max_width_mm = 21 }]";
  assert_eq!(check(false, &file(10, 20, both)), Ok(()));
}

#[test]
fn both_ends_of_a_band_are_compared_alike() {
  let file = "severity = \"error\"\nmin_width_mm = 10\nwhy = \"so\"\n\
              [numbers]\nmax_width_mm = { value = 20, why = \"so\" }\n\
              low_mm = { value = 1, why = \"so\" }\nhigh_mm = { value = 5, why = \"so\" }";
  let band = |name: &str, upper: &str, exact: bool| json!({"name": name, "of": "Length", "stricter": 1, "upper": upper, "exact": exact});
  for (first, second) in [(true, false), (false, true)] {
    let limit = json!({"limit": band("min_width_mm", "max_width_mm", first)});
    let settings = laid(&with(json!([band("low_mm", "high_mm", second)]), limit), file, "").unwrap();
    let names = ["min_width_mm", "max_width_mm", "low_mm", "high_mm"];
    let is_exact = names.map(|name| settings.is_exact("min_width_mm", name));
    assert_eq!(is_exact, [first, first, second, second]);
  }
}

#[test]
fn no_limit_lies_beyond_what_the_rule_can_see() {
  let mm = |count: f64| json!({"count": count, "unit": "mm", "of": "Length"});
  let horizon = |count: f64| with(json!([]), json!({"horizon": mm(count), "reach": mm(500.0)}));
  assert!(laid(&horizon(200.0), FILE, "").is_ok());
  // The range counts too, since a profile can go there.
  refused(
    &horizon(199.0),
    &[(FILE, "", "min_width_mm = 200 is beyond the horizon of 199 mm")],
  );
  refused(&horizon(0.0), &[(FILE, "", "a horizon must be positive")]);
  assert!(laid(&horizon(500.0), FILE, "").is_ok());
  refused(&horizon(501.0), &[(FILE, "", "the search horizon is beyond reach")]);
}

#[test]
fn a_limit_on_the_distance_of_a_pair_needs_half_a_step_more() {
  let file = "severity = \"error\"\nn_mm = 100\nwhy = \"so\"";
  let pair = |stricter: i64, break_at: bool, exact: bool, within: f64| {
    let limit = json!({"name": "n_mm", "of": "Length", "stricter": stricter, "break_at": break_at, "exact": exact});
    let within = json!({"count": within, "unit": "um", "of": "Length"});
    let mut rule = with(
      json!([]),
      json!({"limit": limit, "distance_limits": ["n_mm"], "reach": within}),
    );
    rule["format"] = json!(crate::rule::FORMAT);
    rule["reads"] = json!(["near_pair"]);
    laid(&rule, file, "").map(drop)
  };
  // 100.4 mm still rounds to 100, and is so allowed by `<=` and not by `>`.
  for (stricter, break_at) in [(1, false), (-1, true)] {
    assert_eq!(pair(stricter, break_at, false, 100_500.0), Ok(()));
    let text = pair(stricter, break_at, false, 100_499.0).unwrap_err();
    assert!(
      text.contains("n_mm = 100 mm plus half a rounding step is beyond the horizon set by within = 100.499 mm"),
      "{text}"
    );
    assert_eq!(pair(stricter, break_at, true, 100_000.0), Ok(()));
  }
  for (stricter, break_at) in [(1, true), (-1, false)] {
    assert_eq!(pair(stricter, break_at, false, 100_000.0), Ok(()));
    let text = pair(stricter, break_at, false, 99_999.0).unwrap_err();
    assert!(text.starts_with("n_mm = 100 mm is beyond the horizon"), "{text}");
  }
}

#[test]
fn the_name_of_a_limit_ends_in_its_unit() {
  let schema = Schema::read(&layout().to_string()).unwrap();
  let unit = |name: &str, of: &str| Unit::named(&schema, name, of).map(|one| (one.name, one.factor));
  assert_eq!(unit("min_width_mm", "Length"), Ok(("mm".into(), 1000.0)));
  assert_eq!(unit("gap_um", "Length"), Ok(("um".into(), 1.0)));
  assert_eq!(unit("gap_in", "Length"), Ok(("in".into(), 25_400.0)));
  assert_eq!(unit("seats", ""), Ok((String::new(), 1.0)));
  for name in ["min_width", "mm", "widthmm"] {
    let wanted = format!("the name {name:?} does not say its unit: end it in one of _in, _mm, _um");
    assert_eq!(unit(name, "Length"), Err(wanted));
  }
}

#[test]
fn a_count_is_whole_in_the_unit_of_the_limit() {
  let schema = Schema::read(&layout().to_string()).unwrap();
  let length = |count: f64, unit: &str| json!({"count": count, "unit": unit, "of": "Length"});
  let mm = Unit::named(&schema, "n_mm", "Length").unwrap();
  let seats = Unit::named(&schema, "seats", "").unwrap();
  assert_eq!(mm.count(&schema, &length(5000.0, "um")), Ok(5.0));
  assert_eq!(seats.count(&schema, &json!(3)), Ok(3.0));
  for (unit, value, words) in [
    (
      &mm,
      length(5400.0, "um"),
      "is not a whole number of mm. Take a smaller unit",
    ),
    (&mm, json!(3), "the limit is a Length, and this is a whole number: 3"),
    (&mm, length(1.0, "yd"), "the schema has no Length in \"yd\""),
    (
      &mm,
      json!({"count": 1}),
      "a quantity has a `count`, a `unit` and the name that it is `of`",
    ),
    (&seats, json!(2.5), "2.5 is no whole number"),
    (
      &seats,
      length(1.0, "mm"),
      "the limit is a whole number, and this is a Length",
    ),
  ] {
    let text = unit.count(&schema, &value).unwrap_err();
    assert!(text.contains(words), "{text}");
  }
}

#[test]
fn a_reading_is_shown_on_its_own_side_of_a_whole_number() {
  assert_eq!(named_count(5000.0, 1000.0), 5.0);
  assert_eq!(named_count(5400.0, 1000.0), 5.4);
  // It is a little more, or less, and the division alone would hide that.
  let scale = 0.1;
  for count in 1..1000 {
    let edge = f64::from(count) * scale;
    assert_eq!(named_count(edge, scale), f64::from(count));
    assert!(named_count(edge.next_up(), scale) > f64::from(count));
    assert!(named_count(edge.next_down(), scale) < f64::from(count));
  }
}

#[test]
fn a_whole_number_can_have_a_point_but_no_fraction() {
  let read = |text: &str| {
    let text = format!("a = {text}");
    let table = DeTable::parse(&text).unwrap();
    whole(table.get_ref()["a"].get_ref())
  };
  for (text, count) in [
    ("3", 3),
    ("-3", -3),
    ("2.0", 2),
    ("1.50e1", 15),
    ("1_000", 1000),
    ("0.0", 0),
    ("9007199254740991", 9_007_199_254_740_991),
  ] {
    assert_eq!(read(text), Some(count), "{text}");
  }
  for text in [
    "2.5",
    "0x10",
    "9007199254740992",
    "1.00000000000000000001",
    "0.00000000001e1",
    "1e-400",
    "inf",
    "nan",
    "\"3\"",
    "true",
  ] {
    assert_eq!(read(text), None, "{text}");
  }
}

#[test]
fn a_profile_changes_how_bad_a_mistake_in_the_data_is() {
  let findings = || {
    let one = |id: &str, kind: &str| json!({"rule": "schema.invalid_number", "subjects": [id], "kind": kind, "property": "width", "severity": "error"});
    vec![
      one("a", "thing"),
      one("b", "ring"),
      json!({"rule": "schema.height", "subjects": ["a"], "severity": "error"}),
    ]
  };
  let run = |profile: &str| validation(profile, findings());
  let done = run("[\"schema.invalid_number\"]\nwhy = \"old\"\nseverity = \"info\"\nexcept = [{ where = { id = \"b\" }, severity = \"warning\", why = \"new\" }]").unwrap();
  let levels: Vec<_> = done
    .findings
    .iter()
    .map(|one| (one["severity"].clone(), one["original_severity"].clone()))
    .collect();
  assert_eq!(
    levels,
    [
      (json!("info"), json!("error")),
      (json!("warning"), json!("error")),
      (json!("error"), Value::Null)
    ]
  );
  assert_eq!(
    (&done.findings[0]["why"], &done.findings[1]["why"]),
    (&json!("old"), &json!("new"))
  );
  assert!(done.notes.is_empty() && done.ids == ["schema.invalid_number"]);
  // One that meets nothing is told.
  let nowhere = "[\"schema.invalid_number\"]\nwhy = \"old\"\nexcept = [{ where = { kind = \"left\" }, severity = \"info\", why = \"x\" }]";
  let notes = run(nowhere).unwrap().notes;
  assert_eq!(
    notes,
    [(
      "schema.invalid_number".to_owned(),
      "no finding matches kind = \"left\"".to_owned()
    )]
  );
  for (lines, words) in [
    ("severity = \"info\"", "it needs `why`"),
    (
      "why = \"x\"\ntrial = true",
      "schema.invalid_number: only severity can change",
    ),
    (
      "why = \"x\"\nversion = 2\nseverity = \"info\"",
      "schema.invalid_number: only severity can change",
    ),
    (
      "why = \"x\"\nexcept = [{ where = { id = \"b\" }, severity = \"info\" }]",
      "schema.invalid_number needs why",
    ),
    (
      "why = \"x\"\nexcept = [{ where = { id = \"b\" }, off = true, why = \"y\" }]",
      "select by kind, property or id and change only severity",
    ),
    (
      "why = \"x\"\nexcept = [{ where = { sort = \"b\" }, severity = \"info\", why = \"y\" }]",
      "select by kind, property or id and change only severity",
    ),
  ] {
    let text = run(&format!("[\"schema.invalid_number\"]\n{lines}")).err().unwrap();
    assert!(text.contains(words), "`{lines}`: {text}");
  }
}
