//! What a command did with its result, or why it has none.

use std::io::{self, Write};

use serde_json::{Map, Value};

use crate::envelope::Answer;
use crate::format::{Format, Mode};
use crate::spelling;

/// Why a command has no result.
pub(crate) enum Failure {
  /// Bad input. The text goes to stderr after `lox: `.
  Refused { message: String, file: Option<String> },
  /// The Python `lox` can do this. The text is for a machine without it.
  Source(String),
  /// The host already has words for it, as the Python command prints them.
  Host(String),
  /// Nobody reads the output any more, or it cannot be written.
  Output(io::Error),
}

impl From<String> for Failure {
  fn from(message: String) -> Self {
    Self::Refused { message, file: None }
  }
}

impl Failure {
  pub(crate) fn source(file: &str, folder: &str) -> Self {
    let folder = spelling::shell(&[folder]);
    Self::Source(format!(
      "{file}: lox-rs alone reads compiled rules. Compile them with lox compile {folder} --out DIR."
    ))
  }

  /// A file that cannot be read or written, in the words of Python.
  pub(crate) fn file(error: &io::Error, file: &str) -> Self {
    Self::Refused {
      message: spelling::file_error(error, file),
      file: Some(file.to_owned()),
    }
  }
}

impl From<io::Error> for Failure {
  fn from(error: io::Error) -> Self {
    Self::Output(error)
  }
}

/// What a command did with its result.
pub(crate) enum Done {
  Printed(u8),
  /// For the envelope of `--json`.
  Answer(Box<Answer>),
  /// The result is in a file. Only the envelope says more.
  Written(Box<Answer>),
}

/// Text on stdout as it is, or as fields of the envelope.
pub(crate) fn print_or(
  format: &Format,
  text: String,
  data: impl FnOnce(String) -> Map<String, Value>,
) -> Result<Done, Failure> {
  if format.mode == Mode::Json {
    return Ok(Done::Answer(Box::new(Answer {
      data: data(text),
      ..Answer::default()
    })));
  }
  print(&text)?;
  Ok(Done::Printed(0))
}

pub(crate) fn print(text: &str) -> io::Result<()> {
  io::stdout().write_all(text.as_bytes())
}
