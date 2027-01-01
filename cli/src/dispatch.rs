//! From the words of a call to one command, its result and its exit code.

use std::io;

use clap::ArgMatches;
use clap::error::ErrorKind;

use crate::arguments::{Wrong, is_for_help};
use crate::envelope::{self, Answer};
use crate::format::{Format, Mode};
use crate::help::help;
use crate::outcome::{Done, Failure, print_or};
use crate::outside::Outside;
use crate::paging::page;
use crate::refusal::{hand_over, in_one_line, refuse};
use crate::{VERSION, commands, complete, explain, find, folder, judge, replay, report, rows, schema_change};

pub(crate) fn run(mut args: Vec<String>, format: &Format, outside: &mut Outside) -> io::Result<u8> {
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
  if args.is_empty() && (guide || !plain || outside.is_terminal) {
    return help("lox", format, outside, &commands::root(true).render_help().to_string());
  }
  if !guide && matches!(args.as_slice(), [one] if one == "--version" || one == "-V") {
    if format.mode == Mode::Json {
      Answer::default().print(outside.stdout, "version", None)?;
    } else {
      writeln!(outside.stdout, "lox-rs {VERSION}")?;
    }
    return Ok(0);
  }
  let name = args.first().cloned().unwrap_or_else(|| "lox".into());
  if commands::NAMES.contains(&name.as_str()) && !commands::is_here(&name) {
    if !guide && name == "profile" && folder_to_profile(&args[1..]).is_some_and(folder::is_compiled) {
      // The Python lox would not help. No name is in here, since --share and
      // --anonymous promise that.
      let why = "lox profile takes rules in Python, and this folder has only compiled ones.";
      return refuse(&name, format, outside, why, None);
    }
    return hand_over(&name, format, outside, &format!("{name} needs the Python lox."));
  }
  let mut root = commands::root(!plain);
  root.build();
  if guide {
    if matches!(name.as_str(), "-h" | "--help") {
      return help("lox", format, outside, &root.render_help().to_string());
    }
    return match root.find_subcommand_mut(&name) {
      Some(command) if name != "help" => {
        let text = command.render_help().to_string();
        help(&name, format, outside, &text)
      }
      _ => refuse(&name, format, outside, &format!("Unknown command {name}"), None),
    };
  }
  // Scripts get the usage of 0.1.0, a person or a machine one line.
  let bare = plain && !outside.is_terminal;
  match is_for_help(&root, &args, !bare || name == "completion") {
    Ok(false) => {}
    Ok(true) => {
      args.truncate(usize::from(!name.starts_with('-')));
      args.push("--help".into());
    }
    Err(Wrong::Clap(error)) if bare => {
      outside.warn(format_args!("{error}"));
      return Ok(2);
    }
    Err(Wrong::Clap(error)) => return refuse(&name, format, outside, &in_one_line(&error), None),
    Err(Wrong::Other(why)) => return refuse(&name, format, outside, &why, None),
  }
  let given = match root.try_get_matches_from(std::iter::once("lox-rs".into()).chain(args)) {
    Ok(given) => given,
    Err(error) if matches!(error.kind(), ErrorKind::DisplayHelp) => {
      if plain {
        write!(outside.stdout, "{error}")?;
        return Ok(0);
      }
      return help(&name, format, outside, &error.to_string());
    }
    Err(error) if bare => {
      outside.warn(format_args!("{error}"));
      return Ok(2);
    }
    Err(error) => return refuse(&name, format, outside, &in_one_line(&error), None),
  };
  let (name, given) = given.subcommand().expect("clap requires a command");
  match dispatch(name, given, format, outside) {
    Ok(Done::Printed(status)) => Ok(status),
    Ok(Done::Written(answer)) if format.mode != Mode::Json => Ok(answer.status),
    Ok(Done::Answer(mut answer) | Done::Written(mut answer)) => {
      let page = page(name, given, format).unwrap_or_default();
      answer.print(outside.stdout, name, page)?;
      Ok(answer.status)
    }
    Err(Failure::Refused { message, file }) => refuse(name, format, outside, &message, file),
    Err(Failure::Source(message)) => hand_over(name, format, outside, &message),
    Err(Failure::Host(text)) => {
      outside.warn(format_args!("{text}\n"));
      if format.mode == Mode::Json {
        let mut answer = Answer {
          status: 2,
          issues: envelope::diagnosed(&text),
          ..Answer::default()
        };
        answer.print(outside.stdout, name, page(name, given, format).unwrap_or_default())?;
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

fn dispatch(name: &str, given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  if name == "completion" {
    let shell = given.get_one::<String>("shell").expect("clap requires a shell");
    let script = complete::script(shell, &(outside.program)()?);
    return print_or(format, outside, script, |script| {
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
    "judge" => judge::run(given, format, outside),
    "replay" => replay::run(given, format, outside),
    "explain" => explain::run(given, format, outside),
    "find" => find::run(given, format, outside),
    "report" => report::run(given, outside),
    "schema-change" => schema_change::run(given, format, outside),
    _ => rows::run(name, given, format, outside),
  }
}
