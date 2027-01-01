//! The order in which argparse notices things, which clap does not share.
//!
//! argparse reads one word after the other. `--help` ends it with exit 0
//! unless an earlier word is wrong for its option. Words that belong to no
//! option come last, so they do not keep anyone from the help. Only a call for
//! the envelope or a terminal looks for unknown options first.

use clap::Command;
use clap::error::{ContextKind, ContextValue, ErrorKind};

/// Why a line is refused before clap reads all of it.
pub enum Wrong {
  Clap(Box<clap::Error>),
  Other(String),
}

/// Whether the call is for help. `root` has been built, and `words` start with
/// the name of a command.
pub fn is_for_help(root: &Command, words: &[String], strict: bool) -> Result<bool, Wrong> {
  let Some(command) = words.first().and_then(|name| root.find_subcommand(name)) else {
    // No command so far. The first word that is no option would be its name.
    let is_option = |word: &&String| {
      let rest = word.strip_prefix('-').filter(|rest| *rest != "-");
      // As for argparse -1 is a number.
      rest.is_some_and(|rest| !rest.starts_with(|letter: char| letter.is_ascii_digit()))
    };
    let mut options = words.iter().take_while(is_option);
    let is_help = |word: &String| word == "-h" || (word.len() > 2 && "--help".starts_with(word.as_str()));
    return Ok(!strict && options.any(is_help));
  };
  if command.get_name() == "report"
    && words
      .iter()
      .any(|word| matches!(option(word), "--token" | "--louvre-token"))
  {
    let why = "Use LOUVRE_TOKEN or LOUVRE_TOKEN_FILE for the Louvre token.";
    return Err(Wrong::Other(why.into()));
  }
  let end = words.iter().position(|word| word == "--").unwrap_or(words.len());
  let words = &words[..end];
  if strict {
    let unknown = |word: &&String| word.starts_with("--") && meant(command, word).is_empty();
    if let Some(word) = words.iter().find(unknown) {
      let alone = [words[0].clone(), option(word).to_owned()];
      return parse(root, &alone).map(|()| false).map_err(Wrong::Clap);
    }
  }
  for (at, word) in words.iter().enumerate().skip(1) {
    let all = meant(command, word);
    if word == "-h" || (all == ["help"] && !word.contains('=')) {
      return before_help(root, words[..at].to_vec()).map(|()| true);
    }
    if all.len() > 1 {
      let all: Vec<_> = all.iter().map(|name| format!("--{name}")).collect();
      let word = option(word);
      return Err(Wrong::Other(format!(
        "ambiguous option: {word} could match {}",
        all.join(", ")
      )));
    }
  }
  Ok(false)
}

fn option(word: &str) -> &str {
  word.split_once('=').map_or(word, |(name, _)| name)
}

/// The options that a word can stand for. `find` takes no short forms.
fn meant<'a>(command: &'a Command, word: &str) -> Vec<&'a str> {
  let Some(name) = option(word).strip_prefix("--") else {
    return Vec::new();
  };
  let all = || command.get_arguments().filter_map(|arg| arg.get_long());
  if let Some(exact) = all().find(|long| *long == name) {
    return vec![exact];
  }
  let short = command.get_name() != "find";
  all().filter(|long| short && long.starts_with(name)).collect()
}

fn parse(root: &Command, words: &[String]) -> Result<(), Box<clap::Error>> {
  let words = std::iter::once("lox-rs").chain(words.iter().map(String::as_str));
  root.clone().try_get_matches_from(words).map(|_| ()).map_err(Box::new)
}

/// Refuse a wrong value in front of `--help`, and pass over what fits nowhere.
fn before_help(root: &Command, mut words: Vec<String>) -> Result<(), Wrong> {
  while let Err(error) = parse(root, &words) {
    match (error.kind(), error.get(ContextKind::InvalidArg)) {
      (ErrorKind::UnknownArgument, Some(ContextValue::String(extra))) => {
        let is_extra = |word: &String| option(word) == extra || (extra.len() == 2 && word.starts_with(extra));
        let Some(at) = words.iter().skip(1).position(is_extra) else {
          break;
        };
        words.remove(at + 1);
      }
      (ErrorKind::MissingRequiredArgument, _) => break,
      _ => return Err(Wrong::Clap(error)),
    }
  }
  Ok(())
}
