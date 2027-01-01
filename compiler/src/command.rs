//! `lox-compile`: makes a module of WebAssembly from a rule in Python, or from
//! one in TypeScript that `typescript/build.mjs` has read.

use std::path::Path;
use std::{env, fs};

use serde_json::Value;

use crate::ast::File;
use crate::world::World;
use crate::{Build, Problem, imports, made, made_tree, parse, path};

const HELP: &str = "lox-compile [--lines | --explain] [--kinds MODULE] RULE.py SAID.json OUT.wasm [TIMES]
    MODULE is the dotted import name of the generated Python schema.
lox-compile [--lines | --explain] RULE.tree.json KINDS.py SAID.json OUT.wasm [TIMES]
    The same for a rule in TypeScript, which typescript/build.mjs has read. KINDS.py is what `lox-schema python` prints.

SAID.json is what `lox said` prints about the rule. Run it from the folder where the imports of the rule begin.
TIMES is how many times the usual steps and memory it may take: `lox-schema times`.
`--lines` leaves in the module which line of which file its code is from. The code is the same.
`--explain` also marks where measurements and gaps are formed. Use this build only for explanations.
";

/// Pass arguments after `lox-compile`. Writes the output module and returns
/// zero on success. A usage, input or compilation failure prints a diagnostic
/// on standard error and returns 2.
pub fn command(given: Vec<String>) -> u8 {
  match run(&given.iter().map(String::as_str).collect::<Vec<_>>()) {
    Ok(()) => 0,
    Err(error) => {
      eprintln!("lox-compile: {error}");
      2
    }
  }
}

fn run(given: &[&str]) -> Result<(), String> {
  let (build, given) = match given {
    ["--lines", given @ ..] => (Build::Lines, given),
    ["--explain", given @ ..] => (Build::Explain, given),
    given => (Build::Normal, given),
  };
  let (generated, given) = match given {
    ["--kinds", name, rest @ ..] => (Some(*name), rest),
    _ => (None, given),
  };
  let (kinds, given) = match given {
    [tree, kinds, rest @ ..] if tree.ends_with(".tree.json") => (Some(*kinds), [&[*tree], rest].concat()),
    given => (None, given.to_vec()),
  };
  let (rule, said, out, times) = match given[..] {
    [rule, said, out] => (rule, said, out, 1),
    [rule, said, out, times] => (rule, said, out, times.parse::<u8>().map_err(|_| HELP)?),
    _ => return Err(HELP.to_owned()),
  };
  let text = |file: &str| fs::read_to_string(file).map_err(|error| format!("{file}: {error}"));
  let said: Value = loxodrome_digest::json::read(&text(said)?).map_err(|error| format!("{said}: {error}"))?;
  if let Some(kinds) = kinds {
    let tree: Value = serde_json::from_str(&text(rule)?).map_err(|error| format!("{rule}: {error}"))?;
    let made = made_tree(&tree, &text(kinds)?, &said, times, build);
    let shown = |number: usize| tree["files"][number]["path"].as_str().unwrap_or("kinds.ts").to_owned();
    return write(out, made, shown);
  }
  let files = sources(rule)?;
  let generated = files.iter().position(|(name, _)| Some(name.as_str()) == generated);
  let shown = |number: usize| files.get(number).map_or(String::new(), |(name, _)| path(name));
  write(out, made(&files, &said, times, build, generated), shown)
}

/// Check an interpreted rule with the compiler's reader, without emitting a
/// guest.
///
/// # Errors
/// The same file, line and diagnostic as for a failed compilation.
pub fn check_plain(rule: &str, kinds: &str) -> Result<String, String> {
  check_source(rule, kinds).map(|(digest, ..)| digest)
}

/// The source digest, exact quantity checks and the module and name of
/// each table at its definition and where the rule reads it.
pub type CheckedSource = (String, bool, Vec<((String, String), (String, String))>);

/// Check the source before importing a Python rule.
///
/// # Errors
/// The same file, line and diagnostic as for a failed compilation.
pub fn check_source(rule: &str, kinds: &str) -> Result<CheckedSource, String> {
  let files = sources(rule)?;
  let generated = files.iter().position(|(name, _)| name == kinds);
  let check = || {
    let world = crate::read(&files, generated)?;
    let code = crate::checked(&world, &crate::declare::rule(&world)?)?;
    let tables = code
      .used
      .table_reads
      .into_iter()
      .map(|(number, reader, name)| {
        let (file, constant) = &world.constants[number];
        (
          (files[*file].0.clone(), constant.name.clone()),
          (files[reader].0.clone(), name),
        )
      })
      .collect();
    Ok((loxodrome_digest::digest(&files[0].1), code.checked_units, tables))
  };
  check().map_err(|Problem { at, text }| {
    let file = path(&files[at.file as usize].0);
    format!("{file}:{}:{}: {text}", at.line, at.column)
  })
}

/// The id of the rule in this source, however Python can write it: in any
/// quotes, in parts, as a constant or as one from another file. The rest of
/// the rule need not compile, and nothing runs. None if the id is computed or
/// the file is no Python.
pub fn rule_id(rule: &str) -> Option<String> {
  let mut trees = Vec::new();
  for (number, (name, source)) in sources(rule).ok()?.into_iter().enumerate() {
    let file = parse::parse(&source.replace("\r\n", "\n"), number as u32);
    // One that it imports matters only if the id comes from there.
    let mut file = file
      .or_else(|problem| (number > 0).then(File::default).ok_or(problem))
      .ok()?;
    // Other lines could change what a name means. A build refuses them, and
    // here they say nothing about the id.
    file.inside.runs.clear();
    file.classes.iter_mut().for_each(|class| class.inside.runs.clear());
    trees.push((name, file));
  }
  let world = World::read(&trees, false, None).ok()?;
  crate::declare::id(&world, &trees.first()?.1.inside.heads)
}

/// The complete Python inputs in compiler order, including generated kinds and
/// local helpers.
///
/// # Errors
/// The source or an imported file cannot be read.
pub fn sources(rule: &str) -> Result<Vec<(String, String)>, String> {
  let text = |file: &str| fs::read_to_string(file).map_err(|error| format!("{file}: {error}"));
  let source = Path::new(rule);
  let display = if source.is_absolute() {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    source
      .strip_prefix(cwd)
      .unwrap_or_else(|_| Path::new(source.file_name().unwrap_or_default()))
      .to_str()
      .ok_or(HELP)?
  } else {
    rule.strip_prefix("./").unwrap_or(rule)
  };
  let name = display.strip_suffix(".py");
  let mut files = vec![(name.ok_or(HELP)?.replace('/', "."), text(rule)?)];
  // The files of the user that it imports, and what those import.
  let mut at = 0;
  while let Some((_, source)) = files.get(at) {
    for from in imports(source) {
      let file = path(&from);
      if files.iter().all(|(name, _)| *name != from) && fs::exists(&file).unwrap_or(false) {
        files.push((from, text(&file)?));
      }
    }
    at += 1;
  }
  Ok(files)
}

/// `shown` gives the name of a file by its number.
fn write(out: &str, made: Result<Vec<u8>, Problem>, shown: impl Fn(usize) -> String) -> Result<(), String> {
  let made = made.map_err(|Problem { at, text }| {
    let file = shown(at.file as usize);
    format!("{file}:{}:{}: {text}", at.line, at.column)
  })?;
  fs::write(out, made).map_err(|error| format!("{out}: {error}"))
}
