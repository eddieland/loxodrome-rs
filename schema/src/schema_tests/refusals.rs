//! What a schema cannot say.

use super::YARD;
use crate::read;

/// Each of these changes to the yard is refused in the line that ends with
/// `# here`, in a text that names the things beside it. Between them stands `;
/// `. How it is worded beside them is no promise.
#[track_caller]
fn refused(cases: &[(&str, &str, &str)]) {
  let mut wrong = String::new();
  for (was, now, words) in cases {
    assert_eq!(YARD.matches(was).count(), 1, "`{was}`");
    let text = YARD.replace(was, now);
    let line = 1
      + text
        .lines()
        .position(|line| line.ends_with("# here"))
        .expect("a line that is wrong");
    match read("yard.toml", &text) {
      Ok(_) => wrong += &format!("\n`{now}` is read"),
      Err(said) if !words.split("; ").all(|one| said.contains(one)) => {
        wrong += &format!("\n`{now}` is refused with: {said}")
      }
      Err(said) if !said.starts_with(&format!("yard.toml:{line}: ")) => {
        wrong += &format!("\n`{now}` is refused in another line than {line}: {said}");
      }
      Err(_) => {}
    }
  }
  assert!(wrong.is_empty(), "{wrong}");
}

/// The same for some lines at the end.
#[track_caller]
fn refused_below(cases: &[(&str, &str)]) {
  let end = "gives = \"Length\"\nmay_be_none = true\n";
  let cases: Vec<_> = cases
    .iter()
    .map(|(now, words)| (format!("{end}\n{now}\n"), *words))
    .collect();
  refused(
    &cases
      .iter()
      .map(|(now, words)| (end, now.as_str(), *words))
      .collect::<Vec<_>>(),
  );
}

#[test]
fn a_schema_has_a_name_a_version_and_its_order_of_coordinates() {
  for (line, words) in [
    ("name = \"yard\"\n", "yard.toml: `name = \"…\"` is missing"),
    ("version = 3\n", "yard.toml: `version = 1` is missing"),
    ("crs = \"OGC:CRS84\"\n", "The schema requires crs = \"OGC:CRS84\""),
  ] {
    assert!(
      read("yard.toml", &YARD.replace(line, ""))
        .unwrap_err()
        .starts_with(words),
      "{line}"
    );
  }
  refused(&[
    ("version = 3", "version = \"3\" # here", "version"),
    ("version = 3", "version = 4294967296 # here", "version"),
    ("version = 3", "version = -1 # here", "version"),
    ("name = \"yard\"", "name = 3 # here", "name"),
    ("version = 3", "version = 3\nauthor = \"me\" # here", "\"author\""),
    ("version = 3", "version = # here", "this is no TOML: "),
  ]);
}

#[test]
fn a_whole_number_can_be_written_in_each_way_of_toml() {
  for (written, version) in [
    ("0x10", 16),
    ("1_000", 1000),
    ("0b11", 3),
    ("4294967295", u32::MAX),
    ("2.0", 2),
  ] {
    let layout = read(
      "yard.toml",
      &YARD.replace("version = 3", &format!("version = {written}")),
    );
    assert_eq!(layout.unwrap().version, version, "{written}");
  }
}

#[test]
fn units_count_the_smallest_one() {
  let units = "units = { kg = 1000, g = 1 }";
  let head = "[quantity.Weight]\nunits = { kg = 1000, g = 1 }";
  let with = |units: &str| format!("[quantity.Weight] # here\nunits = {units}");
  let smallest = "Weight: the smallest unit counts 1, and each other one how many of it";
  for (said, words) in [
    ("{ kg = 1000, g = 2 }", smallest),
    ("{ g = 1, mg = 0.001 }", smallest),
    ("{ g = 1, kg = inf }", smallest),
    ("{ g = 1, t = 9007199254740992 }", "Weight; 2^53"),
    ("{ g = 1, \"k g\" = 1000 }", "\"k g\""),
    ("{ g = 1, 2g = 2 }", "\"2g\""),
    ("{ g = 1, kg = \"1000\" }", "Weight"),
    ("3", "Weight; `units = { … }`"),
  ] {
    refused(&[(head, &with(said), words)]);
  }
  refused(&[(units, "units = { g = 1 }\nof = \"g\" # here", "\"of\"")]);
  refused_below(&[
    ("[quantity.Length] # here\nunits = { m = 1 }", "Length"),
    ("[quantity.weight] # here\nunits = { g = 1 }", "weight"),
  ]);
  for sound in [
    "{ g = 1 }",
    "{ kg = 1_000, g = 1 }",
    "{ g = 1, t = 9007199254740991 }",
    "{ g = 1.0, \"g/m_2\" = 2.5 }",
  ] {
    let weight = YARD
      .replace(units, &format!("units = {sound}"))
      .replace("unit = \"kg\"", "unit = \"g\"");
    assert!(read("yard.toml", &weight).is_ok(), "{sound}");
  }
}

#[test]
fn a_kind_says_what_it_is_once() {
  refused_below(&[
    ("[kind.Bin] # here", "Bin"),
    ("[kind.Bin] # here\nabout = \" \"", "Bin"),
    ("[kind.POst] # here\nabout = \"b\"", "POst; Post"),
    ("[kind.Bin] # here\nabout = \"b\"\nis = \"Rope\"", "Bin"),
    (
      "[kind.Bin]\nabout = \"b\"\nshape = \"point\" # here",
      "[kind.Bin.shape]",
    ),
    ("[kind.bin] # here\nabout = \"b\"", "bin"),
    ("[kind.Rope_net] # here\nabout = \"b\"", "Rope_net"),
    ("[kind.Place] # here\nabout = \"b\"", "Place"),
    ("[kind.GeoLine] # here\nabout = \"b\"", "GeoLine"),
    ("[kind.While] # here\nabout = \"b\"", "While"),
    ("[kind.Removed] # here\nabout = \"b\"", "Removed"),
    ("[kind.Weight] # here\nabout = \"b\"", "Weight"),
    // The choices of `Post.made_of` have this type.
    ("[kind.PostMadeOf] # here\nabout = \"b\"", "PostMadeOf"),
    (
      "[kind.Chute]\nabout = \"b\"\nis = \"Slide\"\n[kind.Chute.height] # here\nabout = \"b\"\nholds = \"text\"",
      "Chute",
    ),
  ]);
}

#[test]
fn a_property_has_a_name_that_each_language_can_write() {
  let name = |name: &str, words: &str| {
    let now = format!("[kind.Post.{name}] # here\nabout = \"Steps on it.\"");
    refused(&[("[kind.Post.steps]\nabout = \"Steps on it.\"", &now, words)]);
  };
  for one in ["Steps", "\"a-b\"", "_steps", "\"stufen\u{e4}\""] {
    name(one, "has a name that is no name: write small letters, digits and _");
  }
  for one in [
    "class",
    "fn",
    "typeof",
    "id",
    "to_string",
    "links_to",
    "value",
    "value_",
  ] {
    name(
      one,
      "has a name that is taken, here or in one of the languages. Choose another",
    );
  }
  // Both are `madeOf` in TypeScript. The later one is told.
  let twice = "[kind.Post.made__of]\nabout = \"b\"\nholds = \"text\"\n\n[kind.Post.made_of] # here";
  refused(&[("[kind.Post.made_of]", twice, "Post.made_of")]);
}

#[test]
fn a_property_holds_one_kind_of_thing() {
  let steps = "[kind.Post.steps]\nabout = \"Steps on it.\"\nholds = \"whole number\"";
  let one = "needs one of these: `holds`, `choice`, `link` or `links`";
  for (said, words) in [
    ("", one),
    ("holds = \"text\"\nchoice = [\"a\"]", one),
    ("holds = \"text\"\nlink = \"Post\"", one),
    ("link = \"Post\"\nlinks = \"Post\"", one),
    ("choice = []", one),
    ("holds = \"text\"\nreverse = \"posts\"", "`reverse`"),
    ("holds = \"txet\"", "\"txet\""),
    ("holds = \"Length\"", "unit; mm"),
    ("holds = \"Length\"\nunit = \"kg\"", "Length; \"kg\""),
    ("holds = \"text\"\nunit = \"mm\"", "\"mm\""),
    ("choice = [\"a b\", \"a-b\"]", "\"a-b\""),
    ("choice = [\"a\", \"--\"]", "\"--\""),
    ("holds = \"text\"\nat_least = 1", "`at_least`"),
    ("link = \"Post\"\nat_least = 1", "`at_least`"),
    ("links = \"Post\"\nmay_be_none = true", "`links`"),
    ("links = \"Post\"\nat_least = 2147483648", "2147483648"),
    ("link = \"Post\"\nunit = \"mm\"", "is a link, so it has no unit"),
    ("link = \"Rope\"", "\"rope\""),
    ("links = \"Frame\"\nreverse = \"height\"", "Frame.height"),
    ("links = \"Post\"\nreverse = \"carries\"", "Post.carries"),
    // The posts of a frame lead to no slide.
    ("links = \"Slide\"\nreverse = \"drawing\"", "Slide.drawing"),
    (
      "links = \"Frame\"\nreverse = \"posts\"\nat_least = 1",
      "follows from what links here",
    ),
    (
      "links = \"Frame\"\nreverse = \"posts\"\nrequired = true",
      "require the forward link instead",
    ),
    ("holds = \"text\"\nrequired = true", "required; severity"),
    ("holds = \"whole number\"\nseverity = \"error\"", "required; severity"),
    (
      "holds = \"whole number\"\nrequired = true\nseverity = \"bad\"",
      "severity",
    ),
    (
      "holds = \"whole number\"\nrequired = true\nmay_be_none = true",
      "required; may_be_none",
    ),
  ] {
    let now = format!("[kind.Post.steps] # here\nabout = \"Steps on it.\"\n{said}");
    refused(&[(steps, &now, words)]);
  }
  let two = "[kind.Post] # here\nabout = \"It holds a frame.\"\n\n[kind.Post.top]\nabout = \"b\"\nholds = \"point\"";
  let one = "[kind.Post]\nabout = \"It holds a frame.\"";
  refused(&[(one, two, "geometry")]);
  refused(&[
    (
      "holds = \"whole number\"",
      "holds = \"whole number\"\nstep = 1 # here",
      "\"step\"",
    ),
    ("required = true", "required = \"yes\" # here", "required"),
    (
      "choice = [\"wood\", \"hard steel\", \"2x4\"]",
      "choice = \"wood\" # here",
      "choice",
    ),
    (
      "choice = [\"wood\", \"hard steel\", \"2x4\"]",
      "choice = [\"wood\", 3] # here",
      "choice",
    ),
  ]);
}

#[test]
fn a_list_turns_a_written_link_around_and_no_turned_one() {
  let own = "\n[kind.Frame.own]\nabout = \"Its posts again.\"\nlinks = \"Post\"\nreverse = \"carries\"\n";
  let text = read("yard.toml", &(YARD.to_owned() + own)).unwrap_err();
  assert!(
    text.contains("turns Post.carries around, which does not lead here"),
    "{text}"
  );
}

#[test]
fn heights_need_a_unit_and_say_from_where_they_count() {
  let drawing = "holds = \"line\"\nrequired = true";
  let wanted = "datum; height_severity";
  for (said, words) in [
    ("holds = \"line_z\"\nunit = \"mm\"", wanted),
    ("holds = \"line_z\"\nunit = \"mm\"\ndatum = \" \"", wanted),
    ("holds = \"line\"\ndatum = \"yard\"", wanted),
    ("holds = \"line\"\nheight_severity = \"info\"", wanted),
    ("holds = \"line_z\"\ndatum = \"yard\"", "unit; mm"),
    ("holds = \"line_maybe_z\"\ndatum = \"yard\"\nunit = \"cm\"", "unit; mm"),
    ("holds = \"line\"\nunit = \"mm\"", "unit"),
    ("holds = \"line\"\nmay_be_none = true", "required; may_be_none"),
  ] {
    let text = read("yard.toml", &YARD.replace(drawing, said)).expect_err(said);
    let mut all = words.split("; ").chain(["Frame.drawing"]);
    assert!(all.all(|one| text.contains(one)), "`{said}`: {text}");
  }
  let two = YARD.replace(drawing, "holds = \"line_z\"\nunit = \"m\"\ndatum = \"yard\"");
  assert!(read("yard.toml", &two).is_ok());
  let other = "\n[kind.Rope]\nabout = \"A rope.\"\n[kind.Rope.run]\nabout = \"Its run.\"\nholds = \"line_z\"\nunit = \"m\"\ndatum = ";
  assert!(read("yard.toml", &format!("{two}{other}\"yard\"")).is_ok());
  let text = read("yard.toml", &format!("{two}{other}\"street\"")).unwrap_err();
  assert!(text.contains("datum"), "{text}");
}

#[test]
fn a_measurement_takes_and_gives_what_the_schema_knows() {
  let with = |name: &str, takes: &str, gives: &str| {
    format!("[measure.{name}] # here\nabout = \"b\"\ntakes = {takes}\ngives = {gives}")
  };
  let cases = [
    (
      with("dip", "{ frame = \"Rope\" }", "\"Length\""),
      "dip takes frame, \"Rope\", and that can be: a kind, a quantity, Place",
    ),
    (
      with("dip", "{ frame = \"Frame\" }", "\"text\""),
      "dip gives \"text\", and that can be: a kind",
    ),
    (with("dip", "{}", "\"Length\""), "dip takes 0: it can take 1 to 8"),
    (
      with("dip", "\"Frame\"", "\"Length\""),
      "dip needs `takes = { rope = \"Rope\" }`",
    ),
    (
      with("dip", "{ a_b = \"Frame\", a__b = \"Frame\" }", "\"Length\""),
      "dip takes two things that are one name in code: a__b",
    ),
    (
      with("dip", "{ this = \"Frame\" }", "\"Length\""),
      "dip takes this, which has a name that is taken in one of the languages",
    ),
    (
      with("throw", "{ frame = \"Frame\" }", "\"Length\""),
      "throw has a name that is taken in one of the languages",
    ),
    (
      with("list", "{ frame = \"Frame\" }", "\"Length\""),
      "list has a name that something else has in code",
    ),
    (
      with(
        "dip",
        "{ frame = \"Frame\" }",
        "{ list = \"Place\" }\nmay_be_none = true",
      ),
      "dip gives a list, which can be empty, so leave out `may_be_none`",
    ),
    (
      "[measure.dip] # here\nabout = \"b\"\ntakes = { frame = \"Frame\" }".into(),
      "dip needs `gives = \"Length\"`",
    ),
    (
      "[measure.dip] # here\ntakes = { frame = \"Frame\" }\ngives = \"Length\"".into(),
      "dip needs `about = \"…\"`: what it measures",
    ),
    (
      "[measure.dip]\nabout = \"b\"\ngives = \"Length\"\ntakes = { frame = { lists = \"Frame\" } } # here".into(),
      "what a measurement takes or gives has no \"lists\" among list",
    ),
  ];
  refused_below(&cases.each_ref().map(|(now, words)| (now.as_str(), *words)));
  let twice = with("sag_", "{ frame = \"Frame\" }", "\"Length\"");
  let text = read("yard.toml", &format!("{YARD}\n{twice}")).unwrap_err();
  assert!(
    text.ends_with("sag has a name that something else has in code. Choose another"),
    "{text}"
  );
  let eight = |last: &str| {
    let takes: Vec<_> = ('a'..='h').map(|one| format!("n{one} = \"Place\"")).collect();
    let dip = with("dip", &format!("{{ {}{last} }}", takes.join(", ")), "\"Length\"");
    read("yard.toml", &format!("{YARD}\n{dip}")).map(drop)
  };
  assert_eq!(eight(""), Ok(()));
  assert!(
    eight(", ni = \"Place\"")
      .unwrap_err()
      .ends_with("dip takes 9: it can take 1 to 8")
  );
}

#[test]
fn an_exception_names_a_property_that_tells_places_apart() {
  let limits = "limits_by = [\"made_of\"]";
  let no_text = "is no text, flag or single link of consistent type";
  for (name, words) in [
    ("material", "limits_by: no kind has a property material"),
    ("steps", &format!("limits_by: steps {no_text}")),
    ("load", &format!("limits_by: load {no_text}")),
    ("posts", &format!("limits_by: posts {no_text}")),
  ] {
    refused(&[(limits, &format!("limits_by = [\"{name}\"] # here"), words)]);
  }
  assert!(read("yard.toml", &YARD.replace(limits, "limits_by = [\"next_post\"]")).is_ok());
}

#[test]
fn what_is_a_table_is_written_as_one() {
  refused_below(&[("[shared]\nmost = 3 # here", "shared.most")]);
  let text = read(
    "yard.toml",
    "name = \"a\"\nversion = 1\ncrs = \"OGC:CRS84\"\nkind = 3\n",
  )
  .unwrap_err();
  assert_eq!(text, "yard.toml:4: write [kind.Name]");
}
