//! `lox-rs`. The command itself is the library beside this file.

use std::io::{self, IsTerminal};
use std::process::ExitCode;

use loxodrome_cli::{Outside, run};

// For LOX_PAGING=always.
#[global_allocator]
static MEMORY: loxodrome_host::judging::paged::Paged = loxodrome_host::judging::paged::Paged;

fn main() -> ExitCode {
  ExitCode::from(run(Outside {
    words: std::env::args_os().skip(1).collect(),
    env: &|name| std::env::var_os(name),
    program: &std::env::current_exe,
    is_terminal: io::stdout().is_terminal(),
    stdout: &mut io::stdout(),
    stderr: &mut io::stderr(),
  }))
}
