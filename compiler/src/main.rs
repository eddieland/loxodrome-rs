use std::process::ExitCode;

fn main() -> ExitCode {
  ExitCode::from(rule_compiler::command::command(std::env::args().skip(1).collect()))
}
