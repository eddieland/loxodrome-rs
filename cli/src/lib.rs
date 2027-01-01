//! `lox-rs`: the commands of `lox` that need no Python, on compiled rules.
//!
//! Stdout has the result and stderr the rest. A result, a diagnostic and an
//! exit code are the same bytes as from the Python `lox`. The page
//! `docs/rust-command.md` has every difference and its reason.
//!
//! [`run`] is the whole command in the process of its caller, on the words,
//! environment and streams of an [`Outside`].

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
mod outside;
mod paging;
mod python;
mod refusal;
mod replay;
mod report;
mod rows;
mod schema_change;
mod schemas;
mod spelling;

use std::io;

use crate::format::Format;
pub use crate::outside::Outside;

/// The version that every crate and package of this tree shares.
const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Run one call, and give back its exit code.
///
/// On Unix a call for the Python `lox` replaces the process and does not
/// return. `LOX_PYTHON=off` in the environment of the call keeps it here.
///
/// # Panics
/// If `stderr` cannot be written, as `eprintln!` does.
pub fn run(mut outside: Outside) -> u8 {
  let outside = &mut outside;
  let mut args = Vec::new();
  for word in &outside.words {
    let Some(word) = word.to_str() else {
      let word = word.display().to_string();
      outside.warn(format_args!("lox: {word} is not UTF-8.\n"));
      return 2;
    };
    args.push(word.to_owned());
  }
  if let Some((complete::COMMAND, words)) = args.split_first().map(|(first, rest)| (first.as_str(), rest)) {
    // Whatever went wrong would only disturb the line that somebody types.
    let _ = complete::run(words, outside);
    return 0;
  }
  let env = |name: &str| (outside.env)(name)?.into_string().ok();
  let format = Format::choose(&args, outside.is_terminal, env);
  dispatch::run(format.strip(args), &format, outside).unwrap_or_else(|error| {
    // A closed pipe is the reader's choice and needs no message.
    if error.kind() != io::ErrorKind::BrokenPipe {
      outside.warn(format_args!("lox: {error}\n"));
    }
    1
  })
}
