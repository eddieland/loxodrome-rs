use std::process::ExitCode;

fn main() -> ExitCode {
  ExitCode::from(loxodrome_host::command::try_rule(
    std::env::args().skip(1).collect(),
    None,
  ))
}
