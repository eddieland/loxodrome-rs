//! What a module of WebAssembly says about itself, and whether a module of
//! measurements measures what a schema declares.

use serde_json::Value;

/// What the 0.1.1 rule reader can express. The writer also knows whether
/// the code can return a decision or skip directly, without any import, or
/// counts in a unit that 0.1.1 does not have. Both are `newer`.
///
/// # Errors
/// The first feature that requires a newer rule format.
pub fn check_format_three(section: &Value, newer: bool) -> Result<(), &'static str> {
  let rule = &section["rule"];
  if rule.get("limit").is_none() {
    return Err("A format 3 rule needs a limit");
  }
  if rule.get("distance_limits").is_some() {
    return Err("Pair distance limits need rule format 4");
  }
  let numbers = ["numbers", "ends"]
    .into_iter()
    .flat_map(|key| rule[key].as_array().into_iter().flatten());
  if std::iter::once(&rule["limit"])
    .chain(numbers)
    .any(|n| n.get("round_to").is_some())
  {
    return Err("A rounding step needs rule format 4");
  }
  for read in section["reads"].as_array().into_iter().flatten() {
    if matches!(read.as_str(), Some("near_pair" | "emit_decided")) {
      return Err("Pair searches and emitted decisions need rule format 4");
    }
  }
  if newer {
    return Err("A decision, a skip or a new kind of unit needs rule format 4");
  }
  Ok(())
}

/// Finish the declaration after lowering, when the actual imports are known.
/// Keep an older declaration only when the older host can read the result.
pub fn finish_rule(section: &mut Value, mut reads: Vec<impl Ord + Into<String>>, newer: bool) {
  reads.sort_unstable();
  section["reads"] = reads.into_iter().map(|s| Value::String(s.into())).collect();
  if section["format"] == 3 && check_format_three(section, newer).is_err() {
    section["format"] = 4.into();
  }
}

/// Distinguish map literals like the empty string in a truth test from
/// verdict reasons. Preserve the module's text indices and format 3 bytes.
pub fn mark_map_literals(section: &mut Value) {
  if section["format"] == 4
    && let Some(texts) = section.get_mut("texts").and_then(Value::as_array_mut)
  {
    for text in texts {
      if text.as_str().is_some_and(|s| !valid_reason(s)) {
        *text = serde_json::json!({"literal": text.take()});
      }
    }
  }
}

/// Canonical positive ratio for a rounding step in format 4. Both components
/// must be exact whole numbers in every host. A decimal may need wider
/// intermediate values before cancelling common factors.
pub fn step_ratio(count: u128, denominator: u128) -> Option<(u64, u64)> {
  if count == 0 || denominator == 0 {
    return None;
  }
  let (mut a, mut b) = (count, denominator);
  while b != 0 {
    (a, b) = (b, a % b);
  }
  let (n, d) = (count / a, denominator / a);
  (n < 1 << 53 && d < 1 << 53).then_some((n as u64, d as u64))
}

/// A one-line reason must have ink. Ignore whitespace, formatting marks
/// and Unicode default-ignorable characters when checking for an empty label.
/// A joiner or variation selector inside visible text is fine.
pub fn valid_reason(text: &str) -> bool {
  text.len() <= 512
    && !text
      .chars()
      .any(|ch| ch.is_control() || matches!(ch, '\u{2028}' | '\u{2029}'))
    && text.chars().any(|ch| {
      !ch.is_whitespace()
        && !matches!(ch as u32,
      0xad | 0x34f | 0x600..=0x605 | 0x61c | 0x6dd | 0x70f | 0x890..=0x891 | 0x8e2 |
      0x115f..=0x1160 | 0x17b4..=0x17b5 | 0x180b..=0x180f | 0x200b..=0x200f |
      0x202a..=0x202e | 0x2060..=0x206f | 0x2800 | 0x3164 | 0xfe00..=0xfe0f |
      0xfeff | 0xffa0 | 0xfff0..=0xfffb | 0x110bd | 0x110cd | 0x13430..=0x1343f |
      0x1bca0..=0x1bca3 | 0x1d173..=0x1d17a | 0xe0000..=0xe0fff)
    })
}

/// High-byte stop codes in Python and TypeScript rule modules. Use
/// [`fault`] with the original file name. Other compilers assign their own
/// codes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(i32)]
pub enum Fault {
  /// A list access fell outside its available entries.
  Index = 1,
  /// A division would need a nonzero divisor.
  Zero = 2,
  /// The guest exhausted its work allowance during this call.
  Steps = 3,
  /// The guest could not grow its working storage within its allowance.
  Memory = 4,
  /// A list operation needs at least one entry.
  Empty = 5,
  /// A negative argument has no real square root.
  Root = 6,
  /// An integer calculation exceeded the permitted range.
  Whole = 7,
  /// Pairing needs equal list lengths.
  Unequal = 8,
  /// Something is missing, and the memory says what.
  Missing = 9,
  /// The number of values does not match the unpacking targets.
  Count = 10,
  /// Arithmetic produced NaN or infinity.
  NoNumber = 11,
  /// A measurement gave something that means nothing.
  Measured = 12,
  /// It looks farther than its `reach`.
  Reach = 13,
  /// A temporary path needs two or more places.
  ShortLine = 14,
  /// A quantity cannot retain its base-unit precision.
  Quantity = 15,
  /// A required entry was absent from a table.
  Key = 16,
  /// A dict grew under a loop that reads it.
  Changed = 17,
}

/// Shared by the compiler, native host and page.
pub const QUANTITY_RANGE: &str = "Keep the magnitude of a quantity below 2^53 base units.";

/// Explain the high byte of a stopped call from the Python and TypeScript
/// compiler.
/// Pass the extracted code. Only lower-case `.py` and `.ts` suffixes
/// select these messages. Unknown codes retain their number.
///
/// ```
/// use loxodrome_digest::module::{Fault, fault};
/// let code = Fault::Steps as u32;
/// assert!(fault(code, "gate.py").contains("steps"));
/// assert!(fault(code, "gate.rs").ends_with("code 3"));
/// ```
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
      "the rule ran out of steps. Check the size of searches and loops. A dict of some thousand keys is too large for a rule. With reachable, check how many neighbours each step visits",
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
    (ShortLine, "a line needs at least two places"),
    (Quantity, QUANTITY_RANGE),
    (
      Key,
      "key missing from table. Check membership first or use .get(key, default)",
    ),
    (
      Changed,
      "a dict got a new key while a loop went through it. Loop over a copy of the keys, such as list(counts)",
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

/// Borrow the payload of the sole matching custom section.
/// The name comparison is byte exact. A missing or repeated section, bad header
/// or truncated section before the match can give `None`. A present but empty
/// payload gives `Some(&[])`. This scans sections without compiling code.
///
/// ```
/// use loxodrome_digest::module::section;
/// let park = b"\0asm\x01\0\0\0\0\x07\x04rule{}";
/// assert_eq!(section(park, "rule"), Some(&b"{}"[..]));
/// assert_eq!(section(park, "measures"), None);
/// ```
pub fn section<'a>(module: &'a [u8], name: &str) -> Option<&'a [u8]> {
  single_section(module, name).ok().flatten()
}

/// As [`section`], distinguishing a repeat from an absent section.
///
/// # Errors
/// More than one custom section has this name.
pub fn single_section<'a>(module: &'a [u8], name: &str) -> Result<Option<&'a [u8]>, String> {
  let mut matching = sections(module).filter_map(|(kind, mut body)| {
    let named = kind == CUSTOM && take(&mut body)? == name.as_bytes();
    named.then_some(body)
  });
  let first = matching.next();
  if matching.next().is_some() {
    return Err(format!("the {name} section appears twice"));
  }
  Ok(first)
}

/// Function names in section order. Skips memories and other exports.
/// Malformed entries can give `None`. No readable export section gives
/// an empty vector, even for a bad header.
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

/// Names from the requested namespace in section order, including globals
/// and repeats. Unknown kinds or malformed entries can give `None`. A
/// missing section or bad header gives `Some(vec![])`.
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

/// Check the measurement declarations in section JSON against layout JSON.
/// A schema-independent module must declare `schema: null` and use no
/// properties or kinds. A module need only implement a subset of the layout.
/// This check ignores `format`, `words_of_core` and the module's byte digest.
/// The engine checks all three when opening measurements. A match here
/// says nothing about the functions the WebAssembly actually exports.
///
/// # Errors
/// Missing measurements or schema, incompatible digest, unknown measurement,
/// different arguments, result or optionality, or missing or incompatible
/// unit factors.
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
    let repeated = [module.as_slice(), b"\x00\x07\x04rule{}"].concat();
    assert_eq!(section(&repeated, "rule"), None);
    assert_eq!(section(&repeated, "name"), Some(&b"{}"[..]));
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
