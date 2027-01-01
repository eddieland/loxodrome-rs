//! Python's spelling of JSON, floats, paths, shell words and file errors.

use std::fmt::Write;
use std::io;

use serde_json::Value;

/// Compact JSON on one line. `ascii` escapes every other letter.
pub fn json(value: &Value, ascii: bool) -> String {
  let mut out = String::new();
  write(value, ascii, &mut out);
  out
}

fn write(value: &Value, ascii: bool, out: &mut String) {
  let string = |text: &str| {
    if ascii {
      loxodrome_schema::ascii(text)
    } else {
      Value::from(text).to_string()
    }
  };
  match value {
    Value::String(text) => *out += &string(text),
    Value::Number(number) if number.is_f64() => *out += &float(number.as_f64().unwrap_or_default()),
    Value::Array(all) => {
      out.push('[');
      for (n, one) in all.iter().enumerate() {
        if n > 0 {
          out.push(',');
        }
        write(one, ascii, out);
      }
      out.push(']');
    }
    Value::Object(all) => {
      out.push('{');
      for (n, (name, one)) in all.iter().enumerate() {
        if n > 0 {
          out.push(',');
        }
        *out += &string(name);
        out.push(':');
        write(one, ascii, out);
      }
      out.push('}');
    }
    other => *out += &other.to_string(),
  }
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

/// `[Errno 2] No such file or directory: 'run.lox'`
pub fn file_error(error: &io::Error, path: &str) -> String {
  let text = error.to_string();
  let Some(number) = error.raw_os_error() else {
    return format!("{path}: {text}");
  };
  let text = text.split(" (os error").next().unwrap_or_default();
  let quote = if path.contains('\'') && !path.contains('"') {
    '"'
  } else {
    '\''
  };
  let mut name = path.replace('\\', "\\\\");
  if quote == '\'' {
    name = name.replace('\'', "\\'");
  }
  format!("[Errno {number}] {text}: {quote}{name}{quote}")
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{json as spell, path, shell};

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
