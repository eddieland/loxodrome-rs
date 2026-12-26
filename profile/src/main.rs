use std::process::ExitCode;

fn main() -> ExitCode {
  ExitCode::from(loxodrome_profile::command::command(std::env::args().skip(1).collect()))
}
