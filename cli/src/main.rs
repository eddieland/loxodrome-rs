//! `lox-rs`. The command itself is the library beside this file.

use std::process::ExitCode;

// For LOX_PAGING=always.
#[global_allocator]
static MEMORY: loxodrome_host::judging::paged::Paged = loxodrome_host::judging::paged::Paged;

fn main() -> ExitCode {
  ExitCode::from(loxodrome_cli::run(std::env::args_os().skip(1)))
}
