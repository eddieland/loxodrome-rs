//! What a module of WebAssembly says about itself, and whether a module of
//! measurements measures what a schema declares.

use serde_json::Value;

/// What stops a call besides a missing thing on the map.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(i32)]
pub enum Fault {
  Index = 1,
  Zero = 2,
  Steps = 3,
  Memory = 4,
  Empty = 5,
  Root = 6,
  Whole = 7,
  Unequal = 8,
  /// Something is missing, and the memory says what.
  Missing = 9,
  Count = 10,
  NoNumber = 11,
  /// A measurement gave something that means nothing.
  Measured = 12,
  /// It looks farther than its `reach`.
  Reach = 13,
}

/// Explain the high byte of a stopped call from the Python and TypeScript
/// compiler.
pub fn fault(number: u32, file: &str) -> String {
  use Fault::*;
  // Another compiler can use the same numbers with different meanings.
  if !file.ends_with(".py") && !file.ends_with(".ts") {
    return format!("the rule module stopped with code {number}");
  }
  let reasons = [
    (Index, "index out of bounds. Check the length before indexing"),
    (Zero, "division by zero. Check the divisor"),
    (
      Steps,
      "the rule ran out of steps. Check the size of its loops and searches",
    ),
    (Memory, "the rule ran out of memory. Keep smaller lists"),
    (Empty, "the list is empty. Check its length before taking a value"),
    (Root, "square root of a negative number. Check the argument"),
    (Whole, "whole number out of range. Check the size of the calculation"),
    (
      Unequal,
      "the lists have different lengths. Check their lengths before pairing them",
    ),
    (
      Missing,
      "a required reading is missing. Check which data the rule reads",
    ),
    (Count, "wrong number of values to unpack. Check the length of the list"),
    (NoNumber, "the calculation gave no finite number. Check its inputs"),
    (
      Measured,
      "invalid measurement. Check the value and type returned by the measurement",
    ),
    (Reach, "the search exceeds reach. Increase reach or shorten the search"),
  ];
  reasons.iter().find(|(kind, _)| *kind as u32 == number).map_or_else(
    || format!("unknown stop code {number} from the rule module"),
    |(_, text)| (*text).into(),
  )
}

/// Before the first section: the magic word and the version.
const HEAD: &[u8] = b"\0asm\x01\0\0\0";
/// Numbers of sections.
const CUSTOM: u8 = 0;
const IMPORTS: u8 = 2;
const EXPORTS: u8 = 7;
/// Of what is imported or exported.
const FUNCTION: u8 = 0;

/// The custom section of that name.
pub fn section<'a>(module: &'a [u8], name: &str) -> Option<&'a [u8]> {
  sections(module).find_map(|(kind, mut body)| {
    let named = kind == CUSTOM && take(&mut body)? == name.as_bytes();
    named.then_some(body)
  })
}

/// Names of the functions that it exports.
pub fn exports(module: &[u8]) -> Option<Vec<String>> {
  let Some((_, mut body)) = sections(module).find(|(kind, _)| *kind == EXPORTS) else {
    return Some(Vec::new());
  };
  let mut names = Vec::new();
  for _ in 0..number(&mut body)? {
    let name = text(&mut body)?;
    let kind = byte(&mut body)?;
    number(&mut body)?;
    names.extend((kind == FUNCTION).then_some(name));
  }
  Some(names)
}

/// Names of what it imports from here, such as `measure`.
pub fn imports(module: &[u8], from: &str) -> Option<Vec<String>> {
  let Some((_, mut body)) = sections(module).find(|(kind, _)| *kind == IMPORTS) else {
    return Some(Vec::new());
  };
  let mut names = Vec::new();
  for _ in 0..number(&mut body)? {
    let (module, name) = (text(&mut body)?, text(&mut body)?);
    match byte(&mut body)? {
      FUNCTION => _ = number(&mut body)?,
      // A table has the type of what is in it before its limits.
      kind @ (1 | 2) => {
        if kind == 1 {
          byte(&mut body)?;
        }
        let has_end = byte(&mut body)? & 1 == 1;
        number(&mut body)?;
        if has_end {
          number(&mut body)?;
        }
      }
      // A global, with its type and whether it changes.
      3 => _ = (byte(&mut body)?, byte(&mut body)?),
      _ => return None,
    }
    names.extend((module == from).then_some(name));
  }
  Some(names)
}

fn sections(module: &[u8]) -> impl Iterator<Item = (u8, &[u8])> {
  let mut rest = module.strip_prefix(HEAD).unwrap_or_default();
  std::iter::from_fn(move || {
    let kind = byte(&mut rest)?;
    Some((kind, take(&mut rest)?))
  })
}

fn byte(bytes: &mut &[u8]) -> Option<u8> {
  let (&first, rest) = bytes.split_first()?;
  *bytes = rest;
  Some(first)
}

/// A number in groups of 7 bits.
fn number(bytes: &mut &[u8]) -> Option<usize> {
  let mut value = 0;
  for shift in [0, 7, 14, 21, 28] {
    let first = byte(bytes)?;
    value |= usize::from(first & 0x7f) << shift;
    if first < 0x80 {
      return Some(value);
    }
  }
  None
}

/// Bytes with their count before them.
fn take<'a>(bytes: &mut &'a [u8]) -> Option<&'a [u8]> {
  let length = number(bytes)?;
  let (taken, rest) = bytes.split_at_checked(length)?;
  *bytes = rest;
  Some(taken)
}

fn text(bytes: &mut &[u8]) -> Option<String> {
  String::from_utf8(take(bytes)?.to_vec()).ok()
}

/// Whether what a module says in its section `measures` is what the layout of
/// a schema declares.
///
/// # Errors
/// Says what is another one.
pub fn fits(layout: &Value, section: &Value) -> Result<(), String> {
  let all = section["measures"].as_object().filter(|all| !all.is_empty());
  let all = all.ok_or("this module measures nothing")?;
  let names = || all.keys().cloned().collect::<Vec<_>>().join(", ");
  let schema = section
    .get("schema")
    .ok_or("this module does not say for which schema it is")?;
  let is_empty = |part: &str| section[part].as_array().is_none_or(Vec::is_empty);
  if schema.is_null() && !(is_empty("properties") && is_empty("kinds")) {
    return Err(format!(
      "{} reads properties or kinds, so it has to say of which schema",
      names()
    ));
  }
  if !schema.is_null() && *schema != layout["digest"] {
    return Err(format!(
      "{} was built for another schema than {} as it is now. Build it again",
      names(),
      layout["name"]
    ));
  }
  for (name, said) in all {
    let declared = &layout["measures"][name];
    if declared.is_null() {
      return Err(format!("the schema does not declare the measurement {name}"));
    }
    let parts = ["takes", "gives", "may_be_none"];
    if said.as_object().is_none_or(|said| said.len() != parts.len())
      || parts.iter().any(|part| said[part] != declared[part])
    {
      return Err(format!(
        "{name} takes or gives something else than the schema declares. Build it again"
      ));
    }
    for what in said["takes"].as_array().into_iter().flatten().chain([&said["gives"]]) {
      let what = what["list"].as_str().or(what.as_str()).unwrap_or_default();
      let is_quantity = !layout["quantities"][what].is_null();
      let units = section["quantities"][what].as_object();
      if is_quantity && units.is_none_or(serde_json::Map::is_empty) {
        return Err(format!("{name} does not say how it counts a {what}"));
      }
    }
  }
  for (quantity, units) in section["quantities"].as_object().into_iter().flatten() {
    for (unit, count) in units.as_object().into_iter().flatten() {
      let here = layout["quantities"][quantity][unit].as_f64();
      if here.is_none() || here != count.as_f64() {
        return Err(format!(
          "{} counts {quantity} in {unit} as another schema does",
          names()
        ));
      }
    }
  }
  Ok(())
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;

  #[test]
  fn what_a_module_takes_and_gives_is_read() {
    let text = [
      HEAD,
      b"\x00\x05\x04rule\x00\x07\x04name{}",
      // A memory with an end, a table without one, a global, and two functions.
      b"\x02\x33\x05\x01m\x01a\x02\x01\x01\x81\x01\x01m\x01b\x01\x70\x00\x01\x01m\x01c\x03\x7f\x00",
      b"\x07measure\x03sag\x00\x80\x01\x04core\x03why\x00\x01",
      b"\x07\x10\x02\x06memory\x02\x00\x03sag\x00\x02",
    ];
    let module = text.concat();
    assert_eq!(section(&module, "rule"), Some(&b""[..]));
    assert_eq!(section(&module, "name"), Some(&b"{}"[..]));
    assert_eq!(section(&module, "none"), None);
    assert_eq!(exports(&module), Some(vec!["sag".to_owned()]));
    assert_eq!(imports(&module, "measure"), Some(vec!["sag".to_owned()]));
    assert_eq!(imports(&module, "core"), Some(vec!["why".to_owned()]));
    // What is cut off gives less and never something else.
    for length in 0..module.len() {
      let cut = &module[..length];
      assert!(imports(cut, "measure").is_none_or(|names| names.is_empty() || names == ["sag"]));
      assert!(exports(cut).is_none_or(|names| names.is_empty()));
    }
  }

  #[test]
  fn a_module_fits_what_is_declared() {
    let sag = json!({"takes": ["Rope", {"list": "Place"}], "gives": "Length", "may_be_none": false});
    let layout = json!({"name": "park", "digest": "7", "quantities": {"Length": {"um": 1.0, "mm": 1000.0}, "Weight": {"g": 1}},
      "measures": {"sag": sag, "other": sag}});
    let with = |path: &str, value: Value| {
      let mut said = json!({"schema": "7", "quantities": {"Length": {"um": 1}}, "measures": {"sag": sag}});
      if let Some(one) = said.pointer_mut(path) {
        *one = value;
      } else {
        said[path.trim_start_matches('/')] = value;
      }
      fits(&layout, &said)
    };
    assert_eq!(with("/none", json!(0)), Ok(()));
    assert_eq!(with("/schema", Value::Null), Ok(()));
    // One that reads something is for one schema only.
    let mut said = json!({"schema": null, "properties": [["post", "width"]], "quantities": {"Length": {"um": 1}}, "measures": {"sag": sag}});
    assert!(fits(&layout, &said).unwrap_err().contains("of which schema"));
    said["properties"] = json!([]);
    assert_eq!(fits(&layout, &said), Ok(()));
    said["kinds"] = json!(["post"]);
    assert!(fits(&layout, &said).unwrap_err().contains("of which schema"));
    said.as_object_mut().unwrap().remove("schema");
    assert!(
      fits(&layout, &said)
        .unwrap_err()
        .contains("does not say for which schema")
    );
    for (path, value, wrong) in [
      ("/schema", json!("8"), "another schema"),
      ("/measures", json!({}), "measures nothing"),
      (
        "/measures",
        json!({"slack": sag}),
        "does not declare the measurement slack",
      ),
      ("/measures/sag/gives", json!("Weight"), "something else"),
      ("/measures/sag/takes/1", json!("Place"), "something else"),
      ("/measures/sag/may_be_none", json!(true), "something else"),
      ("/quantities", json!({}), "does not say how it counts a Length"),
      ("/quantities/Length", json!({}), "does not say how it counts a Length"),
      ("/quantities/Length/um", json!(1000), "as another schema does"),
      ("/quantities/Length", json!({"nm": 1}), "as another schema does"),
      ("/quantities/Length", json!({"nm": null}), "as another schema does"),
    ] {
      let said = with(path, value).unwrap_err();
      assert!(said.contains(wrong), "{path}: {said}");
    }
  }
}
