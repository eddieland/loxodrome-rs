//! Tests of the language that a rule is written in: what is compiled, what is
//! refused and with which words, and what the code answers.
//!
//! A case is a few lines of a rule on a post in a yard. [`made`] compiles them
//! or says what is wrong. [`gives`] also runs them, with a core that knows only
//! this [`yard`].

mod calls;
mod command;
mod contract;
mod dicts;
mod drawings;
mod flow;
mod lexing;
mod loops;
mod measures;
mod module;
mod note;
mod order;
mod parsing;
mod plain;
mod schema;
mod script;
mod tables;
mod truth;
mod values;
mod yard;

use serde_json::json;

use self::yard::{KINDS, Yard};
use crate::{Problem, compile, declare, read};

const HEAD: &str = "\
from math import ceil, floor, sqrt
from loxodrome.rules import *
from kinds import *
";

/// Each name that a rule can import, since `*` is refused.
fn head() -> String {
  let rules = "AtMost, AtLeast, GeoLine, Length, Line, Links, Measured, NoVerdict, Place, Point, Thing, also, distance, \
               emit, heights, height_above, in_order, incoming, is_drawn, line_through, logarithm, meters, mm, near, \
               near_if_covered, nearest_gap, paired_gap, reachable, rule, square_root";
  let kinds = "Cable, Frame, Pit, Post, Rope, Slide, Walk, Weight, heaviest, sag, spot";
  HEAD.replacen('*', rules, 1).replacen('*', kinds, 1)
}

/// A file whose rule has these lines, below some lines at its top.
fn written(top: &str, lines: &str) -> String {
  let note = "@rule(\"post.some\", version=1, limit=AtMost(\"most\"))\ndef some(post: Post) -> Measured:";
  let body: String = lines.lines().map(|line| format!("    {line}\n")).collect();
  format!("{}{top}\n{note}\n{body}    return Measured(1)\n", head())
}

/// Compile such a file. Otherwise say in which line it is refused, and why.
fn made(top: &str, lines: &str) -> Result<Vec<u8>, (u32, String)> {
  made_of(&written(top, lines))
}

/// The same for a whole file.
fn made_of(source: &str) -> Result<Vec<u8>, (u32, String)> {
  made_with(&[("rules.some", source), ("kinds", KINDS)]).map_err(|problem| {
    assert_eq!(problem.at.file, 0, "{problem}");
    (problem.at.line, problem.text)
  })
}

/// The same with all its files, the rule first.
fn made_with(files: &[(&str, &str)]) -> Result<Vec<u8>, Problem> {
  let files: Vec<_> = files
    .iter()
    .map(|(name, text)| ((*name).to_owned(), (*text).to_owned()))
    .collect();
  let rule = declare::rule(&read(&files, None)?)?;
  // What Python says about it, if both read the same.
  let source = loxodrome_digest::digest(&files[0].1);
  let said = json!({"rule": rule.said, "examples": [], "measures": yard::editions(), "plain_source": source});
  compile(&files, &said, 1)
}

/// These lines are sound.
#[track_caller]
fn compiles(top: &str, lines: &str) {
  match made(top, lines) {
    Ok(module) => drop(wasmparser::validate(&module).expect("the bytes are sound")),
    Err((line, text)) => panic!("line {line} of `{lines}`: {text}"),
  }
}

/// Whether a refusal names each of these things. Between them stands `; `. How
/// it is worded beside them is no promise.
fn tells(text: &str, things: &str) -> bool {
  things.split("; ").all(|one| text.contains(one))
}

/// Each of these lines is refused in a text that names what stands beside it,
/// and in the line that ends with `# here`. Without one, that is the last line.
#[track_caller]
fn refused(cases: &[(&str, &str)]) {
  refused_below("", cases);
}

/// The same with some lines at the top of the file. A case without lines is
/// about these.
#[track_caller]
fn refused_below(top: &str, cases: &[(&str, &str)]) {
  let mut wrong = String::new();
  for (lines, words) in cases {
    let source = written(top, lines);
    let last = if lines.is_empty() { top.trim_end() } else { lines };
    let last = last.lines().last().unwrap_or_default();
    let is_it = |line: &&str| {
      if source.contains("# here") {
        line.ends_with("# here")
      } else {
        line.trim() == last.trim()
      }
    };
    let wanted = source.lines().rfind(is_it).unwrap_or_default();
    match made_of(&source) {
      Ok(_) => wrong += &format!("\n`{lines}` is compiled"),
      Err((_, text)) if !tells(&text, words) => wrong += &format!("\n`{lines}` is refused with: {text}"),
      Err((line, text)) => {
        let line = source.lines().nth(line as usize - 1).unwrap_or_default();
        if line != wanted {
          wrong += &format!("\n`{lines}` is refused in `{line}`: {text}");
        }
      }
    }
  }
  assert!(wrong.is_empty(), "{wrong}");
}

/// Run each case and compare what comes out: `7`, `true`, `7 um`, `nothing`,
/// `gap: too_short` or `stops: whole`. A case is an expression, or some lines
/// with `return`. In `n(7)` and `x(0.5)` the compiler does not see the number.
#[track_caller]
fn gives_below(top: &str, cases: &[(&str, &str)]) {
  let mut source = format!(
    "{}{top}\n\ndef n(count: int) -> int:\n    return count\n\ndef x(count: float) -> float:\n    return count\n\n",
    head()
  );
  let mut judge = String::new();
  for (number, (case, answer)) in cases.iter().enumerate() {
    let (kind, asked) = if ["true", "false"].contains(answer) {
      ("bool", "1 if case(post) else 0")
    } else if answer.ends_with(" um") {
      ("Length", "int(case(post).count(\"um\"))")
    } else if case.contains("Measured") {
      ("Measured", "")
    } else {
      ("int", "case(post)")
    };
    let asked = if kind == "Measured" {
      "case(post)".to_owned()
    } else {
      format!("Measured({asked})")
    };
    let name = format!("case_{number}");
    judge += &format!(
      "    if post.number == {number}:\n        return {}\n",
      asked.replace("case", &name)
    );
    let body = if case.contains("return ") || case.contains("raise ") {
      case.replace('\n', "\n    ")
    } else {
      format!("return {case}")
    };
    source += &format!("def {name}(post: Post) -> {kind}:\n    {body}\n\n");
  }
  source += "@rule(\"post.some\", version=1, limit=AtMost(\"most\"))\ndef some(post: Post) -> Measured:\n";
  source += &judge;
  source += "    return Measured.nothing()\n";
  let module = made_of(&source).unwrap_or_else(|(line, text)| {
    let line = source.lines().nth(line as usize - 1).unwrap_or_default();
    panic!("`{line}` is refused: {text}")
  });
  let mut yard = Yard::open(&module);
  let mut wrong = String::new();
  for (number, (case, answer)) in cases.iter().enumerate() {
    let got = yard.judge(number);
    let wanted = match *answer {
      "true" => "1",
      "false" => "0",
      other => other.trim_end_matches(" um"),
    };
    if got != wanted {
      wrong += &format!("\n`{case}` gives {got}, not {wanted}");
    }
  }
  assert!(wrong.is_empty(), "{wrong}");
}

#[track_caller]
fn gives(cases: &[(&str, &str)]) {
  gives_below("", cases);
}
