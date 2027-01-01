//! `lox-rs`: the commands of `lox` that need no Python, on compiled rules.
//!
//! Stdout has the result and stderr the rest. A result, a diagnostic and an
//! exit code are the same bytes as from the Python `lox`. The page
//! `docs/rust-command.md` has every difference and its reason.
//!
//! [`run`] is the whole command in the process of its caller.

mod arguments;
mod brand;
mod commands;
mod complete;
mod dispatch;
mod envelope;
mod explain;
mod files;
mod find;
mod folder;
mod format;
mod help;
mod judge;
mod outcome;
mod paging;
mod python;
mod refusal;
mod replay;
mod report;
mod rows;
mod schema_change;
mod schemas;
mod spelling;

use std::ffi::OsString;
use std::io::{self, IsTerminal};

use crate::format::Format;

/// The version that every crate and package of this tree shares.
const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Run one call, and give back its exit code. `words` are those after the name
/// of the program.
pub fn run(words: impl IntoIterator<Item = OsString>) -> u8 {
  let mut args = Vec::new();
  for word in words {
    match word.into_string() {
      Ok(word) => args.push(word),
      Err(word) => {
        eprintln!("lox: {} is not UTF-8.", word.display());
        return 2;
      }
    }
  }
  if let Some((complete::COMMAND, words)) = args.split_first().map(|(first, rest)| (first.as_str(), rest)) {
    // Whatever went wrong would only disturb the line that somebody types.
    let _ = complete::run(words);
    return 0;
  }
  let format = Format::choose(&args, io::stdout().is_terminal(), |name| std::env::var(name).ok());
  dispatch::run(format.strip(args), &format).unwrap_or_else(|error| {
    // A closed pipe is the reader's choice and needs no message.
    if error.kind() != io::ErrorKind::BrokenPipe {
      eprintln!("lox: {error}");
    }
    1
  })
}
