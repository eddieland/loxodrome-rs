//! Prints the kinds of the schema, for `lib.rs`.

use std::path::Path;

fn main() -> Result<(), String> {
  println!("cargo::rerun-if-changed=schema.toml");
  println!("cargo::rerun-if-changed=words.rs");
  println!("cargo::rerun-if-env-changed=LOX_KINDS");
  let folder = std::env::var("OUT_DIR").map_err(|error| error.to_string())?;
  let kinds = loxodrome_schema::print("rust", "schema.toml")?;
  std::fs::write(Path::new(&folder).join("kinds.rs"), kinds).map_err(|error| error.to_string())
}
