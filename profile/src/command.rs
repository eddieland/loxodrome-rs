//! `lox-profile`: says where rules spend their time on a map.

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::Instant;

use loxodrome_host::{Budgets, Measures, budgets_given};
use serde_json::Value;

use crate::{Profile, VIEWER, set, table};

const HELP: &str =
  "lox-profile [--json] SCHEMA.json MODULE.wasm… MAP.json… [--source FOLDER] [--against FILE]… [--out NAME] [--runs N] [--budgets FILE]

Where rules spend their time on a map. Modules are of rules or of measurements; build them with lines, or the functions
have no names. Several maps count as pieces of one.

--source   the folder with the files of the rules, to show lines of code
--against  an older module of the only rule, or a report that `--out` wrote before: what changed?
--out      write NAME.json, the whole report, and NAME.flame.json, for a viewer of flame graphs
--json     print the report instead of the table
--runs     how often each map is judged at least, 5 if nothing is said
--budgets  budgets.toml: which rules may take more than others

lox-profile --set [--json [--anonymous]] [--share FILE] SCHEMA.json MODULE.wasm… MAP.json [--runs N]
            [--set-aside FILE]… [--budgets FILE]

EXPERIMENTAL. What the rules of a whole set ask twice on one map, and what running them together could save at most. The
report has the names of rules, files, kinds and fields. Settings in a .toml beside a module hold.

--share      write a new FILE for somebody else, always without names, and print what is in it. JSON if it ends in
             .json, or else text. Nothing is sent anywhere
--anonymous  leave the names out of --json
--runs       how often the set is judged without counters, 9 if nothing is said
--set-aside  a rule of the set that did not build
";

/// Pass arguments after `lox-profile`. Prints a table or JSON and
/// returns zero on success. With `--out` also writes report and flame
/// graph files. An input or setup failure prints a diagnostic and returns 1.
pub fn command(mut given: Vec<String>) -> u8 {
  let is_set = given.first().is_some_and(|one| one == "--set");
  let done = budgets_given(&mut given).and_then(|budgets| {
    let mut given = given.into_iter();
    if is_set {
      given.next();
      run_set(given, &budgets)
    } else {
      run(given, &budgets)
    }
  });
  match done {
    Ok(text) => {
      print!("{text}");
      0
    }
    Err(error) => {
      eprintln!("{error}");
      1
    }
  }
}

/// The report on a whole set.
fn run_set(mut given: impl Iterator<Item = String>, budgets: &Budgets) -> Result<String, String> {
  let (mut files, mut options) = (Vec::new(), set::Options::default());
  let (mut as_json, mut is_anonymous, mut share) = (false, false, None);
  while let Some(one) = given.next() {
    let mut value = || given.next().ok_or(HELP);
    match one.as_str() {
      "--json" => as_json = true,
      "--anonymous" => is_anonymous = true,
      "--share" => share = Some(PathBuf::from(value()?)),
      "--runs" => options.runs = value()?.parse().map_err(|_| HELP)?,
      "--set-aside" => options.set_aside.push(value()?),
      name if name.starts_with('-') => return Err(HELP.to_owned()),
      _ => files.push(one),
    }
  }
  if is_anonymous && !as_json {
    return Err("--anonymous goes with --json. For a file without names give --share FILE.".to_owned());
  }
  // Say so before the long part.
  if let Some(file) = &share {
    can_write(file)?;
  }
  let (modules, texts): (Vec<_>, Vec<_>) = files.into_iter().partition(|name| name.ends_with(".wasm"));
  let [schema, map] = texts.as_slice() else {
    return Err(HELP.to_owned());
  };
  let text = |name: &Path| fs::read_to_string(name).map_err(|error| format!("{}: {error}", name.display()));
  let (mut rules, mut measures) = (Vec::new(), Vec::new());
  for name in modules {
    let bytes = fs::read(&name).map_err(|error| format!("{name}: {error}"))?;
    let beside = Path::new(&name).with_extension("toml");
    if Measures::are_in(&bytes) {
      measures.push(bytes);
    } else {
      let settings = if beside.is_file() {
        text(&beside)?
      } else {
        String::new()
      };
      rules.push(set::Given { bytes, settings });
    }
  }
  if rules.is_empty() {
    return Err(HELP.to_owned());
  }
  options.map.clone_from(map);
  let report = set::look(
    &text(Path::new(schema))?,
    &rules,
    &measures,
    &text(Path::new(map))?,
    budgets,
    options,
  )?
  .json();
  match share {
    Some(file) => write_share(&report, &file, as_json),
    None if is_anonymous => Ok(format!("{:#}\n", set::anonymous(&report))),
    None if as_json => Ok(format!("{report:#}\n")),
    None => Ok(set::text(&report)),
  }
}

/// A file that is there already could be a rule or the map.
fn can_write(file: &Path) -> Result<(), String> {
  if file.symlink_metadata().is_ok() {
    return Err(format!("{} is there already. Give --share a new file.", file.display()));
  }
  let folder = file.parent().filter(|folder| !folder.as_os_str().is_empty());
  if folder.is_some_and(|folder| !folder.is_dir()) {
    return Err(format!("there is no folder for {}", file.display()));
  }
  Ok(())
}

/// Write the report without names, and give back what is in the file now. As
/// JSON that is an object with the text in it, unless the file is JSON itself.
fn write_share(report: &Value, file: &Path, as_json: bool) -> Result<String, String> {
  let report = set::anonymous(report);
  let is_json = file.extension().is_some_and(|end| end.eq_ignore_ascii_case("json"));
  let text = if is_json {
    format!("{report:#}\n")
  } else {
    set::text(&report)
  };
  let error = |error: std::io::Error| format!("{}: {error}", file.display());
  let mut out = fs::File::create_new(file).map_err(error)?;
  out.write_all(text.as_bytes()).map_err(error)?;
  eprintln!(
    "Wrote {}. Read it before you hand it on. Nothing was sent.",
    file.display()
  );
  Ok(if as_json && !is_json {
    format!("{:#}\n", serde_json::json!({"experimental": true, "shared": text}))
  } else {
    text
  })
}

fn run(mut given: impl Iterator<Item = String>, budgets: &Budgets) -> Result<String, String> {
  let (mut files, mut against) = (Vec::new(), Vec::new());
  let (mut source, mut out, mut runs, mut as_json) = (".".to_owned(), None, 5, false);
  while let Some(one) = given.next() {
    let mut next = || given.next().ok_or(HELP);
    match one.as_str() {
      "--json" => as_json = true,
      "--source" => source = next()?,
      "--against" => against.push(next()?),
      "--out" => out = Some(next()?),
      "--runs" => runs = next()?.parse().map_err(|_| HELP)?,
      name if name.starts_with('-') => return Err(HELP.to_owned()),
      _ => files.push(one),
    }
  }
  let is_module = |name: &String| name.ends_with(".wasm");
  let (modules, mut texts): (Vec<_>, Vec<_>) = files.into_iter().partition(is_module);
  if modules.is_empty() || texts.len() < 2 {
    return Err(HELP.to_owned());
  }
  let bytes = |name: &String| fs::read(name).map_err(|error| format!("{name}: {error}"));
  let text = |name: &String| fs::read_to_string(name).map_err(|error| format!("{name}: {error}"));
  let maps = texts.split_off(1);
  let modules = modules.iter().map(bytes).collect::<Result<Vec<_>, _>>()?;
  let (measures, rules): (Vec<_>, Vec<_>) = modules.into_iter().partition(|bytes| Measures::are_in(bytes));
  let (older, reports): (Vec<_>, Vec<_>) = against.into_iter().partition(is_module);
  let older = older.iter().map(bytes).collect::<Result<Vec<_>, _>>()?;
  if older.len() > 1 || !older.is_empty() && rules.len() != 1 {
    return Err("one older module goes with one rule".to_owned());
  }
  let read = |name: &String| {
    let found: Value = serde_json::from_str(&text(name)?).map_err(|error| format!("{name}: {error}"))?;
    Ok((name.clone(), found))
  };
  let reports = reports.iter().map(read).collect::<Result<Vec<_>, String>>()?;

  let older = older.first().map(Vec::as_slice);
  let rules: Vec<_> = rules.iter().map(|bytes| (bytes.as_slice(), older)).collect();
  let mut profile = Profile::new(&text(&texts[0])?, &rules, &measures, runs)?;
  profile.allow(budgets);
  for name in &maps {
    let begin = Instant::now();
    let rows = text(name)?;
    profile.look_at(name, &rows, maps.len(), begin.elapsed())?;
  }
  let (report, flame) = profile.finish(Path::new(&source), &reports);
  let mut shown = String::new();
  if let Some(name) = out {
    for (end, value) in [("json", &report), ("flame.json", &flame)] {
      let name = format!("{name}.{end}");
      fs::write(&name, value.to_string()).map_err(|error| format!("{name}: {error}"))?;
    }
    shown = format!("\nAll of it: {name}.json. As a flame graph: {VIEWER} {name}.flame.json\n");
  }
  Ok(if as_json {
    format!("{report:#}\n")
  } else {
    table(&report) + &shown
  })
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;

  #[test]
  fn a_shared_file_has_no_names_and_replaces_nothing() {
    let folder = std::env::temp_dir().join(format!("lox-share-{}", std::process::id()));
    fs::create_dir(&folder).expect("a new folder");
    let report =
      json!({"format": 2, "map": "quokka.json", "rules": [{"rule": 1, "id": "quokka.near", "stopped": true}]});
    for (name, as_json) in [("set.txt", false), ("set.json", false), ("other.json", true)] {
      let file = folder.join(name);
      can_write(&file).expect("a new file");
      let said = write_share(&report, &file, as_json).expect("a report");
      assert_eq!(fs::read_to_string(&file).expect("the file"), said);
      assert!(!said.contains("quokka") && said.contains('1'), "{said}");
      assert!(can_write(&file).is_err() && write_share(&report, &file, as_json).is_err());
      assert_eq!(fs::read_to_string(&file).expect("the file"), said);
    }
    let file = folder.join("in_json.txt");
    let said: Value = serde_json::from_str(&write_share(&report, &file, true).expect("a report")).expect("JSON");
    assert_eq!(said["shared"], fs::read_to_string(&file).expect("the file"));
    assert!(can_write(&folder.join("nowhere/set.txt")).is_err());
    fs::remove_dir_all(&folder).expect("our own folder");
  }
}
