//! `lox-profile`: says where rules spend their time on a map.

use std::fs;
use std::io::Write;
use std::path::Path;
use std::time::Instant;

use loxodrome_host::command::budgets_given;
use loxodrome_host::{Budgets, Measures};
use serde_json::{Value, json};

use crate::set::Failed;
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

lox-profile --set [--json [--anonymous]] [--share FILE] [--key FILE] SCHEMA.json MODULE.wasm… MAP.json
            [--runs N] [--set-aside FILE]… [--budgets FILE]

EXPERIMENTAL. What the rules of a whole set ask twice on one map, and how much time that and other parts take. The
report has the names of rules, files, kinds and fields. Settings in a .toml beside a module hold.

--share      write a new FILE for somebody else, always without names, and print what is in it. JSON if it ends in
             .json, or else text. Nothing is sent anywhere
--anonymous  leave the names out of --json
--key        write another new FILE for yourself that says which rule has which number there
--runs       how often the set is judged without counters, 9 if nothing is said
--set-aside  a rule of the set that did not build
";

/// Pass arguments after `lox-profile`. Prints a table or JSON and
/// returns zero on success. With `--out` also writes report and flame
/// graph files. An input or setup failure prints a diagnostic and returns 1.
pub fn command(mut given: Vec<String>) -> u8 {
  let is_set = given.first().is_some_and(|one| one == "--set");
  // What went wrong has names too, so whoever wants none gets the step alone.
  let nameless = given
    .iter()
    .find(|one| is_set && ["--share", "--anonymous"].contains(&one.as_str()));
  let nameless = nameless.cloned();
  let done = budgets_given(&mut given).map_err(Failed::from).and_then(|budgets| {
    if is_set {
      run_set(given.into_iter().skip(1), &budgets)
    } else {
      run(given.into_iter(), &budgets).map_err(Failed::from)
    }
  });
  match (done, nameless) {
    (Ok(text), _) => {
      print!("{text}");
      return 0;
    }
    (Err(failed), Some(flag)) => eprintln!(
      "lox-profile: {}. To see why, run the same command without {flag}.",
      failed.step
    ),
    (Err(failed), None) => eprintln!("lox-profile: {}", failed.why),
  }
  1
}

/// The report on a whole set.
fn run_set(mut given: impl Iterator<Item = String>, budgets: &Budgets) -> Result<String, Failed> {
  let (mut files, mut options) = (Vec::new(), set::Options::default());
  let (mut as_json, mut anonymous) = (false, false);
  let (mut share, mut key) = (None, None);
  while let Some(one) = given.next() {
    let mut value = || given.next().ok_or(HELP);
    match one.as_str() {
      "--json" => as_json = true,
      "--anonymous" => anonymous = true,
      "--share" => share = Some(value()?),
      "--key" => key = Some(value()?),
      "--runs" => options.runs = value()?.parse().map_err(|_| HELP)?,
      "--set-aside" => options.set_aside.push(value()?),
      name if name.starts_with('-') => return Err(HELP.into()),
      _ => files.push(one),
    }
  }
  let (modules, texts): (Vec<_>, Vec<_>) = files.into_iter().partition(|name| name.ends_with(".wasm"));
  let [schema, map] = texts.as_slice() else {
    return Err(HELP.into());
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
    return Err(HELP.into());
  }
  // Before a long run, and not after it.
  for file in share.iter().chain(&key) {
    can_write(Path::new(file))?;
  }
  let absolute = |file: &String| std::path::absolute(file).ok();
  if share.is_some() && share.as_ref().and_then(absolute) == key.as_ref().and_then(absolute) {
    return Err(Failed {
      step: "--share and --key give the same file",
      why: "--share and --key give the same file".to_owned(),
    });
  }
  options.map.clone_from(map);
  let schema = text(Path::new(schema))?;
  // It is also refused if it is no text.
  let rows = text(Path::new(map)).map_err(set::map_refused)?;
  let named = set::look(&schema, &rules, &measures, &rows, budgets, options)?.json();
  let keys = set::key(&named);
  let report = if anonymous || share.is_some() {
    set::anonymous(&named)
  } else {
    named
  };
  let shown = |as_json| {
    if as_json {
      format!("{report:#}\n")
    } else {
      set::text(&report)
    }
  };
  let out = if let Some(file) = share {
    let is_json = file.ends_with(".json");
    let text = shown(is_json);
    write_new(&file, &text)?;
    eprintln!("Wrote the file. Read it before you hand it on. Nothing was sent.");
    if as_json && !is_json {
      format!("{:#}\n", json!({"experimental": true, "shared": text}))
    } else {
      text
    }
  } else {
    shown(as_json)
  };
  // Last, so that the names never get to where the other file belongs.
  if let Some(file) = key {
    write_new(&file, &keys)?;
  }
  Ok(out)
}

fn not_written(why: String) -> Failed {
  Failed {
    step: "The new file could not be written, since it is there already or its folder is not",
    why,
  }
}

/// A file that is there already could be a rule or the map, so it stays.
fn can_write(file: &Path) -> Result<(), Failed> {
  let folder = file.parent().filter(|folder| !folder.as_os_str().is_empty());
  if file.exists() {
    Err(not_written(format!("{} is there already", file.display())))
  } else if folder.is_some_and(|folder| !folder.is_dir()) {
    Err(not_written(format!("{} is in no folder", file.display())))
  } else {
    Ok(())
  }
}

fn write_new(file: &str, text: &str) -> Result<(), Failed> {
  fs::File::create_new(file)
    .and_then(|mut out| out.write_all(text.as_bytes()))
    .map_err(|error| not_written(format!("{file}: {error}")))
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
  use super::*;

  #[test]
  fn a_file_that_is_there_stays() {
    let file = std::env::temp_dir().join(format!("lox-share-{}", std::process::id()));
    let name = file.to_str().expect("a plain name");
    write_new(name, "one").expect("a new file");
    assert!(can_write(&file).is_err());
    assert!(write_new(name, "another").is_err());
    assert_eq!(fs::read_to_string(&file).expect("the file"), "one");
    fs::remove_file(&file).expect("our own file");
  }
}
