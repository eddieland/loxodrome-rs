//! `lox-rs`: the commands of `lox` that need no Python, on compiled rules.
//!
//! Stdout has the result and stderr the rest. A result, a diagnostic and an
//! exit code are the same bytes as from the Python `lox`. The page
//! `docs/rust-command.md` has every difference and its reason.

mod arguments;
mod brand;
mod commands;
mod complete;
mod envelope;
mod explain;
mod files;
mod find;
mod folder;
mod format;
mod judge;
mod python;
mod replay;
mod report;
mod rows;
mod schema_change;
mod schemas;
mod spelling;

use std::io::{self, IsTerminal, Write};
use std::process::ExitCode;

use clap::ArgMatches;
use clap::error::{ContextKind, ContextValue, ErrorKind};
use serde_json::{Map, Value};

use crate::arguments::{Wrong, is_for_help};
use crate::envelope::{Answer, problem};
use crate::format::{Format, Mode};

// For LOX_PAGING=always.
#[global_allocator]
static MEMORY: loxodrome_host::judging::paged::Paged = loxodrome_host::judging::paged::Paged;

/// The version of the package that this tree builds.
fn version() -> &'static str {
  include_str!("../../python/Cargo.toml")
    .lines()
    .find_map(|line| line.strip_prefix("version = \"")?.strip_suffix('"'))
    .expect("a version in python/Cargo.toml")
}

/// Why a command has no result.
enum Failure {
  /// Bad input. The text goes to stderr after `lox: `.
  Refused { message: String, file: Option<String> },
  /// The Python `lox` can do this. The text is for a machine without it.
  Source(String),
  /// The host already has words for it, as the Python command prints them.
  Host(String),
  /// Nobody reads the output any more, or it cannot be written.
  Output(io::Error),
}

impl From<String> for Failure {
  fn from(message: String) -> Self {
    Self::Refused { message, file: None }
  }
}

impl Failure {
  fn source(file: &str, folder: &str) -> Self {
    let folder = spelling::shell(&[folder]);
    Self::Source(format!(
      "{file}: lox-rs alone reads compiled rules. Compile them with lox compile {folder} --out DIR."
    ))
  }

  /// A file that cannot be read or written, in the words of Python.
  fn file(error: &io::Error, file: &str) -> Self {
    Self::Refused {
      message: spelling::file_error(error, file),
      file: Some(file.to_owned()),
    }
  }
}

impl From<io::Error> for Failure {
  fn from(error: io::Error) -> Self {
    Self::Output(error)
  }
}

/// What a command did with its result.
enum Done {
  Printed(u8),
  /// For the envelope of `--json`.
  Answer(Box<Answer>),
  /// The result is in a file. Only the envelope says more.
  Written(Box<Answer>),
}

fn main() -> ExitCode {
  let mut args = Vec::new();
  for word in std::env::args_os().skip(1) {
    match word.into_string() {
      Ok(word) => args.push(word),
      Err(word) => {
        eprintln!("lox: {} is not UTF-8.", word.display());
        return ExitCode::from(2);
      }
    }
  }
  if let Some((complete::COMMAND, words)) = args.split_first().map(|(first, rest)| (first.as_str(), rest)) {
    // Whatever went wrong would only disturb the line that somebody types.
    let _ = complete::run(words);
    return ExitCode::SUCCESS;
  }
  let format = Format::choose(&args, io::stdout().is_terminal(), |name| std::env::var(name).ok());
  let status = run(format.strip(args), &format).unwrap_or_else(|error| {
    // A closed pipe is the reader's choice and needs no message.
    if error.kind() != io::ErrorKind::BrokenPipe {
      eprintln!("lox: {error}");
    }
    1
  });
  ExitCode::from(status)
}

fn run(mut args: Vec<String>, format: &Format) -> io::Result<u8> {
  let plain = format.mode == Mode::Plain;
  if !plain
    && matches!(
      args.first().map(String::as_str),
      Some("-h" | "--h" | "--he" | "--hel" | "--help")
    )
  {
    args[0] = "help".into();
  }
  let guide = args.first().is_some_and(|word| word == "help");
  if guide {
    args.remove(0);
  }
  if let Some(first) = args.first_mut()
    && matches!(first.as_str(), "--h" | "--he" | "--hel")
  {
    *first = "--help".into();
  }
  if args.is_empty() && (guide || !plain || io::stdout().is_terminal()) {
    return help("lox", format, &commands::root(true).render_help().to_string());
  }
  if !guide && matches!(args.as_slice(), [one] if one == "--version" || one == "-V") {
    if format.mode == Mode::Json {
      Answer::default().print("version", None)?;
    } else {
      writeln!(io::stdout(), "lox-rs {}", version())?;
    }
    return Ok(0);
  }
  let name = args.first().cloned().unwrap_or_else(|| "lox".into());
  if commands::NAMES.contains(&name.as_str()) && !commands::is_here(&name) {
    if !guide && name == "profile" && folder_to_profile(&args[1..]).is_some_and(folder::is_compiled) {
      // The Python lox would not help. No name is in here, since --share and
      // --anonymous promise that.
      let why = "lox profile takes rules in Python, and this folder has only compiled ones.";
      return refuse(&name, format, why, None);
    }
    return hand_over(&name, format, &format!("{name} needs the Python lox."));
  }
  let mut root = commands::root(!plain);
  root.build();
  if guide {
    if matches!(name.as_str(), "-h" | "--help") {
      return help("lox", format, &root.render_help().to_string());
    }
    return match root.find_subcommand_mut(&name) {
      Some(command) if name != "help" => {
        let text = command.render_help().to_string();
        help(&name, format, &text)
      }
      _ => refuse(&name, format, &format!("Unknown command {name}"), None),
    };
  }
  // Scripts get the usage of 0.1.0, a person or a machine one line.
  let bare = plain && !io::stdout().is_terminal();
  match is_for_help(&root, &args, !bare || name == "completion") {
    Ok(false) => {}
    Ok(true) => {
      args.truncate(usize::from(!name.starts_with('-')));
      args.push("--help".into());
    }
    Err(Wrong::Clap(error)) if bare => {
      eprint!("{error}");
      return Ok(2);
    }
    Err(Wrong::Clap(error)) => return refuse(&name, format, &in_one_line(&error), None),
    Err(Wrong::Other(why)) => return refuse(&name, format, &why, None),
  }
  let given = match root.try_get_matches_from(std::iter::once("lox-rs".into()).chain(args)) {
    Ok(given) => given,
    Err(error) if matches!(error.kind(), ErrorKind::DisplayHelp) => {
      if plain {
        write!(io::stdout(), "{error}")?;
        return Ok(0);
      }
      return help(&name, format, &error.to_string());
    }
    Err(error) if bare => {
      eprint!("{error}");
      return Ok(2);
    }
    Err(error) => return refuse(&name, format, &in_one_line(&error), None),
  };
  let (name, given) = given.subcommand().expect("clap requires a command");
  match dispatch(name, given, format) {
    Ok(Done::Printed(status)) => Ok(status),
    Ok(Done::Written(answer)) if format.mode != Mode::Json => Ok(answer.status),
    Ok(Done::Answer(mut answer) | Done::Written(mut answer)) => {
      let page = page(name, given, format).unwrap_or_default();
      answer.print(name, page)?;
      Ok(answer.status)
    }
    Err(Failure::Refused { message, file }) => refuse(name, format, &message, file),
    Err(Failure::Source(message)) => hand_over(name, format, &message),
    Err(Failure::Host(text)) => {
      eprintln!("{text}");
      if format.mode == Mode::Json {
        let mut answer = Answer {
          status: 2,
          issues: envelope::diagnosed(&text),
          ..Answer::default()
        };
        answer.print(name, page(name, given, format).unwrap_or_default())?;
      }
      Ok(2)
    }
    Err(Failure::Output(error)) => Err(error),
  }
}

/// The rule or folder among the words of `profile`, whose options only Python
/// knows in full. None if they ask for help.
fn folder_to_profile(words: &[String]) -> Option<&str> {
  let (mut words, mut found) = (words.iter().map(String::as_str), None);
  while let Some(word) = words.next() {
    let is_short_for = |flag: &&str| word.len() > 2 && flag.starts_with(word);
    if word == "--" {
      return found.or_else(|| words.next());
    } else if word == "-h" || is_short_for(&"--help") {
      return None;
    } else if !word.starts_with('-') {
      found = found.or(Some(word));
    } else if !word.contains('=') && !["--json", "--text", "--anonymous"].iter().any(is_short_for) {
      words.next();
    }
  }
  found
}

fn dispatch(name: &str, given: &ArgMatches, format: &Format) -> Result<Done, Failure> {
  if name == "completion" {
    let shell = given.get_one::<String>("shell").expect("clap requires a shell");
    let script = complete::script(shell)?;
    return print_or(format, script, |script| {
      [
        ("shell".to_owned(), shell.as_str().into()),
        ("script".to_owned(), script.into()),
      ]
      .into_iter()
      .collect()
    });
  }
  page(name, given, format)?;
  if matches!(name, "judge" | "explain") && given.get_flag("make") {
    let why = "--make builds the sources in a checkout, which needs the Python lox.";
    return Err(Failure::Source(why.to_owned()));
  }
  match name {
    "judge" => judge::run(given, format),
    "replay" => replay::run(given, format),
    "explain" => explain::run(given, format),
    "find" => find::run(given, format),
    "report" => report::run(given),
    "schema-change" => schema_change::run(given, format),
    _ => rows::run(name, given, format),
  }
}

/// Text on stdout as it is, or as fields of the envelope.
fn print_or(format: &Format, text: String, data: impl FnOnce(String) -> Map<String, Value>) -> Result<Done, Failure> {
  if format.mode == Mode::Json {
    return Ok(Done::Answer(Box::new(Answer {
      data: data(text),
      ..Answer::default()
    })));
  }
  print(&text)?;
  Ok(Done::Printed(0))
}

fn print(text: &str) -> io::Result<()> {
  io::stdout().write_all(text.as_bytes())
}

/// The slice of each list that the envelope gives, or everything.
fn page(name: &str, given: &ArgMatches, format: &Format) -> Result<Option<(usize, usize)>, String> {
  if !commands::PAGED.contains(&name) || format.mode == Mode::Plain {
    return Ok(None);
  }
  let offset = given.get_one::<i64>("offset").copied().unwrap_or_default();
  let limit = given.get_one::<i64>("limit").copied();
  let (full, spill) = (given.get_flag("full"), name == "judge" && given.contains_id("spill"));
  let limit = match (usize::try_from(offset), limit.map(usize::try_from)) {
    (Ok(_), None) => None,
    (Ok(_), Some(Ok(limit))) if limit > 0 => Some(limit),
    _ => return Err("Use a positive --limit and a nonnegative --offset.".into()),
  };
  if full && offset > 0 {
    return Err("Omit --offset to request the full result.".into());
  }
  let paging = full || offset > 0 || limit.is_some();
  if paging && format.mode == Mode::Text {
    return Err("Use --json for paging.".into());
  }
  let limit = if paging {
    limit.or((!full).then_some(10))
  } else {
    (format.is_automatic() && !spill).then_some(10)
  };
  if limit.is_some() && spill {
    return Err("Use --full with --spill to stream all results.".into());
  }
  Ok(limit.map(|limit| (usize::try_from(offset).unwrap_or_default(), limit)))
}

/// State the choice of format even when help itself is for a machine.
fn help(name: &str, format: &Format, body: &str) -> io::Result<u8> {
  let (mode, reason) = match format.mode {
    Mode::Plain if name == "layout" || format.is_local() => ("raw JSON", "0.1.0"),
    Mode::Plain | Mode::Text => ("text", format.reason.as_str()),
    Mode::Json => ("json", format.reason.as_str()),
  };
  let (line, body) = (format!("Output: {mode} ({reason})"), body.trim_end());
  if format.mode == Mode::Json {
    let data = [("output".to_owned(), line.into()), ("help".to_owned(), body.into())];
    let mut answer = Answer {
      data: data.into_iter().collect(),
      ..Answer::default()
    };
    answer.print(name, None)?;
  } else {
    writeln!(io::stdout(), "{line}\n{body}")?;
  }
  Ok(0)
}

/// Let the Python `lox` answer the whole call, or say why nothing does.
fn hand_over(name: &str, format: &Format, message: &str) -> io::Result<u8> {
  let Some(program) = python::program() else {
    return refuse(name, format, &format!("{message} {}", python::HINT), None);
  };
  if python::is_back() {
    let message = format!(
      "{} starts lox-rs again, so it is not the Python lox.",
      program.display()
    );
    return refuse(name, format, &message, None);
  }
  python::run(&program).or_else(|error| {
    let message = format!("cannot start {}: {error}", program.display());
    refuse(name, format, &message, None)
  })
}

fn refuse(name: &str, format: &Format, message: &str, file: Option<String>) -> io::Result<u8> {
  eprintln!("lox: {message}");
  if format.mode == Mode::Json {
    let action = if message.contains("has no schema.toml") {
      "Run lox init in an empty folder or give the project folder.".to_owned()
    } else if commands::NAMES.contains(&name) {
      format!("lox help {name}")
    } else {
      "lox help".to_owned()
    };
    let mut answer = Answer {
      status: 2,
      issues: vec![problem(message, &action, file.as_deref(), None)],
      ..Answer::default()
    };
    answer.print(name, None)?;
  }
  Ok(2)
}

/// What clap says over several lines, without the usage.
fn in_one_line(error: &clap::Error) -> String {
  let word = |kind| match error.get(kind) {
    Some(ContextValue::String(one)) => Some(one.clone()),
    Some(ContextValue::Strings(all)) => all.first().cloned(),
    _ => None,
  };
  let (what, near) = match error.kind() {
    ErrorKind::UnknownArgument => (ContextKind::InvalidArg, ContextKind::SuggestedArg),
    ErrorKind::InvalidSubcommand => (ContextKind::InvalidSubcommand, ContextKind::SuggestedSubcommand),
    _ => {
      let text = error.to_string();
      let first = text
        .trim_start_matches("error: ")
        .split("\n\n")
        .next()
        .unwrap_or_default();
      return first.split_whitespace().collect::<Vec<_>>().join(" ");
    }
  };
  let word_of = if what == ContextKind::InvalidArg {
    "option"
  } else {
    "command"
  };
  let near = word(near).map_or(String::new(), |near| format!(". Did you mean {near}?"));
  format!("Unknown {word_of} {}{near}", word(what).unwrap_or_default())
}
