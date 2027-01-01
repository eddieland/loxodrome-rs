//! The standalone commands: their words, and what they print. Their programs
//! and the Python entry share this.

use std::collections::BTreeMap;
use std::collections::btree_map::Entry;
use std::io;
use std::num::NonZeroUsize;
use std::path::Path;

use serde_json::Value;

use crate::Budgets;
use crate::judging::{Form, Request, Scratch, Spill, judged, text, workers};
use crate::trying::{Coverage, inspect};

const USAGE: &str = "usage: lox-judge [--text] [--record-passes] [--record-skips] [--cost] [--timings] [--packed] [--spill DIR] [--jobs N|auto] [--rule-steps [ID=]N] [--budgets FILE] [--grants N] [--profile FILE] SCHEMA.json MAP.json MODULE.wasm…\n\
    Exit codes in priority order\n  2  usage or setup error\n  3  refused map (fatal JSON report)\n  1  rule set aside\n  4  findings\n  0  no findings\n\
    Trial rules do not affect status. Check problems, gaps, not_in_data and missing_tables even on 0.";

/// `lox-judge` with the words after its name. Writes the report or a
/// diagnostic and returns the exit status: 2 for setup, or else
/// [`Outcome::status`](crate::judging::Outcome::status). The builder of the
/// modules gives the digests of their `sources` and the files that `failed`.
pub fn judge(given: Vec<String>, sources: BTreeMap<String, String>, failed: Vec<Value>) -> u8 {
  if given == ["--help"] || given == ["-h"] {
    println!("{USAGE}");
    return 0;
  }
  // Dropped last, after the report or the error was written.
  let mut scratch = Scratch::default();
  let done = request(given).and_then(|request| {
    let request = Request {
      map_digest: !sources.is_empty(),
      sources,
      failed,
      ..request
    };
    judged(request, &mut scratch)
  });
  let mut outcome = match done {
    Ok(outcome) => outcome,
    Err(error) => {
      eprintln!("{error}");
      return 2;
    }
  };
  if let Err(error) = outcome.write(io::stdout().lock()) {
    assert!(outcome.explains_writing(), "failed printing to stdout: {error}");
    eprintln!("cannot finish report: {error}");
    return 2;
  }
  if let Some(hint) = outcome.hint() {
    eprintln!("{hint}");
  }
  outcome.status()
}

/// Read the words of `lox-judge`, also those that only a builder gives it:
/// `--coverage` and `--human`. The builder puts `--` before paths. Other
/// callers can mix options and files. Reads the files of `--profile` and
/// `--budgets`.
///
/// # Errors
/// The first wrong word, or else what does not go together, or else the usage
/// if a schema or a map is missing.
pub fn request(given: Vec<String>) -> Result<Request, String> {
  let mut asked = Request::default();
  let mut files = Vec::new();
  let mut words = given.into_iter();
  while let Some(word) = words.next() {
    let mut next = || words.next().ok_or_else(|| format!("{word} needs something after it"));
    match word.as_str() {
      "--" => {
        files.extend(words);
        break;
      }
      "--cost" => asked.cost = true,
      "--timings" => asked.timings = true,
      "--packed" => asked.packed = true,
      "--record-skips" => asked.recording.skips = true,
      "--record-passes" => asked.recording.passes = true,
      "--human" => asked.form = Form::Terminal,
      "--text" if asked.form == Form::Terminal => {}
      "--text" => asked.form = Form::Lines,
      "--coverage" => asked.coverage = true,
      "--jobs" => asked.jobs = NonZeroUsize::new(workers(&next()?)?),
      "--spill" => asked.spill = Some(Spill::new(next()?)?),
      "--grants" => {
        let times = next()?;
        let wrong = |_| format!("--grants {times}: write how many times the usual budget a rule may have, from 1");
        asked.grants = Some(times.parse().map_err(wrong)?);
      }
      "--profile" => asked.profile = text(&existing(next()?)?)?,
      "--budgets" => asked.budgets = Some(loxodrome_schema::budgets(&existing(next()?)?)?),
      "--rule-steps" => {
        let value = next()?;
        let (id, n) = match value.rsplit_once('=') {
          Some(("", _)) => return Err("give a rule id before =".into()),
          Some(pair) => pair,
          None => ("", value.as_str()),
        };
        let steps = n.parse().map_err(|_| "--rule-steps needs [ID=]N with N positive")?;
        match asked.rule_steps.entry(id.to_owned()) {
          Entry::Occupied(_) => return Err(format!("repeated --rule-steps for {id:?}")),
          Entry::Vacant(free) => free.insert(steps),
        };
      }
      _ => files.push(word),
    }
  }
  asked.check()?;
  let mut files = files.into_iter();
  let (Some(schema), Some(map)) = (files.next(), files.next()) else {
    return Err(USAGE.into());
  };
  Ok(Request {
    schema,
    map,
    modules: files.collect(),
    ..asked
  })
}

/// Remove the first `--budgets` and its file name, even on failure.
/// An absent option gives an empty map.
///
/// # Errors
/// The argument is missing or fails the file check. Reading the file
/// can also fail as in [`budgets`](../../loxodrome_schema/fn.budgets.html).
pub fn budgets_given(given: &mut Vec<String>) -> Result<Budgets, String> {
  let file = value_given(given, "--budgets")?;
  file.map_or_else(
    || Ok(Budgets::new()),
    |file| loxodrome_schema::budgets(&existing(file)?),
  )
}

pub(crate) fn value_given(given: &mut Vec<String>, option: &str) -> Result<Option<String>, String> {
  let Some(at) = given.iter().position(|one| one == option) else {
    return Ok(None);
  };
  let mut both = given.drain(at..(at + 2).min(given.len())).skip(1);
  let value = both.next();
  value
    .map(Some)
    .ok_or_else(|| format!("{option} needs something after it"))
}

fn existing(file: String) -> Result<String, String> {
  if Path::new(&file).is_file() {
    Ok(file)
  } else {
    Err(format!("there is no file {file}"))
  }
}

/// `lox-try` with the words after its name. Prints the report and returns the
/// exit status. `coverage` adds the branch sides that the examples reach.
pub fn try_rule(mut given: Vec<String>, coverage: Option<Coverage>) -> u8 {
  let before = given.len();
  given.retain(|one| one != "--json");
  let as_json = given.len() < before;
  let Some(told) = inspect(given, coverage, !as_json) else {
    eprintln!("usage: lox-try [--json] [--budgets FILE] SCHEMA.json MAP.json RULE.wasm [MEASURES.wasm…]");
    return 2;
  };
  let status = told.status();
  if as_json {
    println!("{:#}", told.into_report());
  } else {
    print!("{told}");
  }
  status
}

#[cfg(test)]
mod tests {
  use super::*;

  const PARK: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/park");

  fn read(words: &[&str]) -> Result<Request, String> {
    request(words.iter().map(|&word| word.to_owned()).collect())
  }

  /// With a schema and a map behind the words.
  fn asked(words: &[&str]) -> Request {
    read(&[words, &["park.json", "north.json"]].concat()).unwrap_or_else(|why| panic!("{words:?}: {why}"))
  }

  fn refused(words: &[&str]) -> String {
    read(words).err().unwrap_or_else(|| panic!("{words:?} are no error"))
  }

  #[test]
  fn files_alone_leave_every_default() {
    let Request {
      schema,
      layout,
      map,
      packed,
      modules,
      sources,
      failed,
      profile,
      budgets,
      grants,
      rule_steps,
      jobs,
      recording,
      coverage,
      map_digest,
      cost,
      timings,
      form,
      spill,
    } = read(&["park.json", "north.json", "bench.wasm", "swing.wasm"]).unwrap();
    assert_eq!((schema.as_str(), map.as_str()), ("park.json", "north.json"));
    assert_eq!(modules, ["bench.wasm", "swing.wasm"]);
    assert!(layout.is_none() && budgets.is_none() && grants.is_none() && jobs.is_none() && spill.is_none());
    assert!(sources.is_empty() && failed.is_empty() && profile.is_empty() && rule_steps.is_empty());
    assert!(!(packed || recording.passes || recording.skips || coverage || map_digest || cost || timings));
    assert_eq!(form, Form::Json);
  }

  #[test]
  fn each_switch_sets_its_own_field() {
    let switches = |one: &Request| {
      let Request { recording, .. } = one;
      [
        one.cost,
        one.timings,
        one.packed,
        recording.skips,
        recording.passes,
        one.coverage,
      ]
    };
    let words = [
      "--cost",
      "--timings",
      "--packed",
      "--record-skips",
      "--record-passes",
      "--coverage",
    ];
    for (at, word) in words.iter().enumerate() {
      let mut only = [false; 6];
      only[at] = true;
      assert_eq!(switches(&asked(&[word])), only, "{word}");
    }
    assert_eq!(switches(&asked(&words)), [true; 6]);
  }

  #[test]
  fn a_terminal_gets_its_lines_in_any_order() {
    for (words, form) in [
      (&["--text"][..], Form::Lines),
      (&["--human"], Form::Terminal),
      (&["--text", "--human"], Form::Terminal),
      (&["--human", "--text"], Form::Terminal),
    ] {
      assert_eq!(asked(words).form, form, "{words:?}");
    }
  }

  #[test]
  fn each_option_takes_its_value() {
    assert_eq!(asked(&["--jobs", "3"]).jobs.unwrap().get(), 3);
    assert!(asked(&["--jobs", "auto"]).jobs.is_some());
    assert_eq!(asked(&["--grants", "5"]).grants.unwrap().get(), 5);
    assert_eq!(asked(&["--spill", PARK]).spill.unwrap().dir, Path::new(PARK));
    let steps = asked(&["--rule-steps", "900", "--rule-steps", "a=b=7"]).rule_steps;
    let steps: Vec<_> = steps.iter().map(|(id, steps)| (id.as_str(), steps.get())).collect();
    assert_eq!(steps, [("", 900), ("a=b", 7)]);
    let file = format!("{PARK}/budgets.toml");
    assert_eq!(
      asked(&["--budgets", &file]).budgets,
      loxodrome_schema::budgets(&file).ok()
    );
    assert_eq!(
      asked(&["--profile", &file]).profile,
      std::fs::read_to_string(&file).unwrap()
    );
  }

  #[test]
  fn options_stand_among_the_files_and_none_behind_the_dashes() {
    let one = read(&["park.json", "--jobs", "2", "north.json", "--cost", "--", "--text", "--"]).unwrap();
    assert_eq!((one.schema.as_str(), one.map.as_str()), ("park.json", "north.json"));
    assert_eq!(one.modules, ["--text", "--"]);
    assert!(one.cost && one.form == Form::Json && one.jobs.is_some());
    assert_eq!(read(&["a", "b", "--strange"]).unwrap().modules, ["--strange"]);
  }

  #[test]
  fn each_refusal_has_its_sentence() {
    for option in [
      "--jobs",
      "--spill",
      "--grants",
      "--profile",
      "--budgets",
      "--rule-steps",
    ] {
      assert_eq!(refused(&[option]), format!("{option} needs something after it"));
    }
    for jobs in ["0", "-1", "two", ""] {
      assert_eq!(refused(&["--jobs", jobs]), "--jobs needs a positive integer or auto");
    }
    for times in ["0", "-1", "4294967296", "two"] {
      let why = format!("--grants {times}: write how many times the usual budget a rule may have, from 1");
      assert_eq!(refused(&["--grants", times]), why);
    }
    for steps in ["0", "post.near=0", "post.near=", "many"] {
      assert_eq!(
        refused(&["--rule-steps", steps]),
        "--rule-steps needs [ID=]N with N positive"
      );
    }
    assert_eq!(refused(&["--rule-steps", "=5"]), "give a rule id before =");
    let twice = ["--rule-steps", "post.near=5", "--rule-steps", "post.near=5"];
    assert_eq!(refused(&twice), "repeated --rule-steps for \"post.near\"");
    assert_eq!(
      refused(&["--rule-steps", "5", "--rule-steps", "6"]),
      "repeated --rule-steps for \"\""
    );
    // A folder is no file, and a file is no folder.
    for option in ["--profile", "--budgets"] {
      assert_eq!(refused(&[option, PARK]), format!("there is no file {PARK}"));
    }
    let file = format!("{PARK}/schema.toml");
    assert_eq!(
      refused(&["--spill", &file]),
      format!("--spill needs a directory: {file}")
    );
    assert!(refused(&["--budgets", &file]).starts_with(&format!("{file}: ")));
    assert!(refused(&[]).starts_with("usage: lox-judge ") && refused(&["park.json"]) == refused(&[]));
  }

  #[test]
  fn budgets_leave_the_other_words() {
    let taken = |words: &[&str]| {
      let mut words: Vec<_> = words.iter().map(|&word| word.to_owned()).collect();
      (budgets_given(&mut words), words)
    };
    let file = format!("{PARK}/budgets.toml");
    assert_eq!(taken(&["a", "b"]), (Ok(Budgets::new()), vec!["a".into(), "b".into()]));
    let all = loxodrome_schema::budgets(&file);
    assert_eq!(
      taken(&["a", "--budgets", &file, "b"]),
      (all, vec!["a".into(), "b".into()])
    );
    let why = "--budgets needs something after it".to_owned();
    assert_eq!(taken(&["a", "--budgets"]), (Err(why), vec!["a".into()]));
    let why = format!("there is no file {PARK}");
    assert_eq!(taken(&["--budgets", PARK, "b"]), (Err(why), vec!["b".into()]));
  }

  #[test]
  fn the_first_wrong_word_is_named() {
    assert!(refused(&["--jobs", "0", "--grants", "0"]).starts_with("--jobs"));
    assert!(refused(&["--grants", "0", "--jobs", "0"]).starts_with("--grants"));
    // Then what does not go together, and the files that are missing last.
    for form in ["--text", "--human"] {
      assert!(refused(&[form, "--spill", PARK, "--jobs", "0"]).starts_with("--jobs"));
      assert_eq!(refused(&["--spill", PARK, form]), "--spill needs JSON output");
    }
  }
}
