//! Python's spelling of JSON, floats, paths, shell words and file errors.

use std::fmt::Write;
use std::{fs, io};

use serde_json::Value;

use crate::outcome::Failure;

/// Compact JSON on one line. `ascii` escapes every other letter.
pub fn json(value: &Value, ascii: bool) -> String {
  Dump {
    ascii,
    ..Dump::default()
  }
  .text(value)
}

/// The options of `json.dumps`. Without any the text is compact.
#[derive(Clone, Copy, Default)]
pub struct Dump {
  /// Escape every letter beyond ASCII.
  pub ascii: bool,
  /// A space after each comma and colon, as by default.
  pub spaced: bool,
  /// One entry on each line, two spaces deeper than its parent.
  pub indented: bool,
  /// Names of an object in the order of their letters.
  pub sorted: bool,
}

impl Dump {
  pub fn text(self, value: &Value) -> String {
    let mut out = String::new();
    self.write(value, 0, &mut out);
    out
  }

  fn string(self, text: &str) -> String {
    if self.ascii {
      loxodrome_schema::ascii(text)
    } else {
      Value::from(text).to_string()
    }
  }

  fn write(self, value: &Value, depth: usize, out: &mut String) {
    match value {
      Value::String(text) => *out += &self.string(text),
      Value::Number(number) if number.is_f64() => *out += &float(number.as_f64().unwrap_or_default()),
      Value::Array(all) => self.list(['[', ']'], all.iter(), depth, out, |one, out| {
        self.write(one, depth + 1, out);
      }),
      Value::Object(all) => {
        let mut entries: Vec<_> = all.iter().collect();
        if self.sorted {
          entries.sort_by_key(|entry| entry.0);
        }
        self.list(['{', '}'], entries.into_iter(), depth, out, |(name, one), out| {
          *out += &self.string(name);
          *out += if self.spaced || self.indented { ": " } else { ":" };
          self.write(one, depth + 1, out);
        });
      }
      other => *out += &other.to_string(),
    }
  }

  fn list<T>(
    self,
    around: [char; 2],
    all: impl ExactSizeIterator<Item = T>,
    depth: usize,
    out: &mut String,
    mut write: impl FnMut(T, &mut String),
  ) {
    let line = |depth: usize, out: &mut String| {
      if self.indented {
        out.push('\n');
        out.extend(std::iter::repeat_n("  ", depth));
      }
    };
    let empty = all.len() == 0;
    out.push(around[0]);
    for (n, one) in all.enumerate() {
      if n > 0 {
        *out += if self.spaced && !self.indented { ", " } else { "," };
      }
      line(depth + 1, out);
      write(one, out);
    }
    if !empty {
      line(depth, out);
    }
    out.push(around[1]);
  }
}

/// `str(value)` for a value that came from JSON.
pub fn plain(value: &Value) -> String {
  match value {
    Value::String(text) => text.clone(),
    _ => repr(value),
  }
}

/// `repr(value)` for a value that came from JSON.
pub fn repr(value: &Value) -> String {
  match value {
    Value::Null => "None".into(),
    Value::Bool(true) => "True".into(),
    Value::Bool(false) => "False".into(),
    Value::String(text) => quoted(text),
    Value::Array(all) => format!("[{}]", all.iter().map(repr).collect::<Vec<_>>().join(", ")),
    Value::Object(all) => {
      let entries: Vec<_> = all
        .iter()
        .map(|(name, one)| format!("{}: {}", quoted(name), repr(one)))
        .collect();
      format!("{{{}}}", entries.join(", "))
    }
    Value::Number(_) => json(value, false),
  }
}

/// `repr` of a text. Letters beyond ASCII stay, as Python prints most of them.
pub fn quoted(text: &str) -> String {
  let quote = if text.contains('\'') && !text.contains('"') {
    '"'
  } else {
    '\''
  };
  let mut out = String::from(quote);
  for letter in text.chars() {
    match letter {
      '\\' => out += "\\\\",
      '\n' => out += "\\n",
      '\r' => out += "\\r",
      '\t' => out += "\\t",
      _ if letter == quote => out.extend(['\\', letter]),
      _ if (letter as u32) < 32 || letter as u32 == 127 => {
        let _ = write!(out, "\\x{:02x}", letter as u32);
      }
      _ => out.push(letter),
    }
  }
  out.push(quote);
  out
}

/// Whether Python takes the value for true.
pub fn truthy(value: &Value) -> bool {
  match value {
    Value::Null => false,
    Value::Bool(yes) => *yes,
    Value::Number(number) => number.as_f64() != Some(0.0),
    Value::String(text) => !text.is_empty(),
    Value::Array(all) => !all.is_empty(),
    Value::Object(all) => !all.is_empty(),
  }
}

/// `format(number, "g")`
pub fn general(number: f64) -> String {
  if number == 0.0 {
    return "0".into();
  }
  let short = format!("{number:.5e}");
  let (digits, exponent) = short.split_once('e').unwrap_or((&short, "0"));
  let exponent: i32 = exponent.parse().unwrap_or_default();
  let trimmed = |text: &str| {
    if text.contains('.') {
      text.trim_end_matches('0').trim_end_matches('.').to_owned()
    } else {
      text.to_owned()
    }
  };
  if (-4..6).contains(&exponent) {
    let places = usize::try_from(5 - exponent).unwrap_or_default();
    return trimmed(&format!("{number:.places$}"));
  }
  let sign = if exponent < 0 { '-' } else { '+' };
  format!("{}e{sign}{:02}", trimmed(digits), exponent.abs())
}

/// `html.escape(text)`
pub fn html(text: &str) -> String {
  tags(text).replace('"', "&quot;").replace('\'', "&#x27;")
}

/// `html.escape(text, quote=False)`
pub fn tags(text: &str) -> String {
  text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// `text.splitlines()`
pub fn lines(text: &str) -> Vec<&str> {
  let ends = |letter: char| matches!(letter, '\n'..='\r' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}');
  let mut all = Vec::new();
  let mut rest = text;
  while let Some(at) = rest.find(ends) {
    all.push(&rest[..at]);
    rest = &rest[at..];
    let end = if rest.starts_with("\r\n") {
      2
    } else {
      rest.chars().next().map_or(0, char::len_utf8)
    };
    rest = &rest[end..];
  }
  if !rest.is_empty() {
    all.push(rest);
  }
  all
}

/// The shortest digits that give the number back, with an exponent where
/// Python starts to use one.
fn float(number: f64) -> String {
  let short = format!("{number:e}");
  let (digits, exponent) = short.split_once('e').unwrap_or((&short, "0"));
  let exponent: i32 = exponent.parse().unwrap_or_default();
  if (-4..16).contains(&exponent) {
    let plain = number.to_string();
    return if plain.contains('.') { plain } else { plain + ".0" };
  }
  let sign = if exponent < 0 { '-' } else { '+' };
  format!("{digits}e{sign}{:02}", exponent.abs())
}

/// A path without `.` and doubled slashes, as `str(Path(…))`.
pub fn path(given: &str) -> String {
  let parts: Vec<_> = given
    .split('/')
    .filter(|part| !part.is_empty() && *part != ".")
    .collect();
  let root = if given.starts_with('/') { "/" } else { "" };
  if parts.is_empty() && root.is_empty() {
    ".".to_owned()
  } else {
    root.to_owned() + &parts.join("/")
  }
}

/// A command that a shell reads back as these words.
pub fn shell(words: &[&str]) -> String {
  let mut out = String::new();
  for word in words {
    if !out.is_empty() {
      out.push(' ');
    }
    let safe = |letter: char| letter.is_ascii_alphanumeric() || "@%+=:,./-_".contains(letter);
    if !word.is_empty() && word.chars().all(safe) {
      out += word;
    } else {
      let _ = write!(out, "'{}'", word.replace('\'', "'\"'\"'"));
    }
  }
  out
}

/// The text of a file. What goes wrong is said as Python says it.
pub fn read_file(file: &str) -> Result<String, Failure> {
  fs::read_to_string(file).map_err(|error| Failure::file(&error, file))
}

/// `[Errno 2] No such file or directory: 'run.lox'`
pub fn file_error(error: &io::Error, path: &str) -> String {
  let text = error.to_string();
  let Some(number) = error.raw_os_error() else {
    return format!("{path}: {text}");
  };
  let text = text.split(" (os error").next().unwrap_or_default();
  format!("[Errno {number}] {text}: {}", quoted(path))
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{Dump, general, json as spell, lines, path, repr, shell};

  #[test]
  fn the_bytes_that_python_writes() {
    let value =
      json!({"a":[1.0, 1e-5, 0.0001, 1e16, 123456789012345680.0, 1e15, -0.0, 2.5e-7, 7], "é":"\u{1f}\"\u{1f6dd}"});
    let numbers = "[1.0,1e-05,0.0001,1e+16,1.2345678901234568e+17,1000000000000000.0,-0.0,2.5e-07,7]";
    assert_eq!(
      spell(&value, false),
      format!("{{\"a\":{numbers},\"é\":\"\\u001f\\\"\u{1f6dd}\"}}")
    );
    assert_eq!(
      spell(&value, true),
      format!("{{\"a\":{numbers},\"\\u00e9\":\"\\u001f\\\"\\ud83d\\udedd\"}}")
    );
  }

  #[test]
  fn numbers_and_words_as_python_prints_them() {
    for (number, said) in [
      (0.0, "0"),
      (1000.0, "1000"),
      (0.1, "0.1"),
      (1_000_000.0, "1e+06"),
      (1_234_567.0, "1.23457e+06"),
      (0.00001, "1e-05"),
      (999_999.9, "1e+06"),
      (123.456_789, "123.457"),
    ] {
      assert_eq!(general(number), said);
    }
    assert_eq!(
      repr(&json!(["a'b", null, true, 2.0, {"c":"\n"}])),
      "[\"a'b\", None, True, 2.0, {'c': '\\n'}]"
    );
    assert_eq!(lines("a\r\nb\u{2028}\nc\n"), ["a", "b", "", "c"]);
    let value = json!({"b":[1,{}],"a":[]});
    let dump = |spaced, indented, sorted| {
      let ascii = false;
      Dump {
        ascii,
        spaced,
        indented,
        sorted,
      }
      .text(&value)
    };
    assert_eq!(dump(true, false, true), r#"{"a": [], "b": [1, {}]}"#);
    assert_eq!(
      dump(false, true, false),
      "{\n  \"b\": [\n    1,\n    {}\n  ],\n  \"a\": []\n}"
    );
  }

  #[test]
  fn paths_and_words() {
    let paths = [
      ("./a//b/", "a/b"),
      ("", "."),
      ("/", "/"),
      ("../a/.", "../a"),
      ("-m", "-m"),
    ];
    for (given, said) in paths {
      assert_eq!(path(given), said);
    }
    assert_eq!(
      shell(&["lox", "a b", "it's", "", "post.near/P~Q"]),
      r#"lox 'a b' 'it'"'"'s' '' 'post.near/P~Q'"#
    );
  }
}
