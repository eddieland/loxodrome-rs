//! What a call reads and writes beside files.

use std::ffi::OsString;
use std::fmt::Arguments;
use std::io::{self, Write};
use std::path::PathBuf;

/// The value of an environment variable, if it is set.
pub(crate) type Env<'a> = &'a dyn Fn(&str) -> Option<OsString>;

/// The words, environment and streams of one call. A program gives its own, a
/// test whatever it wants to see.
///
/// Files and relative paths are those of the process. So are the streams and
/// the environment of a Python `lox` that takes over, and of the host: it
/// finds its cache and scratch files by the environment, and writes advice on
/// a map, a refused map and notes on paging to stderr itself.
///
/// The caller flushes both streams after the call, since [`crate::run`] does
/// not always do so. Rust does it for its own stdout when a program ends.
pub struct Outside<'a> {
  /// The words after the name of the program.
  pub words: Vec<OsString>,
  /// The value of an environment variable, if it is set.
  pub env: &'a dyn Fn(&str) -> Option<OsString>,
  /// The full path of this program. The script of `completion` calls it again,
  /// and it never counts as the Python `lox`.
  pub program: &'a dyn Fn() -> io::Result<PathBuf>,
  /// Whether `stdout` is a terminal.
  pub is_terminal: bool,
  pub stdout: &'a mut dyn Write,
  pub stderr: &'a mut dyn Write,
}

impl Outside<'_> {
  /// Text on stdout as it is.
  pub(crate) fn print(&mut self, text: &str) -> io::Result<()> {
    self.stdout.write_all(text.as_bytes())
  }

  /// Text on stderr. Like `eprint!` it panics if nobody can read that.
  pub(crate) fn warn(&mut self, text: Arguments) {
    if let Err(error) = self.stderr.write_fmt(text) {
      panic!("failed printing to stderr: {error}");
    }
  }
}
