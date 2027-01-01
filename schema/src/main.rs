//! `lox-schema`: checks a schema and prints what follows from it, for whoever
//! has no Python.

use std::process::ExitCode;

const HELP: &str = "lox-schema layout SCHEMA.toml    as plain data, in JSON
lox-schema json-schema SCHEMA.toml
    JSON Schema 2020-12 for a map and each table row. Only the loader checks repeated ids, link targets, extent, lines
    without two distinct places, and quantities after conversion.
lox-schema python SCHEMA.toml    the kinds, for rules in Python
lox-schema rust SCHEMA.toml      the same for rules in Rust: see build.rs of the example
lox-schema typescript SCHEMA.toml
    and for rules in TypeScript

lox-schema finish SCHEMA.toml SAID.json RULE.toml IN.wasm OUT.wasm
    The last step of a module with these kinds in it. SAID.json is what the rule says about itself, and RULE.toml the
    file beside it, with its limit. A sibling .rs file supplies optional numbers for fuzz.
lox-schema finish-lines …
    The same, and names of functions, files and lines stay in it, to measure where the rule spends its time. The build
    has to write them: for Rust, CARGO_PROFILE_RULE_DEBUG=line-tables-only and `--remap-path-prefix`.
lox-schema measures SCHEMA.toml SOURCE IN.wasm OUT.wasm
    The same for a module of measurements. SOURCE is the file to name when one stops at a line.
    Write it into the folder `measures` beside the schema: there rules and hosts look for it.

lox-schema fill SCHEMA.toml SAID.json RULE.toml
    What the rule says about itself with what that file says, and with the edition of each measurement, for a compiler.
lox-schema times SCHEMA.toml SAID.json
    How many times the usual budget a rule may take: `budgets.toml` beside the schema, or 1.
";

fn main() -> ExitCode {
  let words: Vec<String> = std::env::args().skip(1).collect();
  match run(&words.iter().map(String::as_str).collect::<Vec<_>>()) {
    Ok(said) => {
      print!("{said}");
      ExitCode::SUCCESS
    }
    Err(error) => {
      eprintln!("lox-schema: {error}");
      ExitCode::from(2)
    }
  }
}

fn run(words: &[&str]) -> Result<String, String> {
  let bytes = |file: &str| std::fs::read(file).map_err(|error| format!("{file}: {error}"));
  let declaration = |file: &str| std::fs::read_to_string(file).map_err(|error| format!("{file}: {error}"));
  match *words {
    [what, file] => loxodrome_schema::print(what, file),
    [what @ ("finish" | "finish-lines"), schema, said, file, from, to] => {
      let layout = loxodrome_schema::open(schema)?;
      let said =
        loxodrome_schema::fill(&layout, &declaration(said)?, file).map_err(|error| format!("{said}: {error}"))?;
      let finish = if what == "finish" {
        loxodrome_schema::finish
      } else {
        loxodrome_schema::finish_with_lines
      };
      let mut module = finish(&layout, &said, &bytes(from)?)?;
      loxodrome_schema::add_fuzz_targets(&layout, std::path::Path::new(file), &mut module);
      std::fs::write(to, module).map_err(|error| format!("{to}: {error}"))?;
      Ok(String::new())
    }
    ["fill", schema, said, file] => {
      let layout = loxodrome_schema::open(schema)?;
      loxodrome_schema::fill_for_compiler(&layout, &declaration(said)?, file)
        .map_err(|error| format!("{said}: {error}"))
    }
    ["measures", schema, source, from, to] => {
      // Check the new module against the source, even when the old output
      // has an incompatible revision and cannot be loaded.
      let layout = loxodrome_schema::read(schema, &declaration(schema)?)?;
      let module = loxodrome_schema::finish_measures(&layout, source, &bytes(from)?)?;
      std::fs::write(to, module).map_err(|error| format!("{to}: {error}"))?;
      Ok(String::new())
    }
    ["times", schema, said] => {
      let said = String::from_utf8_lossy(&bytes(said)?).into_owned();
      loxodrome_schema::times(schema, &said).map(|times| format!("{times}\n"))
    }
    _ => Err(HELP.to_owned()),
  }
}
