//! Help with a first line on the format that the call got.

use std::io;

use crate::envelope::Answer;
use crate::format::{Format, Mode};
use crate::outside::Outside;

/// State the choice of format even when help itself is for a machine.
pub(crate) fn help(name: &str, format: &Format, outside: &mut Outside, body: &str) -> io::Result<u8> {
  let (mode, reason) = match format.mode {
    Mode::Plain if name == "json-schema" => ("raw JSON", format.reason.as_str()),
    Mode::Plain if name == "layout" || format.is_local() => ("raw JSON", "0.1.0"),
    Mode::Plain | Mode::Text => ("text", format.reason.as_str()),
    Mode::Json => ("json", format.reason.as_str()),
  };
  let (line, body) = (format!("Output: {mode} ({reason})"), body.trim_end());
  if format.mode == Mode::Json {
    let data = [("output".to_owned(), line.into()), ("help".to_owned(), body.into())];
    let mut answer = Answer {
      data: data.into_iter().collect(),
      ..Answer::default()
    };
    answer.print(outside.stdout, name, None)?;
  } else {
    writeln!(outside.stdout, "{line}\n{body}")?;
  }
  Ok(0)
}
