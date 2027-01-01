//! `replay`: judge a kept run again with its own rules and map.

use std::fs::File;
use std::io;

use clap::ArgMatches;
use loxodrome_host::judging::workers;
use loxodrome_host::keep::{Run, open_file};

use crate::envelope::Answer;
use crate::format::{Format, Mode};
use crate::spelling::{file_error, path, shell};
use crate::{Done, Failure, print_or};

pub fn run(given: &ArgMatches, format: &Format) -> Result<Done, Failure> {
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
  print_or(format, line + "\n", |_| unreachable!("JSON is handled above"))?;
  Ok(Done::Printed(status))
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
  opened.map_err(|error| Failure::Refused {
    message: file_error(&error, file),
    file: Some(file.to_owned()),
  })?;
  Ok(open_file(file)?)
}
