//! `replay`: judge a kept run again with its own rules and map.

use std::fs::File;
use std::io;
use std::path::Path;

use clap::ArgMatches;
use loxodrome_host::judging::workers;
use loxodrome_host::keep::{Run, open_file};

use crate::envelope::Answer;
use crate::folder::whole;
use crate::format::{Format, Mode};
use crate::outcome::{Done, Failure, print_or};
use crate::outside::Outside;
use crate::spelling::{path, shell};

pub fn run(given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  if given.contains_id("spill") {
    return Err(
      "Replay compares the whole report in memory. Omit --spill."
        .to_owned()
        .into(),
    );
  }
  if given.get_flag("packed") {
    let why = "Replay uses the saved map. Use --packed with lox judge --keep, then replay the run.";
    return Err(why.to_owned().into());
  }
  let file = path(given.get_one::<String>("file").expect("clap requires a file"));
  let run = open(&file)?;
  let jobs = workers(given.get_one::<String>("jobs").map_or("1", String::as_str))?;
  let (same, line) = run.compare(&run.replay_with(jobs)?);
  let status = u8::from(!same);
  if format.mode == Mode::Json {
    let data = [("same".to_owned(), same.into()), ("comparison".to_owned(), line.into())];
    return Ok(Done::Answer(Box::new(Answer {
      status,
      data: data.into_iter().collect(),
      next: same.then(|| shell(&["lox", "report", &file])),
      ..Answer::default()
    })));
  }
  print_or(format, outside, line + "\n", |_| unreachable!("JSON is handled above"))?;
  Ok(Done::Printed(status))
}

/// The kept run that `report` or `explain` was given in place of a folder.
pub fn is_named(use_: &str, report: Option<&str>) -> Option<String> {
  let whole = Path::new(use_);
  let is_run = |file: &Path| file.extension().is_some_and(|ending| ending == "lox");
  let in_rules = whole.parent().is_some_and(|folder| folder.ends_with("rules"));
  if let Some(report) = report.filter(|file| is_run(Path::new(file))) {
    return Some(report.to_owned());
  }
  // With a saved report as well, that is what gets opened and refused.
  let file = whole.is_file() && (!in_rules || is_run(whole));
  file.then(|| report.unwrap_or(use_).to_owned())
}

/// Open a run to look into. It already has its rules, map and profile.
pub fn alone(file: &str, alone: bool, out: Option<&str>) -> Result<Run, Failure> {
  if !alone {
    let why = "Give the kept run alone. It already contains the rules, map and profile.";
    return Err(why.to_owned().into());
  }
  if out.is_some_and(|out| whole(out) == whole(file)) {
    return Err("Choose an output file separate from the kept run.".to_owned().into());
  }
  open(file)
}

/// Open a kept run. A missing file is said as Python says it.
fn open(file: &str) -> Result<Run, Failure> {
  let opened = File::open(file).and_then(|open| {
    // Linux opens a folder and refuses only to read it.
    let is_folder = open.metadata()?.is_dir();
    if is_folder {
      Err(io::Error::from_raw_os_error(21))
    } else {
      Ok(())
    }
  });
  opened.map_err(|error| Failure::file(&error, file))?;
  Ok(open_file(file)?)
}
