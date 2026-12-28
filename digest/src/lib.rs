//! Short names for a schema and for a file with words, by which a rule says
//! what it was built for. `contract.md` defines them, for programs in other
//! languages.

use serde_json::Value;

pub mod module;

/// No number in a layout is as large. From here on programs do not agree on how
/// a whole number is written.
pub const LARGEST: f64 = 9_007_199_254_740_992.0;

/// FNV-1a of 64 bits. It is for changes that people make, not for somebody who
/// wants to deceive.
pub fn digest(bytes: impl AsRef<[u8]>) -> String {
  format!("{:016x}", extend(OFFSET, bytes.as_ref()))
}

const OFFSET: u64 = 0xcbf2_9ce4_8422_2325;

fn extend(hash: u64, bytes: &[u8]) -> u64 {
  bytes.iter().fold(hash, |hash, byte| {
    (hash ^ u64::from(*byte)).wrapping_mul(0x0100_0000_01b3)
  })
}

/// Identify a packed input during loading without reading the file twice.
pub struct Reader<R>(R, u64);

impl<R> Reader<R> {
  /// Start at the first byte read through this wrapper.
  pub fn new(input: R) -> Self {
    Self(input, OFFSET)
  }

  /// Digest of exactly the bytes read so far.
  pub fn digest(&self) -> String {
    format!("{:016x}", self.1)
  }
}

impl<R: std::io::Read> std::io::Read for Reader<R> {
  fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
    let n = self.0.read(buf)?;
    self.1 = extend(self.1, &buf[..n]);
    Ok(n)
  }
}

/// The digest of a schema, from its layout as JSON.
pub fn of_layout(layout: &Value) -> String {
  digest(meaning(layout))
}

/// Everything in a layout that a rule can depend on, always written in the same
/// way. Texts for people are not in it, nor what is empty: a later layout can
/// have more names, and the digest of a schema that does not use them stays.
fn meaning(layout: &Value) -> String {
  let mut layout = layout.clone();
  leave_out(&mut layout, &["digest", "words", "measures", "version"]);
  for kind in all(&mut layout, "kinds") {
    leave_out(kind, &["class", "about"]);
    for one in all(kind, "properties") {
      leave_out(one, &["about"]);
    }
  }
  let mut out = String::new();
  write(&layout, &mut out);
  out
}

fn leave_out(value: &mut Value, names: &[&str]) {
  if let Some(object) = value.as_object_mut() {
    object.retain(|name, _| !names.contains(&name.as_str()));
  }
}

fn all<'v>(value: &'v mut Value, name: &str) -> impl Iterator<Item = &'v mut Value> {
  let list = value.get_mut(name).and_then(Value::as_array_mut);
  list.into_iter().flatten()
}

fn is_empty(value: &Value) -> bool {
  match value {
    Value::Null | Value::Bool(false) => true,
    Value::String(text) => text.is_empty(),
    Value::Array(all) => all.is_empty(),
    Value::Object(all) => all.is_empty(),
    Value::Bool(true) | Value::Number(_) => false,
  }
}

fn write(value: &Value, out: &mut String) {
  match value {
    Value::Object(object) => {
      let mut names: Vec<_> = object.iter().filter(|(_, value)| !is_empty(value)).collect();
      names.sort_unstable_by_key(|(name, _)| *name);
      out.push('{');
      for (at, (name, value)) in names.into_iter().enumerate() {
        if at > 0 {
          out.push(',');
        }
        out.push_str(&Value::from(name.as_str()).to_string());
        out.push(':');
        write(value, out);
      }
      out.push('}');
    }
    Value::Array(all) => {
      out.push('[');
      for (at, one) in all.iter().enumerate() {
        if at > 0 {
          out.push(',');
        }
        write(one, out);
      }
      out.push(']');
    }
    Value::Number(number) => match number.as_f64() {
      Some(count) if count.fract() == 0.0 && count.abs() < LARGEST => out.push_str(&(count as i64).to_string()),
      _ => out.push_str(&number.to_string()),
    },
    _ => out.push_str(&value.to_string()),
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;

  fn layout() -> Value {
    json!({
      "format": 3, "crs":"OGC:CRS84", "name": "park", "version": 3, "digest": "x", "words": {"words.py": "1"}, "measures": {"sag": {}},
      "limits_by": [], "quantities": {"Length": {"mm": 1000.0, "in": 25_400.5}},
      "kinds": [{"name": "post", "class": "Post", "number": 0, "is": [], "about": "It stands.",
        "properties": [{"number": 0, "name": "wood", "unit": null, "optional": true, "choices": ["", "oak"], "about": "What."}]}],
    })
  }

  #[test]
  fn it_is_the_one_that_the_contract_defines() {
    let text = r#"{"crs":"OGC:CRS84","format":3,"kinds":[{"name":"post","number":0,"properties":[{"choices":["","oak"],"name":"wood","number":0,"optional":true}]}],"name":"park","quantities":{"Length":{"in":25400.5,"mm":1000}}}"#;
    assert_eq!(meaning(&layout()), text);
    // From another program: FNV-1a of nothing and of "a".
    assert_eq!([digest(""), digest("a")], ["cbf29ce484222325", "af63dc4c8601ec8c"]);
  }

  #[test]
  fn what_a_rule_cannot_see_does_not_count() {
    let was = of_layout(&layout());
    let mut other = layout();
    other["version"] = json!(4);
    other["kinds"][0]["about"] = json!("It stands there.");
    other["kinds"][0]["class"] = json!("Pole");
    other["kinds"][0]["properties"][0]["lists"] = json!(false);
    other["lines"] = json!([]);
    assert_eq!(of_layout(&other), was);
    for (path, value) in [
      ("/kinds/0/properties/0/optional", json!(false)),
      ("/kinds/0/properties/0/choices/1", json!("pine")),
      ("/quantities/Length/mm", json!(1001)),
      ("/kinds/0/name", json!("pole")),
    ] {
      let mut other = layout();
      *other.pointer_mut(path).unwrap() = value;
      assert_ne!(of_layout(&other), was, "{path}");
    }
  }
}
