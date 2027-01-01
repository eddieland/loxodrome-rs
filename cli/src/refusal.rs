//! How a call ends that has no result here: handed to the Python `lox`, or
//! refused with a file and an action.

use std::io;

use clap::error::{ContextKind, ContextValue, ErrorKind};

use crate::envelope::{Answer, problem};
use crate::format::{Format, Mode};
use crate::outside::Outside;
use crate::{commands, python};

/// Let the Python `lox` answer the whole call, or say why nothing does.
pub(crate) fn hand_over(name: &str, format: &Format, outside: &mut Outside, message: &str) -> io::Result<u8> {
  let Some(program) = python::program(outside.env) else {
    return refuse(name, format, outside, &format!("{message} {}", python::HINT), None);
  };
  if python::is_back(outside.env) {
    let message = format!(
      "{} starts lox-rs again, so it is not the Python lox.",
      program.display()
    );
    return refuse(name, format, outside, &message, None);
  }
  python::run(&program, &outside.words).or_else(|error| {
    let message = format!("cannot start {}: {error}", program.display());
    refuse(name, format, outside, &message, None)
  })
}

pub(crate) fn refuse(
  name: &str,
  format: &Format,
  outside: &mut Outside,
  message: &str,
  file: Option<String>,
) -> io::Result<u8> {
  outside.warn(format_args!("lox: {message}\n"));
  if format.mode == Mode::Json {
    let action = if message.contains("has no schema.toml") {
      "Run lox init in an empty folder or give the project folder.".to_owned()
    } else if commands::NAMES.contains(&name) {
      format!("lox help {name}")
    } else {
      "lox help".to_owned()
    };
    let mut answer = Answer {
      status: 2,
      issues: vec![problem(message, &action, file.as_deref(), None)],
      ..Answer::default()
    };
    answer.print(outside.stdout, name, None)?;
  }
  Ok(2)
}

/// What clap says over several lines, without the usage.
pub(crate) fn in_one_line(error: &clap::Error) -> String {
  let word = |kind| match error.get(kind) {
    Some(ContextValue::String(one)) => Some(one.clone()),
    Some(ContextValue::Strings(all)) => all.first().cloned(),
    _ => None,
  };
  let (what, near) = match error.kind() {
    ErrorKind::UnknownArgument => (ContextKind::InvalidArg, ContextKind::SuggestedArg),
    ErrorKind::InvalidSubcommand => (ContextKind::InvalidSubcommand, ContextKind::SuggestedSubcommand),
    _ => {
      let text = error.to_string();
      let first = text
        .trim_start_matches("error: ")
        .split("\n\n")
        .next()
        .unwrap_or_default();
      return first.split_whitespace().collect::<Vec<_>>().join(" ");
    }
  };
  let word_of = if what == ContextKind::InvalidArg {
    "option"
  } else {
    "command"
  };
  let near = word(near).map_or(String::new(), |near| format!(". Did you mean {near}?"));
  format!("Unknown {word_of} {}{near}", word(what).unwrap_or_default())
}
