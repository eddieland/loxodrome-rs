//! The last step of a module that has the numbers of a schema in its code: what
//! the rule says about itself goes into its section `rule`. The form of both is
//! in `contract.md`.

use serde_json::{Value, json};

use crate::layout::Layout;

/// Name of the section, with its length in front.
const NAME: &[u8] = b"\x04rule";
const MEASURES: &[u8] = b"\x08measures";
/// Before the first section: the magic word and the version.
const HEAD: &[u8] = b"\0asm\x01\0\0\0";
/// The number of the section with what a module exports.
const EXPORTS: u8 = 7;
/// Of a section that no machine reads.
const CUSTOM: u8 = 0;

/// Names of functions, with the length in front. And how the names of the
/// sections begin that say which line the code is from.
const NAMES: &[u8] = b"\x04name";
const DEBUG: &[u8] = b".debug_";

/// What a module and what is said about it were built from, if both have it.
/// The section of a rule also has the name of its file, after a dot.
const STAMP: &str = "stamp";

/// Combine a rule declaration in JSON with its settings in TOML.
/// A missing settings file counts as empty. Required limits still
/// need values.
///
/// # Errors
/// An unreadable file, invalid JSON or settings rejected by the engine.
/// The message includes the file name.
pub fn fill(layout: &Layout, said: &str, file: &str) -> Result<String, String> {
  let text = match std::fs::read_to_string(file) {
    Err(error) if error.kind() != std::io::ErrorKind::NotFound => return Err(format!("{file}: {error}")),
    text => text.unwrap_or_default(),
  };
  loxodrome_engine::settings::from_source(&layout.json(), said, &text).map_err(|error| format!("{file}: {error}"))
}

/// Apply [`fill`] and check the layout, helper files and measurement
/// signatures. Add the editions of all built measurements. The
/// compiler selects the ones this rule actually imports.
///
/// # Errors
/// As for [`fill`], or a stale declaration.
pub fn fill_for_compiler(layout: &Layout, said: &str, file: &str) -> Result<String, String> {
  let mut said: Value = serde_json::from_str(&fill(layout, said, file)?).map_err(|error| no_json(&error))?;
  same_schema(layout, &said)?;
  mark_drawings(layout, &mut said);
  let declared = said.as_object_mut().and_then(|said| said.remove("declared"));
  if declared != Some(layout.declared().into()) {
    return Err(OTHER_MEASURES.to_owned());
  }
  let built = layout.measures.iter();
  let built = built.filter_map(|(name, one)| Some((name.clone(), one.edition.clone()?.into())));
  said["measures"] = Value::Object(built.collect());
  Ok(said.to_string())
}

// Older hosts reject unknown fields in these sections. Mark only new builds,
// never a module being loaded, replayed or given different settings.
fn mark_drawings(layout: &Layout, said: &mut Value) {
  if layout
    .all_properties()
    .any(|(_, _, p)| !p.required && p.geometry().is_some())
  {
    said["requires_optional_drawings"] = true.into();
  }
}

fn no_json(error: &serde_json::Error) -> String {
  format!("what the rule says is no JSON: {error}")
}

const OTHER_MEASURES: &str = "what the measurements of the schema take or give has changed since this rule was built";

/// Attach the `rule` section to a copy of a Rust module. Supply the
/// matching JSON declaration. A `stamp` in the declaration requires
/// the same eight little-endian bytes in the module. An export such as
/// `judge.swing_room` becomes `judge`, and its stamp lies in the section
/// `stamp.swing_room`. Record actual
/// core imports and the editions of imported measurements. Discard
/// old custom sections. Use [`finish_with_lines`] for profiling.
///
/// # Errors
/// Unreadable metadata, several rules, bad header, truncated sections,
/// stale layout or helpers, mismatched stamp, or a missing or incompatible
/// measurement. The host must still validate the code.
pub fn finish(layout: &Layout, said: &str, module: &[u8]) -> Result<Vec<u8>, String> {
  finished(layout, said, module, false)
}

/// As [`finish`], retaining function names and DWARF sections for
/// profiling. The original paths may include the build directory.
///
/// # Errors
/// As for [`finish`].
pub fn finish_with_lines(layout: &Layout, said: &str, module: &[u8]) -> Result<Vec<u8>, String> {
  finished(layout, said, module, true)
}

/// Whether the kinds and the words that the rule was read with are those of
/// now.
fn same_schema(layout: &Layout, said: &Value) -> Result<(), String> {
  if said["schema"] != layout.digest() {
    return Err(format!(
      "this rule was built for another schema than {} as it is now: print its kinds and build it again",
      layout.name
    ));
  }
  let words = said["words"]
    .as_object()
    .ok_or("the rule does not say which words are in it")?;
  if let Some((file, _)) = words
    .iter()
    .find(|(file, digest)| layout.words.get(*file).is_none_or(|now| **digest != **now))
  {
    return Err(format!(
      "{file} is another one since this rule was built. Build it again"
    ));
  }
  Ok(())
}

fn finished(layout: &Layout, said: &str, module: &[u8], lines: bool) -> Result<Vec<u8>, String> {
  let own = loxodrome_digest::module::exports(module).ok_or(CUT)?;
  let own: Vec<_> = own.iter().filter_map(|name| name.strip_prefix(JUDGE)).collect();
  let stamped = match *own {
    [] => STAMP.to_owned(),
    [name] => format!("{STAMP}.{name}"),
    _ => {
      return Err(format!(
        "this module has several rules: {}. Link one of them",
        own.join(", ")
      ));
    }
  };
  let module = &renamed(module)?;
  let mut said: Value = loxodrome_digest::json::read(said).map_err(|error| no_json(&error))?;
  same_schema(layout, &said)?;
  mark_drawings(layout, &mut said);
  let stamp = said.as_object_mut().and_then(|said| said.remove("stamp"));
  let wanted = stamp.map(|stamp| stamp.as_u64().unwrap_or(0).to_le_bytes());
  said["properties"] = layout
    .all_properties()
    .map(|(kind, name, _)| json!([kind, name]))
    .collect();
  let reads = loxodrome_digest::module::imports(module, "core").ok_or(CUT)?;
  loxodrome_digest::module::finish_rule(&mut said, reads, false);
  said["kinds"] = json!([]);
  said["texts"] = json!(layout.texts());
  loxodrome_digest::module::mark_map_literals(&mut said);
  let mut measures = serde_json::Map::new();
  for name in loxodrome_digest::module::imports(module, "measure").ok_or(CUT)? {
    let one = layout
      .measures
      .get(&name)
      .ok_or_else(|| format!("this rule asks for {name}, which the schema does not declare"))?;
    let edition = one.edition.as_deref().ok_or_else(|| not_built(&name))?;
    measures.insert(name, edition.into());
  }
  let declared = said.as_object_mut().and_then(|said| said.remove("declared"));
  if !measures.is_empty() && declared != Some(layout.declared().into()) {
    return Err(OTHER_MEASURES.to_owned());
  }
  said["measures"] = measures.into();
  write(module, wanted.map(|stamp| (stamped, stamp)), NAME, &said, lines)
}

/// What to say about a measurement that nobody can call yet.
fn not_built(name: &str) -> String {
  format!("no module in `measures` beside the schema fits what it declares as {name}: build it")
}

/// Remove the `measure.` prefix on exports and attach a `measures`
/// section. Use `source` as the file name for diagnostics. A schema
/// without kinds yields a module independent of the map layout.
/// The host checks the actual function types when loading it.
///
/// # Errors
/// A malformed header or section, no exported functions, a missing
/// or stale build stamp or an undeclared function export.
pub fn finish_measures(layout: &Layout, source: &str, module: &[u8]) -> Result<Vec<u8>, String> {
  let module = &renamed(module)?;
  let names = loxodrome_digest::module::exports(module).ok_or(CUT)?;
  if names.is_empty() {
    return Err("this module measures nothing: it exports no function".to_owned());
  }
  let whole = layout.whole();
  let mut measures = serde_json::Map::new();
  let mut quantities = serde_json::Map::new();
  for name in names {
    let one = layout
      .measures
      .get(&name)
      .ok_or_else(|| format!("the module exports {name}, and the schema declares no such measurement"))?;
    for held in one.takes.values().chain([&one.gives]) {
      if let Some(units) = whole["quantities"].get(&held.what) {
        quantities.insert(held.what.clone(), units.clone());
      }
    }
    measures.insert(name, one.said());
  }
  // Whoever has no kinds cannot depend on those of a schema.
  let any = layout.kinds.is_empty();
  let mut said = json!({
    "format": loxodrome_engine::FORMAT,
    "words_of_core": loxodrome_engine::rule::WORDS,
    "schema": if any { Value::Null } else { layout.digest().into() },
    "properties": layout.all_properties().map(|(kind, name, _)| json!([kind, name])).collect::<Vec<_>>(),
    "kinds": [],
    "texts": layout.texts(),
    "files": [source],
    "quantities": quantities,
    "measures": measures,
  });
  mark_drawings(layout, &mut said);
  let stamp = loxodrome_digest::digest(layout.digest() + &layout.declared());
  let stamp = u64::from_str_radix(&stamp, 16).map_err(|error| error.to_string())?;
  write(
    module,
    Some((STAMP.to_owned(), stamp.to_le_bytes())),
    MEASURES,
    &said,
    false,
  )
}

/// What a compiler may put before the name of a measurement. Without it, one
/// that is called `pow` would take the place of the function in the library.
const BEFORE: &[u8] = b"measure.";

/// What `rules!` puts before the name of a rule, whose build has all rules of
/// a folder. A host calls `judge`.
const JUDGE: &str = "judge.";

/// The module with the names of what it exports as the contract has them.
fn renamed(module: &[u8]) -> Result<Vec<u8>, String> {
  let mut out = HEAD.to_vec();
  let mut rest = module.strip_prefix(HEAD).ok_or("this is no module of WebAssembly")?;
  while let Some((&kind, after)) = rest.split_first() {
    let (length, after) = number(after)?;
    let (body, next) = after.split_at_checked(length).ok_or(CUT)?;
    if kind == EXPORTS {
      let (count, mut all) = number(body)?;
      let mut names = Vec::new();
      counted(&mut names, count);
      for _ in 0..count {
        let (length, after) = number(all)?;
        let (name, after) = after.split_at_checked(length).ok_or(CUT)?;
        let name = name.strip_prefix(BEFORE).unwrap_or(name);
        let name = if name.starts_with(JUDGE.as_bytes()) {
          b"judge"
        } else {
          name
        };
        // What it is, in one byte, and its number.
        let (_, end) = number(after.get(1..).ok_or(CUT)?)?;
        counted(&mut names, name.len());
        names.extend_from_slice(name);
        names.extend_from_slice(&after[..after.len() - end.len()]);
        all = end;
      }
      section(&mut out, kind, &[&names]);
    } else {
      section(&mut out, kind, &[body]);
    }
    rest = next;
  }
  Ok(out)
}

/// The module with a section of that name, and without what nobody reads.
/// `wanted`: it needs a section of this name with this stamp. `lines`: names
/// and lines stay.
fn write(
  module: &[u8],
  mut wanted: Option<(String, [u8; 8])>,
  name: &[u8],
  said: &Value,
  lines: bool,
) -> Result<Vec<u8>, String> {
  let mut out = HEAD.to_vec();
  let mut rest = module.strip_prefix(HEAD).ok_or("this is no module of WebAssembly")?;
  while let Some((&kind, after)) = rest.split_first() {
    let (length, after) = number(after)?;
    let (body, next) = after.split_at_checked(length).ok_or(CUT)?;
    // Not the names of functions and who built it: only the section `rule` is
    // read.
    let is_line = || body.starts_with(NAMES) || body.get(1..).is_some_and(|name| name.starts_with(DEBUG));
    if kind != CUSTOM || lines && is_line() {
      section(&mut out, kind, &[body]);
    } else if let Some((name, stamp)) = &wanted
      && number(body)?.1.strip_prefix(name.as_bytes()) == Some(stamp)
    {
      wanted = None;
    }
    rest = next;
  }
  if wanted.is_some() {
    return Err("this module was built from something else than what it says about itself. Build both again".into());
  }
  section(&mut out, CUSTOM, &[name, said.to_string().as_bytes()]);
  Ok(out)
}

const CUT: &str = "this module is cut off";

/// A number in groups of 7 bits, and what follows it.
fn number(bytes: &[u8]) -> Result<(usize, &[u8]), String> {
  let mut value = 0;
  for (at, &byte) in bytes.iter().enumerate().take(5) {
    value |= usize::from(byte & 0x7f) << (7 * at);
    if byte < 0x80 {
      return Ok((value, &bytes[at + 1..]));
    }
  }
  Err(CUT.to_owned())
}

/// A count, in groups of 7 bits.
fn counted(out: &mut Vec<u8>, mut count: usize) {
  while count >= 0x80 {
    out.push(count as u8 | 0x80);
    count >>= 7;
  }
  out.push(count as u8);
}

fn section(out: &mut Vec<u8>, kind: u8, parts: &[&[u8]]) {
  out.push(kind);
  counted(out, parts.iter().map(|part| part.len()).sum());
  parts.iter().for_each(|part| out.extend_from_slice(part));
}

#[cfg(test)]
mod tests {
  use super::*;

  const SCHEMA: &str = r#"
    name = "park"
    crs = "OGC:CRS84"
    version = 1
    [kind.Post]
    about = "It stands."
    [kind.Post.wood]
    choice = ["oak", "pine"]
    about = "What it is made of."
  "#;

  fn layout() -> Layout {
    let mut layout = crate::read("park.toml", SCHEMA).unwrap();
    layout.words.insert("words.rs".into(), "7".into());
    layout
  }

  const STAMPED: &[u8] = b"\x05stamp";

  /// A module with one section of code, whose length takes two bytes, between
  /// two that nobody needs.
  fn module() -> Vec<u8> {
    let mut module = HEAD.to_vec();
    section(&mut module, CUSTOM, &[b"\x04name"]);
    section(&mut module, 10, &[&[7; 300]]);
    section(&mut module, CUSTOM, &[b"\x04rule", b"{}"]);
    module
  }

  #[test]
  fn a_module_says_what_its_numbers_are() {
    let said = json!({"schema": layout().digest(), "words": {"words.rs": "7"}, "stamp": 9});
    let mut stamped = module();
    section(&mut stamped, CUSTOM, &[STAMPED, &9_u64.to_le_bytes()]);
    let done = finish(&layout(), &said.to_string(), &stamped).unwrap();
    let mut code = HEAD.to_vec();
    section(&mut code, 10, &[&[7; 300]]);
    let rest = done.strip_prefix(&*code).unwrap();
    let (length, rest) = number(&rest[1..]).unwrap();
    assert_eq!(length, rest.len());
    let said: Value = serde_json::from_slice(rest.strip_prefix(NAME).unwrap()).unwrap();
    assert_eq!(said["words"], json!({"words.rs": "7"}));
    assert_eq!(said.get("stamp"), None);
    assert_eq!(said["properties"], json!([["post", "wood"]]));
    assert_eq!(said["texts"], json!(["oak", "pine"]));
  }

  #[test]
  fn a_rule_is_taken_from_the_build_of_its_folder() {
    let said = json!({"schema": layout().digest(), "words": {}, "stamp": 9}).to_string();
    // The linker leaves the stamps of all rules in each module.
    let of = |exports: &[u8], near: u64| {
      let mut module = HEAD.to_vec();
      section(&mut module, EXPORTS, &[exports]);
      section(&mut module, CUSTOM, &[b"\x0astamp.pits", &9_u64.to_le_bytes()]);
      section(&mut module, CUSTOM, &[b"\x0astamp.post", &near.to_le_bytes()]);
      finish(&layout(), &said, &module)
    };
    let done = of(b"\x01\x0ajudge.post\x00\x00", 9).unwrap();
    assert_eq!(loxodrome_digest::module::exports(&done).unwrap(), ["judge"]);
    assert!(!String::from_utf8_lossy(&done).contains("stamp"));
    // What is said is about another rule than the one in the module, or about
    // an earlier text of it.
    assert!(
      of(b"\x01\x0ajudge.post\x00\x00", 8)
        .unwrap_err()
        .contains("something else")
    );
    let two = b"\x02\x0ajudge.pits\x00\x00\x0ajudge.post\x00\x01";
    assert!(of(two, 9).unwrap_err().contains("several rules: pits, post"));
  }

  #[test]
  fn names_and_lines_stay_only_for_who_asks() {
    let said = json!({"schema": layout().digest(), "words": {}}).to_string();
    let mut built = module();
    section(&mut built, CUSTOM, &[b"\x0b.debug_line", b"some"]);
    section(&mut built, CUSTOM, &[b"\x09producers", b"some"]);
    let has = |module: &[u8], name: &str| loxodrome_digest::module::section(module, name).is_some();
    let without = finish(&layout(), &said, &built).unwrap();
    let with = finish_with_lines(&layout(), &said, &built).unwrap();
    for (name, stays) in [("name", true), (".debug_line", true), ("producers", false)] {
      assert_eq!((has(&without, name), has(&with, name)), (false, stays), "{name}");
    }
  }

  const SAG: &str = r#"
    [measure.sag]
    about = "How far it hangs."
    takes = { post = "Post" }
    gives = "Length"
  "#;

  /// A schema with this measurement, and the stamp of what is built from it.
  fn declared(sag: &str) -> (Layout, [u8; 8]) {
    let layout = crate::read("park.toml", &(SCHEMA.to_owned() + sag)).unwrap();
    let stamp = loxodrome_digest::digest(layout.digest() + &layout.declared());
    (layout, u64::from_str_radix(&stamp, 16).unwrap().to_le_bytes())
  }

  #[test]
  fn only_a_declared_kind_is_itself() {
    let park = layout();
    assert!(park.is("post", "post"));
    assert!(!park.is("other", "other"));
  }

  #[test]
  fn a_refused_module_leaves_every_edition_alone() {
    use loxodrome_engine::FORMAT;
    use loxodrome_engine::rule::WORDS;

    let (mut park, _) = declared(&(SAG.to_owned() + &SAG.replace("sag", "drop")));
    let build = |names: &[&str], format: u32, words: u32| {
      let mut measures = serde_json::Map::new();
      for &name in names {
        measures.insert(name.to_owned(), park.measures[name].said());
      }
      let said = json!({"format":format, "words_of_core":words, "schema":park.digest(),
        "measures":measures,"quantities":park.quantities});
      let mut module = HEAD.to_vec();
      section(&mut module, CUSTOM, &[MEASURES, said.to_string().as_bytes()]);
      module
    };
    let first = build(&["sag"], FORMAT, WORDS);
    let both = build(&["drop", "sag"], FORMAT, WORDS);
    let other = build(&["drop"], FORMAT, WORDS);
    park.take(&first).unwrap();
    let before = park.clone();
    let error = park.take(&both).unwrap_err();
    assert!(error.contains("sag"));
    assert_eq!(park, before);
    park.take(&other).unwrap();
    assert_eq!(park.measures["sag"].edition, before.measures["sag"].edition);
    assert!(park.measures["drop"].edition.is_some());
  }

  #[test]
  fn measurements_say_what_the_schema_declares() {
    let (layout, stamp) = declared(SAG);
    let with = |exports: &[u8], stamp: &[u8]| {
      let mut module = HEAD.to_vec();
      section(&mut module, EXPORTS, &[exports]);
      section(&mut module, CUSTOM, &[STAMPED, stamp]);
      module
    };
    // A memory, and a function whose number takes two bytes.
    let exports = b"\x02\x06memory\x02\x00\x0bmeasure.sag\x00\x81\x01";
    let done = finish_measures(&layout, "measures/posts.rs", &with(exports, &stamp)).unwrap();
    let mut code = HEAD.to_vec();
    section(&mut code, EXPORTS, &[b"\x02\x06memory\x02\x00\x03sag\x00\x81\x01"]);
    assert!(done.starts_with(&code));
    let said: Value = serde_json::from_slice(loxodrome_digest::module::section(&done, "measures").unwrap()).unwrap();
    assert_eq!(
      said["measures"]["sag"],
      json!({"takes": ["Post"], "gives": "Length", "may_be_none": false})
    );
    assert_eq!(
      (&said["schema"], &said["quantities"]["Length"]["mm"]),
      (&json!(layout.digest()), &json!(1000.0))
    );
    loxodrome_digest::module::fits(&layout.whole(), &said).unwrap();
    let wrong = |exports: &[u8], stamp: &[u8]| finish_measures(&layout, "x", &with(exports, stamp)).unwrap_err();
    assert!(wrong(b"\x01\x06memory\x02\x00", &stamp).contains("measures nothing"));
    assert!(wrong(b"\x01\x05slack\x00\x00", &stamp).contains("no such measurement"));
    assert!(wrong(b"\x02\x03sag\x00\x00", &stamp).contains("cut off"));
    // It was built when `sag` gave something else, whose numbers look the same.
    let (before, old) = declared(&SAG.replace("Length", "number"));
    assert_eq!(before.digest(), layout.digest());
    assert!(wrong(exports, &old).contains("something else"));
  }

  #[test]
  fn a_rule_is_built_again_if_what_it_calls_gives_something_else() {
    let (mut layout, _) = declared(SAG);
    let (before, _) = declared(&SAG.replace("Length", "number"));
    let mut module = HEAD.to_vec();
    section(&mut module, 2, &[b"\x01\x07measure\x03sag\x00\x00"]);
    let done = |layout: &Layout, declared: String| {
      let said = json!({"schema": layout.digest(), "words": {}, "declared": declared});
      finish(layout, &said.to_string(), &module)
    };
    assert!(done(&layout, layout.declared()).unwrap_err().contains("build it"));
    layout.measures["sag"].edition = Some("7".into());
    assert!(
      done(&layout, before.declared())
        .unwrap_err()
        .contains("has changed since")
    );
    let made = done(&layout, layout.declared()).unwrap();
    let said: Value = serde_json::from_slice(loxodrome_digest::module::section(&made, "rule").unwrap()).unwrap();
    assert_eq!((&said["measures"], said.get("declared")), (&json!({"sag": "7"}), None));
  }

  #[test]
  fn what_is_no_module_of_this_schema_is_refused() {
    let with =
      |words: Value, stamp: Value| json!({"schema": layout().digest(), "words": words, "stamp": stamp}).to_string();
    let fits = json!({"schema": layout().digest(), "words": {}}).to_string();
    let wrong = |said: &str, module: &[u8]| finish(&layout(), said, module).unwrap_err();
    assert!(wrong(r#"{"schema": "0"}"#, &module()).contains("another schema"));
    assert!(wrong(&with(json!({"words.rs": "6"}), json!(9)), &module()).contains("another one since"));
    assert!(wrong(&with(json!({"none.rs": "6"}), json!(9)), &module()).contains("another one since"));
    assert!(wrong(&with(json!({}), json!(9)), &module()).contains("something else"));
    let mut other = module();
    section(&mut other, CUSTOM, &[STAMPED, &8_u64.to_le_bytes()]);
    assert!(wrong(&with(json!({}), json!(9)), &other).contains("something else"));
    assert!(wrong("{", &module()).contains("no JSON"));
    assert!(wrong(&fits, b"MZ").contains("no module"));
    for length in HEAD.len() + 1..module().len() {
      let whole = [15, 318].contains(&length);
      assert_eq!(finish(&layout(), &fits, &module()[..length]).is_ok(), whole, "{length}");
    }
  }
}
