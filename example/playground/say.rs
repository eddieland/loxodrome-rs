//! Prints what a rule says about itself.

fn main() -> std::process::ExitCode {
  loxodrome_rules::say(&playground::rules::all())
}
