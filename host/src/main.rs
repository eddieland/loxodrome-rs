use std::process::ExitCode;

fn main() -> ExitCode {
  ExitCode::from(loxodrome_host::judging::command(std::env::args().skip(1).collect()))
}
