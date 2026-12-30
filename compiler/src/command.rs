//! `lox-compile`: makes a module of WebAssembly from a rule in Python, or from
//! one in TypeScript that `typescript/build.mjs` has read.

use std::path::Path;
use std::{env, fs};

use serde_json::Value;

use crate::{Build, Problem, imports, made, made_tree, path};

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
  match run(&given, None) {
    Ok(()) => 0,
    Err(error) => {
      eprintln!("lox-compile: {error}");
      2
    }
  }
}

/// Build a rule with the exact Python sources its caller loaded, or read them
/// from the command's paths when called on their own.
///
/// # Errors
/// Returns a diagnostic for invalid arguments, I/O or compilation.
pub fn run(args: &[String], sources_read: Option<&[(String, String)]>) -> Result<(), String> {
  let args = args.iter().map(String::as_str).collect::<Vec<_>>();
  let given = args.as_slice();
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
  let disk;
  let files = if let Some(files) = sources_read {
    files
  } else {
    disk = sources(rule)?;
    &disk
  };
  let generated = files.iter().position(|(name, _)| Some(name.as_str()) == generated);
  let shown = |number: usize| files.get(number).map_or(String::new(), |(name, _)| path(name));
  write(out, made(files, &said, times, build, generated), shown)
}

/// The source of a local dotted import, relative to the import root.
/// A directory alone can be a namespace package with no code of its own.
///
/// # Errors
/// Refuses competing definitions, including those of a parent package.
pub fn source_path(name: &str) -> Result<Option<String>, String> {
  let stem = name.replace('.', "/");
  let mut source = None;
  for part in Path::new(&stem).ancestors().take_while(|p| !p.as_os_str().is_empty()) {
    let file = part.with_extension("py");
    let package = part.join("__init__.py");
    if file.is_file() {
      if package.is_file() {
        return Err(format!(
          "Both {} and {} define the same import. Keep one.",
          file.display(),
          package.display()
        ));
      }
      if part != Path::new(&stem) {
        return Err(format!("{} is a module and cannot contain `{name}`", file.display()));
      }
      source = Some(file);
    } else if part == Path::new(&stem) && package.is_file() {
      source = Some(package);
    }
  }
  if let Some(file) = &source
    && file.is_symlink()
    && !file
      .canonicalize()
      .is_ok_and(|target| target.extension().is_some_and(|ext| ext == "py"))
  {
    return Err(format!("{} must link to a .py file.", file.display()));
  }
  Ok(source.map(|file| file.display().to_string()))
}

/// Check an interpreted rule with the compiler's reader, without emitting a
/// guest.
///
/// # Errors
/// The same file, line and diagnostic as for a failed compilation.
pub fn check_plain(files: &[(String, String)], kinds: &str) -> Result<(), String> {
  let generated = files.iter().position(|(name, _)| name == kinds);
  let check = || {
    let world = crate::read(files, generated)?;
    crate::checked(&world, &crate::declare::rule(&world)?)?;
    Ok(())
  };
  check().map_err(|Problem { at, text }| {
    let file = files
      .get(at.file as usize)
      .map_or_else(String::new, |(name, _)| path(name));
    format!("{file}:{}:{}: {text}", at.line, at.column)
  })
}

// Standalone lox-compile has no Python caller to pass in the resolved sources.
fn sources(rule: &str) -> Result<Vec<(String, String)>, String> {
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
  let stem = display.strip_suffix(".py").ok_or(HELP)?;
  if stem.rsplit('/').next().is_some_and(|name| name.contains('.')) {
    return Err(format!("Give {rule} a Python name before .py."));
  }
  let name = stem.replace('/', ".");
  source_path(&name)?;
  let mut seen = std::collections::HashSet::from([name.clone()]);
  let mut files = vec![(name, text(rule)?)];
  // The files of the user that it imports, and what those import.
  let mut at = 0;
  while let Some((_, source)) = files.get(at) {
    for from in imports(source) {
      if seen.insert(from.clone())
        && let Some(file) = source_path(&from)?
      {
        let name = file.trim_end_matches(".py").replace('/', ".");
        files.push((name, text(&file)?));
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
