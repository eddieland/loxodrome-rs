//! `judge`: pass a folder of compiled rules to the host.

use std::env::temp_dir;
use std::fs::{self, File};
use std::io::{self, Write};
use std::num::NonZeroUsize;
use std::path::{Path, PathBuf};

use clap::ArgMatches;
use loxodrome_host::Recording;
use loxodrome_host::judging::{Form, Request, Spill, outcome, spill_summary, workers};
use loxodrome_host::keep::{Build, Input, Run, new_file, save_file};
use serde_json::{Map, Value};

use crate::envelope::Answer;
use crate::folder::{Folder, join};
use crate::format::{Format, Mode};
use crate::outcome::{Done, Failure};
use crate::outside::{Env, Outside};
use crate::schemas::beside;
use crate::spelling::{path, shell};

/// Files and switches of one call, checked in the order of the Python command.
struct Call {
  folder: Folder,
  map: String,
  budgets: Option<String>,
  profile: Option<String>,
  jobs: String,
  packed: bool,
  recording: Recording,
  form: Form,
  text: bool,
  structured: bool,
  /// Rules set aside before the host sees them.
  aside: Vec<Value>,
}

pub fn run(given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  let word = |name: &str| given.get_one::<String>(name).map(String::as_str);
  let (keep, spill) = (word("keep").map(path), word("spill").map(path));
  if keep.is_some() && spill.is_some() {
    return Err(
      "--keep needs the whole report in memory. Omit --spill to save a run."
        .to_owned()
        .into(),
    );
  }
  let use_ = path(word("folder").unwrap_or("."));
  let folder = Folder::open(&use_)?;
  let map = folder.map(word("map"))?;
  let profile = word("profile").map(path);
  if let Some(profile) = profile.as_ref().filter(|file| !Path::new(file).is_file()) {
    return Err(format!("there is no profile {profile}").into());
  }
  let budgets = Some(join(&folder.path, "budgets.toml")).filter(|file| Path::new(file).is_file());
  if let Some(file) = &budgets {
    loxodrome_schema::budgets(file)?;
  }
  let aside = folder.set_aside(outside);
  if keep.is_some() && !aside.is_empty() {
    let why = "Cannot keep an incomplete build. Correct the sources above first.";
    return Err(why.to_owned().into());
  }
  let structured = format.mode == Mode::Json;
  let text = format.mode == Mode::Text || given.get_flag("text");
  let recording = Recording {
    passes: given.get_flag("record-passes"),
    skips: given.get_flag("record-skips"),
  };
  let form = if structured || format.is_local() || given.get_flag("json") {
    Form::Json
  } else if text {
    Form::Terminal
  } else if recording.passes || recording.skips {
    Form::Json
  } else {
    Form::Lines
  };
  let call = Call {
    aside,
    map,
    budgets,
    profile,
    jobs: word("jobs").unwrap_or("1").to_owned(),
    packed: given.get_flag("packed"),
    recording,
    form,
    text,
    structured,
    folder,
  };
  let done = match &keep {
    Some(file) => call.keep(file, outside)?,
    None => call.judge(spill.as_deref(), outside)?,
  };
  let Done::Answer(mut answer) = done else {
    return Ok(done);
  };
  answer.map = word("map").map(path);
  if matches!(answer.status, 0 | 4) {
    let first = |list: &Value| list[0]["key"].as_str().map(str::to_owned);
    let data = |name: &str| answer.data.get(name).unwrap_or(&Value::Null);
    let key = first(data("findings"))
      .or_else(|| first(data("gaps")))
      .or_else(|| first(&data("tried")["findings"]));
    answer.next = Some(match (key, &keep) {
      (Some(key), Some(run)) => shell(&["lox", "explain", &key, run]),
      (Some(key), None) if !call.packed => {
        let mut words = vec!["lox".to_owned(), "explain".to_owned(), key, use_];
        for (option, file) in [("--map", &answer.map), ("--profile", &call.profile)] {
          match file {
            Some(file) if file.starts_with('-') => words.push(format!("{option}={file}")),
            Some(file) => words.extend([option.to_owned(), file.clone()]),
            None => {}
          }
        }
        shell(&words.iter().map(String::as_str).collect::<Vec<_>>())
      }
      _ => "lox help explain".to_owned(),
    });
  }
  Ok(Done::Answer(answer))
}

impl Call {
  fn request(&self, spill: Option<&str>) -> Result<Request, String> {
    Ok(Request {
      // Of several mistakes the first one here is named.
      budgets: self.budgets.as_deref().map(loxodrome_schema::budgets).transpose()?,
      profile: profile_text(self.profile.as_deref())?,
      jobs: NonZeroUsize::new(workers(&self.jobs)?),
      spill: spill.map(|folder| Spill::new(folder.to_owned())).transpose()?,
      schema: self.folder.schema.clone(),
      layout: Some(self.folder.layout.clone()),
      map: self.map.clone(),
      packed: self.packed,
      modules: self.folder.left(&self.aside).cloned().collect(),
      failed: self.aside.clone(),
      recording: self.recording,
      coverage: self.structured || self.text,
      // As from lox, which takes the digest along with those of the sources.
      map_digest: self.folder.rules().len() > self.aside.len(),
      form: self.form,
      ..Request::default()
    })
  }

  fn judge(&self, spill: Option<&str>, outside: &mut Outside) -> Result<Done, Failure> {
    let mut said = self.request(spill).and_then(outcome).map_err(Failure::Host)?;
    let (status, hint) = (said.status(), said.hint());
    let mut spilled = None;
    let data = if !self.structured {
      let explains = said.explains_writing();
      let unfinished = |error: io::Error| {
        if explains {
          Failure::Host(format!("cannot finish report: {error}"))
        } else {
          Failure::Output(error)
        }
      };
      let mut out = io::BufWriter::new(&mut *outside.stdout);
      said.write(&mut out).and_then(|()| out.flush()).map_err(unfinished)?;
      None
    } else if spill.is_some() {
      // Check the entire document before publishing a single byte.
      let (file, summary) = on_disk(outside.env, |file| said.write(io::BufWriter::new(file)))?;
      spilled = Some(file);
      Some(summary)
    } else {
      Some(said.into_report())
    };
    if let Some(hint) = hint {
      outside.warn(format_args!("{hint}\n"));
    }
    Ok(match data {
      None => Done::Printed(status),
      Some(data) => Done::Answer(Box::new(Answer {
        status,
        data: fields(data),
        spilled,
        ..Answer::default()
      })),
    })
  }

  /// Judge and save the very same bytes.
  fn keep(&self, file: &str, outside: &mut Outside) -> Result<Done, Failure> {
    let given = [Some(&self.map), self.profile.as_ref()];
    self.folder.separate(file, &given, "kept run")?;
    let read = |name: &str| fs::read_to_string(name).map_err(|error| Failure::file(&error, name));
    let maybe = |name: Option<&String>| name.map_or(Ok(String::new()), |name| read(name));
    let mut modules: Vec<Build> = Vec::new();
    for name in &self.folder.modules {
      let bytes = fs::read(name).map_err(|error| Failure::file(&error, name))?;
      let beside = Some(beside(name, "toml")).filter(|file| Path::new(file).is_file());
      modules.push((name.clone(), bytes, None, maybe(beside.as_ref())?));
    }
    let (profile, budgets) = (maybe(self.profile.as_ref())?, maybe(self.budgets.as_ref())?);
    let jobs = workers(&self.jobs)?;
    let rows = if self.packed { String::new() } else { read(&self.map)? };
    let input = if self.packed {
      Input::Packed(Path::new(&self.map))
    } else {
      Input::Rows(&rows)
    };
    let layout = self.folder.layout.clone();
    let run = Run::capture_with(layout, input, profile, budgets, self.recording, modules, jobs)?;
    save_file(file, &run)?;
    let (status, output) = run.output(self.form != Form::Json);
    if self.structured {
      let mut data = fields(run.report);
      if !run.unmeasured.is_empty() {
        data.insert("unmeasured".into(), run.unmeasured.into());
      }
      return Ok(Done::Answer(Box::new(Answer {
        status,
        data,
        ..Answer::default()
      })));
    }
    if self.text && status == 3 {
      let why = run.report["problems"][0]["text"].as_str().unwrap_or_default();
      outside.warn(format_args!("{}: {why}\n", self.map));
      return Ok(Done::Printed(status));
    }
    let out = &mut *outside.stdout;
    if self.text {
      for name in &run.unmeasured {
        writeln!(
          out,
          "{name}: No measurements on this map. Check subjects, switches and empty returns."
        )?;
      }
    }
    out.write_all(output.as_bytes())?;
    if self.text
      && let Some(key) = run.report["findings"][0]["key"].as_str()
    {
      writeln!(out, "Next: {}", shell(&["lox", "explain", key, file]))?;
    }
    Ok(Done::Printed(status))
  }
}

/// The text of a profile, which is empty without one.
pub fn profile_text(file: Option<&str>) -> Result<String, String> {
  let read = |file| fs::read_to_string(file).map_err(|error| format!("{file}: {error}"));
  file.map_or(Ok(String::new()), read)
}

fn fields(report: Value) -> Map<String, Value> {
  match report {
    Value::Object(fields) => fields,
    _ => Map::new(),
  }
}

/// Write a report to a file that has no name when this returns, and read back
/// what the envelope needs of it.
fn on_disk(env: Env, write: impl FnOnce(&File) -> io::Result<()>) -> Result<(File, Value), Failure> {
  let (name, file) = scratch(env)?;
  let summary = write(&file)
    .map_err(|error| format!("cannot finish report: {error}"))
    .and_then(|()| spill_summary(&name.to_string_lossy()));
  let _ = fs::remove_file(&name);
  Ok((file, summary.map_err(Failure::Host)?))
}

/// A new file in the first folder that takes one, tried in the order of Python.
fn scratch(env: Env) -> Result<(PathBuf, File), String> {
  let named = ["TMPDIR", "TEMP", "TMP"].into_iter().filter_map(env);
  let named = named.filter(|name| !name.is_empty()).map(PathBuf::from);
  let usual = [
    temp_dir(),
    "/tmp".into(),
    "/var/tmp".into(),
    "/usr/tmp".into(),
    ".".into(),
  ];
  let mut why = None;
  for folder in named.chain(usual) {
    match new_file(&folder) {
      Ok(found) => return Ok(found),
      Err(error) => why = why.or(Some(format!("{}: {error}", folder.display()))),
    }
  }
  Err(why.unwrap_or_default())
}
