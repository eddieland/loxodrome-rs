//! `layout`, `json-schema`, `describe` and `types`: what follows from a schema
//! alone.

use std::path::Path;

use clap::ArgMatches;
use serde_json::{Map, Value};

use crate::folder::join;
use crate::format::{Format, Mode};
use crate::outcome::{Done, Failure, print_or};
use crate::outside::Outside;
use crate::spelling::path;

pub fn run(name: &str, given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  let folder = path(given.get_one::<String>("folder").expect("clap requires a folder"));
  let file = join(&folder, "schema.toml");
  if name == "json-schema" || (name == "layout" && format.mode != Mode::Text) {
    let text = loxodrome_schema::print(name, &file)?;
    let data = |text: String| match serde_json::from_str(&text) {
      Ok(Value::Object(fields)) => fields,
      _ => unreachable!("both are a JSON object"),
    };
    return print_or(format, outside, text, data);
  }
  if !Path::new(&file).is_file() {
    return Err(format!("{folder} has no schema.toml").into());
  }
  let layout = loxodrome_schema::open(&file)?;
  let (field, text) = match name {
    "types" => ("typescript", layout.row_types()?),
    "layout" => ("markdown", layout.describe("lox layout --text")?),
    _ => ("markdown", layout.describe("lox describe")?),
  };
  print_or(format, outside, text, |text| {
    Map::from_iter([(field.to_owned(), text.into())])
  })
}
