//! Regenerate docs/codes.md from the public codes.
fn main() {
  print!("{}", loxodrome_digest::codes::Code::page());
}
