//! What a shell offers on Tab. The scripts call this program again with the
//! words so far. It reads schemas, the rule section of modules and saved
//! reports, runs no module, and says nothing about an error.

use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};

use loxodrome_host::keep::report_in;
use serde_json::Value;

use crate::commands::{self, SHELLS};
use crate::explain::list;
use crate::folder::files;
use crate::python;
use crate::schemas::{Schema, is_drawing, text};
use crate::spelling::{shell as quote, truthy};

/// The hidden first word of such a call.
pub const COMMAND: &str = "__complete";
/// A larger report would make the shell wait.
const LONGEST: usize = 16 << 20;
/// Where bash cuts a word in several.
const BREAKS: [&str; 3] = [":", "@", "="];
const SETTINGS: [&str; 5] = [
  "schema.toml",
  "budgets.toml",
  "pyproject.toml",
  "Cargo.toml",
  "rust-toolchain.toml",
];

/// The adapter for a shell. It names this very program, so that a file in the
/// folder where somebody presses Tab never runs.
pub fn script(shell: &str) -> io::Result<String> {
  let program = std::env::current_exe()?;
  let runner = format!("{} {COMMAND}", quote(&[&program.display().to_string()]));
  let script = match shell {
    "bash" => include_str!("complete/lox-rs.bash"),
    "zsh" => include_str!("complete/lox-rs.zsh"),
    _ => include_str!("complete/lox-rs.fish"),
  };
  Ok(script.replace("RUNNER", &runner))
}

/// The number of the word at the cursor, and all words after the program.
pub fn run(args: &[String]) -> io::Result<()> {
  let Some((at, words)) = args.split_first() else {
    return Ok(());
  };
  let Some(at) = at.parse().ok().and_then(|at: usize| at.checked_sub(1)) else {
    return Ok(());
  };
  let (words, at, cut) = joined(words, at);
  let mut found = candidates(&words, at);
  found.sort_unstable();
  found.dedup();
  let prefix = words.get(at).map_or("", String::as_str);
  let mut out = String::new();
  for value in found.iter().filter(|value| value.starts_with(prefix)) {
    if !value.contains(char::is_control) {
      out += &value[cut..];
      out.push('\n');
    }
  }
  io::stdout().write_all(out.as_bytes())
}

/// Bash cuts `judge:Bin` and `post.near/A@B` in three and replaces only the
/// last piece, which begins with the `@` but after the others. Give the whole
/// words back, and how much of the one at the cursor stays as it is.
fn joined(words: &[String], at: usize) -> (Vec<String>, usize, usize) {
  let (mut whole, mut place, mut cut) = (Vec::<String>::new(), None, 0);
  let mut before = "";
  for (n, word) in words.iter().enumerate() {
    let is_break = BREAKS.contains(&word.as_str());
    match whole.last_mut() {
      // The first word is a command.
      Some(last) if n > 1 && (is_break || BREAKS.contains(&before)) => {
        if n == at {
          cut = match (word.as_str(), before) {
            ("@", _) => last.len(),
            (_, "@") if !is_break => last.len() - 1,
            _ if is_break => last.len() + word.len(),
            _ => last.len(),
          };
        }
        last.push_str(word);
      }
      _ => whole.push(word.clone()),
    }
    if n == at {
      place = Some(whole.len() - 1);
      break;
    }
    before = word;
  }
  let place = place.unwrap_or(whole.len());
  whole.extend(words.iter().skip(at + 1).cloned());
  (whole, place, cut)
}

fn owned(all: &[&str]) -> Vec<String> {
  all.iter().map(|one| (*one).to_owned()).collect()
}

fn candidates(words: &[String], at: usize) -> Vec<String> {
  let prefix = words.get(at).map_or("", String::as_str);
  let before = words[..at.min(words.len())].iter().map(String::as_str);
  let before: Vec<_> = before.filter(|word| !matches!(*word, "--json" | "--text")).collect();
  let root = commands::root(true);
  let mut all: Vec<_> = root.get_subcommands().map(|one| one.get_name().to_owned()).collect();
  if python::program().is_some() {
    all.extend(owned(&commands::NAMES));
  }
  let names = || all.iter().cloned();
  let [name, args @ ..] = &before[..] else {
    return if prefix.starts_with('-') {
      owned(&["--json", "--text", "--version", "--help"])
    } else {
      names().collect()
    };
  };
  if *name == "help" {
    return if args.is_empty() {
      names().filter(|name| name != "help").collect()
    } else {
      Vec::new()
    };
  }
  let Some(command) = root.find_subcommand(name) else {
    return Vec::new();
  };
  // Each option, and whether it takes a word.
  let everywhere = owned(&["-h", "--help", "--json", "--text"]);
  let mut options: Vec<_> = everywhere.into_iter().map(|one| (one, false)).collect();
  for one in command.get_arguments().filter(|one| !one.is_hide_set()) {
    let long = one.get_long().map(|long| format!("--{long}"));
    options.extend(long.map(|long| (long, one.get_action().takes_values())));
  }
  if prefix.starts_with('-') {
    return options.into_iter().map(|one| one.0).collect();
  }
  let takes = |word: &str| options.iter().any(|one| one.0 == word && one.1);
  let (mut given, mut open) = (Vec::new(), false);
  for word in args {
    if open {
      open = false;
    } else if word.starts_with('-') {
      open = takes(word);
    } else {
      given.push(*word);
    }
  }
  let last = args.last().copied().unwrap_or_default();
  if open && !["--any", "--only", "--without", "--profile"].contains(&last) {
    return owned(if last == "--jobs" { &["auto"] } else { &[] });
  }
  let folder = given.first().filter(|folder| Path::new(folder).is_dir());
  let folder = folder.copied().unwrap_or(".");
  match *name {
    _ if last == "--profile" => profiles(folder),
    "completion" => owned(&SHELLS),
    "find" if !given.is_empty() => terms(folder),
    "explain" if given.is_empty() => keys(words),
    _ => Vec::new(),
  }
}

/// Settings files near the folder, seen from here.
fn profiles(folder: &str) -> Vec<String> {
  let Ok(root) = Path::new(folder).canonicalize() else {
    return Vec::new();
  };
  let Ok(here) = std::env::current_dir().and_then(|here| here.canonicalize()) else {
    return Vec::new();
  };
  let above = root.parent().unwrap_or(&root);
  let places = [
    root.clone(),
    root.join("profiles"),
    root.join("data"),
    above.join("data"),
    here.clone(),
  ];
  let mut found = Vec::new();
  for file in places.iter().flat_map(|place| all_in(place, "toml")) {
    let name = file.file_name().unwrap_or_default().to_string_lossy().into_owned();
    if !SETTINGS.contains(&name.as_str()) {
      found.extend(seen_from(&here, &file));
    }
  }
  found
}

fn all_in(folder: &Path, ending: &str) -> Vec<PathBuf> {
  let entries = fs::read_dir(folder).into_iter().flatten().flatten();
  let mut files: Vec<_> = entries.map(|one| one.path()).collect();
  files.retain(|file| file.extension().is_some_and(|own| own == ending));
  files.sort();
  files
}

fn seen_from(here: &Path, file: &Path) -> Option<String> {
  let shared = here
    .components()
    .zip(file.components())
    .take_while(|(one, other)| one == other)
    .count();
  let up = here.components().skip(shared).map(|_| Path::new(".."));
  let down = file.components().skip(shared).map(|part| Path::new(part.as_os_str()));
  let path: PathBuf = up.chain(down).collect();
  path.to_str().map(str::to_owned)
}

/// Kinds and columns of the schema, and what their types allow.
fn terms(folder: &str) -> Vec<String> {
  let open = Schema::open(folder).ok().or_else(|| Schema::compiled(folder).ok());
  let Some(schema) = open else {
    return Vec::new();
  };
  let mut terms = owned(&["angle"]);
  for (kind, class) in schema.names.iter().map(|kind| (kind, schema.class(kind))) {
    terms.push(class.to_owned());
    for column in list(&schema.kinds[kind], "properties") {
      let key = format!("{class}.{}", text(&column["name"]));
      let required = truthy(&column["required"]);
      if truthy(&column["link"]) {
        if required {
          terms.push("required:link".into());
          terms.push(format!("required:{key}"));
        }
      } else if column["type"] == "str" {
        terms.extend(owned(&["text:contains", "text:starts_with", "text:ends_with"]));
      } else if is_drawing(column) && !required {
        terms.push("search:near_drawn".into());
      }
      terms.push(key);
    }
  }
  terms
}

/// Findings of the saved report or kept runs. Without any, the rules, each
/// ready for the ids that follow.
fn keys(words: &[String]) -> Vec<String> {
  let report = words.iter().position(|word| word == "--report");
  let mut files: Vec<PathBuf> = report
    .and_then(|at| words.get(at + 1))
    .map(PathBuf::from)
    .into_iter()
    .collect();
  if report.is_none() {
    let is_run = |file: &PathBuf| file.extension().is_some_and(|ending| ending == "lox");
    files = words.iter().map(PathBuf::from).filter(is_run).collect();
    if files.is_empty() {
      files = all_in(Path::new("."), "lox");
      files.extend(["run.json", "report.json"].map(PathBuf::from));
    }
  }
  let found: Vec<_> = files.iter().filter_map(|file| findings(file)).flatten().collect();
  if !found.is_empty() || report.is_some() {
    return found;
  }
  let folder = words.iter().skip(1).find(|word| Path::new(word).is_dir());
  let folder = folder.map_or(".", String::as_str);
  let ids = ids(folder).into_iter();
  ids.map(|id| format!("{id}/")).collect()
}

fn findings(file: &Path) -> Option<Vec<String>> {
  // Never wait for a pipe.
  if !file.is_file() {
    return None;
  }
  let report = if file.extension().is_some_and(|ending| ending == "lox") {
    report_in(file, LONGEST).ok()?
  } else {
    let mut text = String::new();
    let mut start = File::open(file).ok()?.take(LONGEST as u64);
    start.read_to_string(&mut text).ok()?;
    serde_json::from_str(&text).ok()?
  };
  let all = [&report, &report["tried"]]
    .into_iter()
    .flat_map(|part| list(part, "findings"));
  Some(all.map(|one| text(&one["key"]).to_owned()).collect())
}

/// Read from the section of each module. Nothing is compiled.
fn ids(folder: &str) -> Vec<String> {
  let inside = files(&format!("{folder}/rules"), &["wasm"]).unwrap_or_default();
  let modules = if inside.is_empty() && Path::new(folder).join("schema.json").is_file() {
    files(folder, &["wasm"]).unwrap_or_default()
  } else {
    inside
  };
  let id = |file: &String| {
    let bytes = fs::read(file).ok()?;
    let section = loxodrome_digest::module::single_section(&bytes, "rule").ok()??;
    let section: Value = serde_json::from_slice(section).ok()?;
    section["rule"]["id"].as_str().map(str::to_owned)
  };
  modules.iter().filter_map(id).collect()
}

#[cfg(test)]
mod tests {
  use super::joined;

  #[test]
  fn bash_cuts_words() {
    for (words, at, whole, place, cut) in [
      (
        &["find", ".", "judge", ":", "Bi"][..],
        4,
        &["find", ".", "judge:Bi"][..],
        2,
        6,
      ),
      (&["find", ".", "judge", ":"], 3, &["find", ".", "judge:"], 2, 6),
      (&["find", ".", "Bi"], 2, &["find", ".", "Bi"], 2, 0),
      (
        &["explain", "room/P", "@", "A", "run.lox"],
        3,
        &["explain", "room/P@A", "run.lox"],
        1,
        6,
      ),
      (&["explain", "room/P", "@"], 2, &["explain", "room/P@"], 1, 6),
      (&["explain", "a", "@", "b", "run"], 4, &["explain", "a@b", "run"], 2, 0),
      (&["judge", "."], 2, &["judge", "."], 2, 0),
      // As zsh and fish give them.
      (&["find", ".", "judge:Bi"], 2, &["find", ".", "judge:Bi"], 2, 0),
    ] {
      let words: Vec<_> = words.iter().map(|word| (*word).to_owned()).collect();
      let (found, there, stays) = joined(&words, at);
      assert_eq!(
        (&found[..], there, stays),
        (
          &whole.iter().map(|w| (*w).to_owned()).collect::<Vec<_>>()[..],
          place,
          cut
        )
      );
    }
  }
}
