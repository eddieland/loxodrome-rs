//! Turn a checked park rule into WebAssembly for the Loxodrome host.
//!
//! Use [`imports`] to gather Python sources, [`compile`] for a rule and
//! [`Problem`] for a diagnostic. [`compile_tree`] takes the TypeScript
//! reader's tree. This compiler accepts a subset of each language. It
//! neither executes a rule nor opens its map.
//!
//! ```
//! use rule_compiler::{imports, path};
//!
//! let gate = "from kinds import Gate\nfrom words import steps\n";
//! let files: Vec<_> = imports(gate).iter().map(|name| path(name)).collect();
//! assert_eq!(files, ["kinds.py", "words.py"]);
//! ```
//!
//! If compilation stops, check the file number before interpreting the
//! line. If a module stops later, check its stop code and build it with
//! [`compile_with_lines`] for source positions. See
//! [how to write a rule](https://github.com/eddieland/loxodrome-rs/blob/main/skills/lox-write/SKILL.md),
//! [limits](https://github.com/eddieland/loxodrome-rs/blob/main/docs/limits.md) and
//! [the module contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md).

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]

mod ast;
mod check;
mod code;
pub mod command;
mod declare;
#[cfg(test)]
mod format_four;
mod helpers;
mod lex;
mod lines;
mod module;
mod parse;
mod plain;
#[cfg(test)]
mod rule_tests;
mod tree;
mod types;
mod units;
mod words;
mod world;

use std::fmt;

use ast::Span;
use serde_json::{Value, json};
use world::World;
pub use world::property_words;

/// First rejected construct. Display prints the line and column but leaves
/// the file name to the caller.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Problem {
  /// Source position. `at.file` indexes the ordered input files, starting at
  /// zero.
  pub at: Span,
  /// Diagnostic without the location prefix. Preserve it when adding a path.
  pub text: String,
}

impl Problem {
  /// Keep the supplied location and message verbatim. Use an existing
  /// problem's `at` to report a second issue at the same location.
  pub fn new(at: Span, text: impl Into<String>) -> Self {
    Self { at, text: text.into() }
  }
}

impl fmt::Display for Problem {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    write!(f, "line {}, column {}: {}", self.at.line, self.at.column, self.text)
  }
}

/// Base allowance per call in generated code. The multiplier scales this
/// counter. Host fuel is separate. Neither measures elapsed seconds.
pub const STEPS: i64 = 200_000_000;

/// Longest file, in bytes.
const LONGEST: usize = 100_000;

/// The letters that a line such as `# -*- coding: latin-1 -*-` names, as Python
/// finds them.
fn coding(line: &str) -> Option<String> {
  let about = line.trim_start().strip_prefix('#')?;
  let ends = about
    .match_indices("coding")
    .map(|(at, found)| &about[at + found.len()..]);
  let names = ends.filter_map(|rest| rest.strip_prefix([':', '=']));
  let mut names = names.map(|rest| {
    let all = rest.trim_start().chars();
    all
      .take_while(|one| one.is_alphanumeric() || "-_.".contains(*one))
      .filter(|one| !"-_".contains(*one))
      .collect::<String>()
      .to_lowercase()
  });
  names.find(|name| !name.is_empty())
}

/// Read a rule and the files that it imports, each with the name that it is
/// imported by. The rule comes first.
///
/// # Errors
/// Returns the first [`Problem`] of a file that cannot be read.
pub(crate) fn read(files: &[(String, String)], generated: Option<usize>) -> Result<World, Problem> {
  if files.is_empty() {
    return Err(Problem::new(
      Span::TOP,
      "Supply the rule file first, followed by its imports.",
    ));
  }
  let mut trees = Vec::new();
  for (number, (name, source)) in files.iter().enumerate() {
    let top = Span {
      file: number as u32,
      ..Span::TOP
    };
    if source.len() > LONGEST || files.len() > 200 {
      return Err(Problem::new(top, "this file is too long for a rule"));
    }
    let source = source.replace("\r\n", "\n");
    if source.contains('\r') {
      let text = "a line ends here for Python, but not for most editors";
      return Err(Problem::new(top, text));
    }
    if source
      .lines()
      .take(2)
      .filter_map(coding)
      .any(|name| !name.starts_with("utf8"))
    {
      return Err(Problem::new(top, "write the file in UTF-8, and without this line"));
    }
    trees.push((name.clone(), parse::parse(&source, number as u32)?));
  }
  let new_files = trees.iter().map(|(_, file)| plain::is_new(file)).collect();
  let form = plain::lower(&mut trees[0].1)?;
  let mut world = World::read(&trees, false, generated)?;
  (world.form, world.new_files) = (form, new_files);
  let decorated = trees.swap_remove(0).1.inside.decorated;
  let is_rule = |name: &String| matches!(world.item(0, name), Some(world::Item::Known(name)) if *name == "rule");
  let any = decorated.iter().any(|(_, above)| above.iter().any(is_rule));
  // If none has it, one with something else above it is told what is wrong.
  let rules = decorated.iter().filter(|(_, above)| !any || above.iter().any(is_rule));
  world.rules = rules.map(|(name, _)| name.clone()).collect();
  Ok(world)
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Build {
  Normal,
  Lines,
  Explain,
}

/// Compile Python sources supplied as (dotted module name, UTF-8 source).
/// Put the rule first and include its imported kinds and helpers. Pass
/// `lox said` JSON in `said`. Use 1 for the ordinary step and memory
/// allowance, or the multiplier in `budgets.toml` (up to 100). This entry
/// point uses the supplied multiplier directly.
///
/// At most 200 files, each at most 100,000 bytes before normalising CRLF.
/// A lone carriage return is rejected. The compiler checks the reachable
/// code and records its imports in the `rule` section. The host must still
/// check the layout and run the examples.
///
/// ```
/// use rule_compiler::compile;
/// use serde_json::json;
/// # fn main() -> Result<(), rule_compiler::Problem> {
/// let gate = r#"from loxodrome.rules import AtMost, Measured, rule
/// from kinds import Gate
/// @rule("gate.steps", version=1, limit=AtMost("max_steps"))
/// def steps(gate: Gate) -> Measured:
///     return Measured(2)
/// "#;
/// # let kinds = "from loxodrome.rules import Point\nclass Gate(Point):\n    \"\"\"Park entrance.\"\"\"\n";
/// let files = [("rules.gate_steps".into(), gate.into()), ("kinds".into(), kinds.into())];
/// # let said = json!({"rule":{"id":"gate.steps","version":1,"kind":"gate",
/// #   "link":null,"numbers":[],"limit":{"name":"max_steps","value":2,"stricter":1,
/// #   "break_at":false}},"examples":[]});
/// let module = compile(&files, &said, 1)?;
/// assert!(module.starts_with(b"\0asm"));
/// # Ok(())
/// # }
/// ```
///
/// # Errors
/// Reports an empty file list or the first unreadable source, unsupported
/// operation, unresolved name, type error or disagreement with the declaration.
pub fn compile(files: &[(String, String)], said: &Value, times: u8) -> Result<Vec<u8>, Problem> {
  made(files, said, times, Build::Normal, None)
}

/// Build as in [`compile`], retaining file names and line information for
/// profiling. The extra sections increase module size. Use the plain build
/// for ordinary runs.
///
/// # Errors
/// As [`compile`], also if line information cannot be written.
pub fn compile_with_lines(files: &[(String, String)], said: &Value, times: u8) -> Result<Vec<u8>, Problem> {
  made(files, said, times, Build::Lines, None)
}

fn made(
  files: &[(String, String)],
  said: &Value,
  times: u8,
  build: Build,
  generated: Option<usize>,
) -> Result<Vec<u8>, Problem> {
  let words = files
    .iter()
    .filter(|(name, _)| name == "words" || name.ends_with(".words"));
  let words = words.map(|(_, text)| ("words.py".to_owned(), loxodrome_digest::digest(text).into()));
  let world = read(files, generated)?;
  if world.form != plain::Form::Legacy && said["plain_source"] != loxodrome_digest::digest(&files[0].1) {
    return Err(Problem::new(
      Span::TOP,
      "the declaration does not match this source. Run `lox said` again",
    ));
  }
  written(&world, said, Value::Object(words.collect()), times, build)
}

/// Pass the reader's JSON tree, including its ordered `files`. Use 1 for
/// the base budget. Set `lines` to retain profiling information. An empty
/// file array returns a diagnostic.
/// Compile a rule that another reader has read: `tree` is what
/// `typescript/read.mjs` gives. `kinds` is the schema as it is printed for
/// Python, and `said` what the rule says about itself, with the digest of its
/// words. The rest is as in [`compile`].
///
/// # Errors
/// As [`compile`], with the number of a file of the tree.
pub fn compile_tree(tree: &Value, kinds: &str, said: &Value, times: u8, lines: bool) -> Result<Vec<u8>, Problem> {
  made_tree(
    tree,
    kinds,
    said,
    times,
    if lines { Build::Lines } else { Build::Normal },
  )
}

fn made_tree(tree: &Value, kinds: &str, said: &Value, times: u8, build: Build) -> Result<Vec<u8>, Problem> {
  let world = read_tree(tree, kinds, said)?;
  written(&world, said, said["words"].clone(), times, build).map_err(|Problem { at, text }| Problem {
    at,
    text: tree::in_script(&text),
  })
}

fn read_tree(tree: &Value, kinds: &str, said: &Value) -> Result<World, Problem> {
  let broken = |text: String| Problem::new(Span::TOP, format!("this tree cannot be read: {text}"));
  let mut trees = Vec::new();
  let mut names = Vec::new();
  for (number, one) in tree["files"].as_array().into_iter().flatten().enumerate() {
    let name = tree::text(&one["name"]).map_err(broken)?;
    trees.push((name.clone(), tree::file(one, number as u32).map_err(broken)?));
    names.push(name);
  }
  let first = trees.first_mut().ok_or_else(|| broken("no rule".into()))?;
  tree::decorate(&mut first.1, &tree["rule"], &said["rule"]).map_err(broken)?;
  let number = trees.len() as u32;
  trees.push((world::KINDS.to_owned(), parse::parse(kinds, number)?));
  names.push("kinds.ts".to_owned());
  let mut world = World::read(&trees, true, Some(number as usize))?;
  world.names = names;
  for (file, one) in tree["files"].as_array().into_iter().flatten().enumerate() {
    for entry in one["inlined"].as_array().into_iter().flatten() {
      let (line, column, count, source, row, col): (u32, u32, f64, String, u32, u32) =
        serde_json::from_value(entry.clone()).map_err(|e| broken(e.to_string()))?;
      world
        .inlined
        .insert((file as u32, line, column, count.to_bits()), (source, row, col));
    }
  }
  world.rules = vec![tree::JUDGE.to_owned()];
  Ok(world)
}

fn checked(world: &World, rule: &declare::Rule) -> Result<check::Code, Problem> {
  let code = check::check(world, rule.limit_type.clone(), &rule.numbers).map_err(|mut problem| {
    if world.form == plain::Form::Legacy && problem.text == units::HEIGHT_ADVICE {
      problem.text = units::OLD_HEIGHT_ADVICE.into();
    }
    problem
  })?;
  let each = rule.each.iter().zip(&code.judges);
  if rule.each.len() != code.judges.len() || each.clone().any(|(each, judge)| !each.fits(judge)) {
    let text = what_fits(world, &code.judges)?;
    return Err(Problem::new(rule.at, text));
  }
  Ok(code)
}

/// What to write if `each=` does not say what the rule takes.
fn what_fits(world: &World, judges: &[types::Type]) -> Result<String, Problem> {
  use types::Type::Thing;
  use types::{AREA, POINT};
  let name = |number: usize| &world.kinds[number].name;
  let (one, other) = match judges {
    [Thing(one), Thing(other)] => (one, other),
    [Thing(one)] => return Ok(format!("the rule takes one {}, so leave out each=", name(one.number()))),
    _ => return Ok("the function takes other things than `each=` says".to_owned()),
  };
  let own = &world.functions[world.rule()?].function.parameters;
  // A link can begin at either one, or at a kind that it is too. No rule goes
  // along a reverse link.
  let joins = |link: &world::Property| {
    let (from, None, world::Holds::Links(to, _)) = (link.owner, link.reverse_of, &link.holds) else {
      return None;
    };
    let (a, b) = match () {
      () if one.is(from) && other.is(*to) => (&own[0].name, &own[1].name),
      () if other.is(from) && one.is(*to) => (&own[1].name, &own[0].name),
      () => return None,
    };
    let (from, to) = (name(from), name(*to));
    Some(format!(
      "take {a}: {from}, {b}: {to} and write each={from}.{} on @rule",
      link.name
    ))
  };
  let links: Vec<_> = world.properties.iter().filter_map(joins).collect();
  let takes = format!("the rule takes {} and {}", name(one.number()), name(other.number()));
  if !links.is_empty() {
    return Ok(format!(
      "{takes}. To judge both ends of a link, {}",
      links.join(", or ")
    ));
  }
  let drawn = |kind: &types::Kinds| (POINT..=AREA).any(|base| kind.is(base) && kind.number() != base);
  let pair = match () {
    () if world.form == plain::Form::Legacy || !drawn(one) || !drawn(other) => None,
    () if one == other => Some(name(one.number()).clone()),
    () if one.is(other.number()) || other.is(one.number()) => None,
    () => Some(format!("{}, {}", name(one.number()), name(other.number()))),
  };
  let near = pair.map(|pair| format!(". For neighbours write each=pairs({pair}, within=m(2)) on @rule"));
  Ok(format!("{takes}, and no link joins them{}", near.unwrap_or_default()))
}

fn written(world: &World, said: &Value, words: Value, times: u8, build: Build) -> Result<Vec<u8>, Problem> {
  let rule = declare::rule(world)?;
  let differs = ["id", "version", "kind", "link", "limit", "numbers", "reach", "horizon"]
    .into_iter()
    .find(|part| !within(&rule.said[part], &said["rule"][part]));
  if let Some(part) = differs {
    let text = format!(
      "the compiler reads the {part} of this rule as {}, and Python says {}. Write it out",
      rule.said[part], said["rule"][part]
    );
    return Err(Problem::new(rule.at, text));
  }
  let code = checked(world, &rule)?;
  let mut section = said.clone();
  if world.form != plain::Form::Legacy {
    // Build input only. Keep source checks out of the executable section.
    section.as_object_mut().unwrap().shift_remove("plain_source");
  }
  section["properties"] = json!(world.properties_of(&code.used));
  section["kinds"] = json!(world.tables_of(&code.used));
  section["texts"] = json!(code.texts);
  section["labels"] = json!(code.labels);
  section["measures"] = declare::editions(&code.measures, &said["measures"])?;
  section["files"] = json!(world.names);
  section["words"] = words;
  module::module(world, &code, &section, times, build).map_err(|error| Problem::new(rule.at, error))
}

/// Parse one Python source and return its imported module names in order.
/// Does no file I/O. Parse failure and no imports both give an empty vector.
/// Use [`compile`] for a diagnostic. See the [crate example](crate).
pub fn imports(source: &str) -> Vec<String> {
  let file = parse::parse(source, 0);
  file.map_or_else(
    |_| Vec::new(),
    |file| file.imports.into_iter().map(|one| one.0).collect(),
  )
}

/// Replace every dot with a slash and append `.py`. This does no validation
/// or filesystem lookup. Even `rules.ts` becomes `rules/ts.py`.
pub fn path(name: &str) -> String {
  name.replace('.', "/") + ".py"
}

/// Whether everything that is in `one` is the same in `other`, which may say
/// more.
fn within(one: &Value, other: &Value) -> bool {
  match (one, other) {
    (Value::Number(one), Value::Number(other)) => one.as_f64() == other.as_f64(),
    (Value::Array(one), Value::Array(other)) => {
      one.len() == other.len() && one.iter().zip(other).all(|(one, other)| within(one, other))
    }
    (Value::Object(one), Value::Object(other)) => one.iter().all(|(name, one)| {
      if name == "round_to" {
        // Format 3 leaves the default one-unit step implicit.
        other.get(name).map_or_else(
          || one["count"] == 1 && one.get("denominator").is_none(),
          |other| one == other,
        )
      } else {
        other.get(name).is_some_and(|other| within(one, other))
      }
    }),
    _ => one == other,
  }
}

/// Longer names are not compared: that takes time and memory.
const LONGEST_WORD: usize = 100;

/// The name of a list that is most like a misspelled word.
pub(crate) fn like<'a>(word: &str, known: impl IntoIterator<Item = &'a str>) -> Option<&'a str> {
  if word.len() > LONGEST_WORD {
    return None;
  }
  let known = known.into_iter().filter(|name| name.len() <= LONGEST_WORD);
  let best = known.map(|name| (distance(word, name), name)).min()?;
  (best.0 <= 1 + word.len() / 4).then_some(best.1)
}

/// ` Did you mean …?`, or nothing.
pub(crate) fn hint<'a>(word: &str, known: impl IntoIterator<Item = &'a str>) -> String {
  like(word, known).map_or_else(String::new, |name| format!(". Did you mean `{name}`?"))
}

/// Letters to add, take away, change, or exchange with the next one.
fn distance(a: &str, b: &str) -> usize {
  let [a, b] = [a, b].map(|word| word.chars().collect::<Vec<_>>());
  // `rows[i][j]` is for the first `i` letters of `a` and `j` of `b`.
  let mut rows = vec![(0..=b.len()).collect::<Vec<_>>()];
  for i in 1..=a.len() {
    let mut row = vec![i];
    for j in 1..=b.len() {
      let changed = rows[i - 1][j - 1] + usize::from(a[i - 1] != b[j - 1]);
      let mut least = changed.min(rows[i - 1][j] + 1).min(row[j - 1] + 1);
      if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
        least = least.min(rows[i - 2][j - 2] + 1);
      }
      row.push(least);
    }
    rows.push(row);
  }
  rows[a.len()][b.len()]
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn both_compilers_report_an_empty_file_list() {
    for build in [compile, compile_with_lines] {
      let problem = build(&[], &serde_json::json!({}), 1).unwrap_err();
      assert_eq!(problem.at, Span::TOP);
      assert!(problem.text.contains("rule") && problem.text.contains("first"));
    }
  }

  const KINDS: &str = "\
from loxodrome.rules import Point

class Post(Point):
    \"\"\"It stands.\"\"\"
";
  const NOTE: &str = "@rule(\n    \"post.some\",\n    version=1,\n    limit=AtMost(\"max_mm\", Length),\n)\n";
  const BODY: &str = "def some(post: Post) -> Measured:\n    \"\"\"Some.\"\"\"\n    return Measured(mm(1))\n";

  #[test]
  fn pairs_compile_to_a_search_on_the_first_kind() {
    let source = r#"from loxodrome.rules import AtLeast, Length, Result, check, distance, limit, m, mm, pairs, rule
from kinds import Post

@rule("post.pair", version=1, each=pairs(Post, within=m(1)))
def spacing(post: Post, other: Post, min_mm: AtLeast[Length] = limit(round_to=mm(1))) -> Result:
    return check(distance(post, other) >= min_mm, other=other)
"#;
    let files = [("rules.spacing".into(), source.into()), ("kinds".into(), KINDS.into())];
    let world = read(&files, None).unwrap();
    let rule = declare::rule(&world).unwrap();
    assert_eq!(rule.each.len(), 1);
    assert_eq!(rule.said["kind"], "post");
    assert_eq!(rule.said["link"], Value::Null);
    assert_eq!(rule.said["reach"]["count"], 1_000_000.0);
    assert!(rule.said.get("horizon").is_none());
    let said = json!({"rule": rule.said, "plain_source": loxodrome_digest::digest(source)});
    for build in [Build::Normal, Build::Lines, Build::Explain] {
      let module = made(&files, &said, 1, build, None).unwrap();
      wasmparser::validate(&module).unwrap();
    }
  }

  #[test]
  fn a_python_file_may_be_called_like_another_ending() {
    assert_eq!(path("rules.ts"), "rules/ts.py");
  }

  /// What is wrong with a rule file, after its first two lines.
  fn wrong(rest: &str) -> String {
    let head = "from loxodrome.rules import AtMost, Length, Measured, mm, rule\nfrom kinds import Post\n";
    let files = [("rules.some", head.to_owned() + rest), ("kinds", KINDS.to_owned())];
    let files = files.map(|(name, text)| (name.to_owned(), text));
    // Python says nothing here, so a sound rule fails there.
    compile(&files, &json!({}), 1).unwrap_err().to_string()
  }

  #[track_caller]
  fn refused(rest: &str, line: u32, text: &str) {
    let said = wrong(rest);
    assert!(
      said.starts_with(&format!("line {line}, ")) && said.contains(text),
      "{said}"
    );
  }

  #[test]
  fn a_rule_is_the_function_below_its_note() {
    let sound = "the compiler reads the id";
    refused(&format!("{NOTE}{BODY}"), 3, sound);
    refused(
      &format!("def other() -> int:\n    return 1\n\n\n{NOTE}{BODY}"),
      7,
      sound,
    );
  }

  #[test]
  fn every_file_has_one() {
    refused(BODY, 1, "a function with `@rule(…)` above it");
    let second = BODY.replace("some", "second");
    refused(
      &format!("{NOTE}{BODY}\n\n{NOTE}{second}"),
      1,
      "`second` is the second one",
    );
  }

  #[test]
  fn what_nobody_can_read_is_told_where_it_stands() {
    // A helper with something above it is no second rule.
    let helper = "@cached\ndef other() -> int:\n    return 1\n\n\n";
    refused(&format!("{helper}{NOTE}{BODY}"), 8, "the compiler reads the id");
    refused(&format!("@cached\n{NOTE}{BODY}"), 3, "no decorator but `@rule(…)`");
    refused(
      &format!("{NOTE}@cached\n{BODY}"),
      8,
      "a function stands below `@rule(…)`",
    );
    let body = BODY.replace("return Measured(mm(1))", "yield 1");
    refused(&format!("{NOTE}{body}"), 10, "");
    let elsewhere = format!("from loxodrome.rules.rule import rule\n{NOTE}{BODY}");
    refused(&elsewhere, 9, "from loxodrome.rules import rule");
    let other = NOTE.replace("@rule", "@rule_of_mine");
    refused(&format!("{other}{BODY}"), 3, "no decorator but `@rule(…)`");
  }

  #[test]
  fn a_note_says_what_is_judged_and_how() {
    refused(
      &format!("{}{BODY}", NOTE.replace("version=1,", "")),
      3,
      "`@rule` needs `version`",
    );
    refused(
      &format!("{NOTE}{}", BODY.replace(": Post", ": int")),
      8,
      "the type of `post` is a kind by its own name",
    );
    refused(
      &format!("{NOTE}{}", BODY.replace(": Post", ": \"Post\"")),
      8,
      "such as `slide: Slide`",
    );
    refused(
      &format!("{}{BODY}", NOTE.replace("version=1,", "version=1, each=3,")),
      5,
      "`each` is a kind or a link",
    );
    let none = NOTE.replace("version=1,", "version=1, each=None,");
    refused(&format!("{none}{BODY}"), 3, "the compiler reads the id");
    refused(
      &format!("{NOTE}{}", BODY.replace("(post", "(*, post")),
      8,
      "leave out the `*`",
    );
    let mine = "def rule(id: str) -> int:\n    return 1\n\n\n";
    let said = wrong(&format!("{mine}{NOTE}{BODY}"));
    assert!(!said.contains("the compiler reads"), "{said}");
  }

  /// What the compiler makes of a rule that asks measurements: their names in
  /// what the module says, or what is wrong.
  fn asks(line: &str, editions: &Value) -> Result<Vec<String>, String> {
    let kinds = "\
from collections.abc import Iterable
from loxodrome.rules import GeoLineZ, Length, Line, Place, Point, Schema, Thing, measurement, value

SCHEMA = Schema(\"some\", version=1)

class Post(Point):
    \"\"\"It stands.\"\"\"

class Rope(Line):
    \"\"\"It hangs.\"\"\"
    path: GeoLineZ = value()

@measurement
def sag(rope: Thing, times: int) -> Length | None:
    \"\"\"How far it hangs down.\"\"\"
    raise NotImplementedError

@measurement
def spread(posts: Iterable[Post], share: float) -> Length:
    \"\"\"How far they stand apart.\"\"\"
    raise NotImplementedError

@measurement
def total(shares: Iterable[float]) -> float:
    \"\"\"All of them.\"\"\"
    raise NotImplementedError

@measurement
def every(answers: Iterable[bool]) -> bool:
    \"\"\"Whether each is yes.\"\"\"
    raise NotImplementedError
";
    let rule = format!(
      "from loxodrome.rules import AtMost, Length, Line, Measured, heights, line_through, measurement, mm, near, nearest_gap, paired_gap, rule\nfrom kinds import Post, Rope, every, sag, spread, total\n\n{NOTE}\
def some(post: Post) -> Measured:\n    {line}\n    return Measured(mm(1))\n\n\n\
@measurement\ndef own(post: Post) -> int:\n    raise NotImplementedError\n"
    );
    let files = [("rules.some", rule), ("kinds", kinds.to_owned())].map(|(name, text)| (name.to_owned(), text));
    let mut said = read(&files, None).and_then(|world| declare::rule(&world)).unwrap().said;
    said = json!({ "rule": said, "examples": [], "measures": editions });
    let made = compile(&files, &said, 1).map_err(|problem| problem.to_string())?;
    wasmparser::validate(&made).unwrap();
    // It stands in the section `rule`, which is text.
    let made = String::from_utf8_lossy(&made);
    let (_, after) = made.split_once("\"measures\":").unwrap();
    let measures: Value = serde_json::from_str(&after[..=after.find('}').unwrap()]).unwrap();
    Ok(measures.as_object().unwrap().keys().cloned().collect())
  }

  fn binding(helper: &str, input: i32) -> Result<Vec<u8>, Problem> {
    let head = "from loxodrome.rules import AtMost, Length, Measured, mm, rule\nfrom kinds import Post\n";
    let body = BODY.replace("mm(1)", &format!("mm(count({input}))"));
    let files = [
      ("rules.some".to_owned(), format!("{head}{helper}\n{NOTE}{body}")),
      ("kinds".to_owned(), KINDS.to_owned()),
    ];
    let said = declare::rule(&read(&files, None)?)?.said;
    compile(&files, &json!({ "rule": said, "examples": [] }), 1)
  }

  #[test]
  fn an_underscore_cannot_be_assigned_twice_in_one_target() {
    for target in ["_, _ = _ // 2 * 2, _", "_, _ = [0, _]", "_, (a, _) = 0, (1, _)"] {
      let helper = format!("def count(_: int) -> int:\n    {target}\n    return _");
      let Err(wrong) = binding(&helper, 1) else {
        panic!("accepted `{target}`")
      };
      assert_eq!(wrong.at.line, 4);
      assert!(wrong.text.contains("`_` is there twice"), "{wrong}");
    }
  }

  #[test]
  fn an_underscore_hides_a_global_like_any_other_name() {
    for line in [
      "return sum(_ for _ in range(n))",
      "return sum([_ for _ in range(n) if _ < n])",
      "return min([n, 1], key=lambda _: _)",
      "return sum(_ for _, other in zip(range(n), range(n)))",
      "return sum(sum(_ for _ in range(_)) for _ in range(n))",
      "first, *_ = [1, 2]\n    return len(_)",
      "_ = 1\n    return _",
    ] {
      let made = |line: &str| binding(&format!("_ = 2\n\ndef count(n: int) -> int:\n    {line}"), 2).unwrap();
      // Renaming the inner variable leaves the instructions unchanged.
      assert!(made(line) == made(&line.replace('_', "i")), "{line}");
    }
  }

  #[test]
  fn a_rule_may_have_more_steps_and_memory() {
    let head = "from loxodrome.rules import AtMost, Length, Measured, mm, rule\nfrom kinds import Post\n";
    let files = [
      ("rules.some", format!("{head}{NOTE}{BODY}")),
      ("kinds", KINDS.to_owned()),
    ];
    let files = files.map(|(name, text)| (name.to_owned(), text));
    let said = read(&files, None).and_then(|world| declare::rule(&world)).unwrap().said;
    let made = |times| compile(&files, &json!({ "rule": said, "examples": [] }), times).unwrap();
    let memory = |module: &[u8]| {
      let parts = wasmparser::Parser::new(0).parse_all(module);
      let found = parts.filter_map(|part| match part.unwrap() {
        wasmparser::Payload::MemorySection(all) => all.into_iter().next().unwrap().unwrap().maximum,
        _ => None,
      });
      found.last()
    };
    let (usual, more) = (made(1), made(3));
    assert_eq!(memory(&more), memory(&usual).map(|pages| 3 * pages));
    let steps = |times: i64| {
      let mut bytes = Vec::new();
      wasm_encoder::Encode::encode(&wasm_encoder::Instruction::I64Const(times * super::STEPS), &mut bytes);
      bytes
    };
    let has = |module: &[u8], what: &[u8]| module.windows(what.len()).any(|part| part == what);
    assert!(has(&usual, &steps(1)) && has(&more, &steps(3)) && !has(&more, &steps(1)));
  }

  #[test]
  fn a_minus_can_make_the_integer_fit() {
    for value in [
      "-9223372036854775808",
      "-(9223372036854775808)",
      "-((9223372036854775808))",
    ] {
      asks(&format!("x = mm({value})"), &json!({})).unwrap();
    }
    for value in [
      "9223372036854775808",
      "-9223372036854775809",
      "-(-9223372036854775808)",
      "-(9223372036854775808 - 1)",
    ] {
      let body = BODY.replace("mm(1)", &format!("mm({value})"));
      let problem = wrong(&format!("{NOTE}{body}"));
      assert!(problem.contains("64 bits"), "{problem}");
    }
  }

  #[test]
  fn a_module_names_the_measurements_that_it_asks() {
    let editions = json!({ "sag": "1", "spread": "2" });
    let named = |line: &str| asks(line, &editions).unwrap();
    assert_eq!(named("x = sag(post, 1)"), ["sag"]);
    assert_eq!(named("x = [sag(times=2, rope=post), sag(post, 1)]"), ["sag"]);
    assert_eq!(
      named("x = spread([post], 0.5 if sag(post, 1) is None else 1.0)"),
      ["sag", "spread"]
    );
    assert_eq!(
      named("x = spread(share=0.5, posts=(one for one in [post]))"),
      ["spread"]
    );
    assert!(named("x = 1").is_empty());
  }

  #[test]
  fn text_tests_take_two_texts_and_explain_unsupported_operations() {
    let none = json!({});
    for test in [
      r#""雪" in "雨雪""#,
      r#""a" not in "b""#,
      r#""abc".startswith("a")"#,
      r#""abc".endswith("c")"#,
      r#""ab" in ["a", "b"]"#,
      r#"1 in range(3)"#,
    ] {
      asks(&format!("ok = {test}"), &none).unwrap();
    }
    for (test, advice) in [
      (r#""abc"[0]"#, "cannot be sliced or indexed"),
      (r#""abc"[:2]"#, "text.startswith(part)"),
      (r#""abc".lower()"#, "Fold both texts in the data"),
      (
        r#""abc".startswith(("a", "b"))"#,
        r#"text.startswith("A") or text.startswith("B")"#,
      ),
      (
        r#""abc".endswith(("a", "b"))"#,
        r#"text.endswith("A") or text.endswith("B")"#,
      ),
    ] {
      let why = asks(&format!("ok = {test}"), &none).unwrap_err();
      assert!(why.contains(advice) && !why.contains("without offsets"), "{why}");
    }
    for test in [
      r#""abc".endswith("c", 1)"#,
      r#"1 in "abc""#,
      r#"len("abc")"#,
      r#""abc" + "d""#,
    ] {
      let why = asks(&format!("ok = {test}"), &none).unwrap_err();
      assert!(
        why.contains("text") && why.contains("startswith") && why.contains("part in text"),
        "{why}"
      );
    }
  }

  #[test]
  fn a_profile_takes_lines_and_lengths() {
    let check = |line: &str| asks(line, &json!({}));
    let banks = "near(Rope, post, mm(50))";
    for line in [
      format!("p = nearest_gap({banks}, {banks})\n    x = p.up_to(mm(12000)).trim(mm(1000)).share_below(mm(850))"),
      format!("p = paired_gap({banks}, {banks})\n    x = p.first(mm(12)).trim(mm(1)).share_below(mm(2))"),
      format!("p = heights({banks})\n    for r in p.readings():\n        x = r.after + r.value"),
    ] {
      assert!(check(&line).unwrap().is_empty());
    }
    let wrong = check("p = nearest_gap(post, post)").unwrap_err();
    assert!(wrong.contains("Line") && wrong.contains("Post"), "{wrong}");
    for operation in [
      "at(3)",
      "up_to(12)",
      "trim(1.0)",
      "share_below(2)",
      "between(mm(1), True)",
    ] {
      let wrong = check(&format!("x = heights({banks}).{operation}")).unwrap_err();
      assert!(wrong.contains("Length"), "{wrong}");
    }
  }

  #[test]
  fn a_list_with_nothing_in_it_fits_everywhere() {
    let editions = json!({ "spread": "1", "total": "2", "every": "3" });
    for line in [
      "spread([], 1.0)",
      "total([])",
      "every([])",
      "every(sorted([]))",
      "total(share for share in [])",
      "total([] if len([post]) > 1 else [1.0])",
      "total([1.0])",
      "every(one > 1 for one in range(3))",
    ] {
      asks(&format!("x = {line}"), &editions).unwrap_or_else(|wrong| panic!("{line}: {wrong}"));
    }
  }

  #[test]
  fn also_suggests_only_one_matching_limit() {
    let compile_call = |numbers: &str, call: &str| {
      let source = format!(
        r#"from loxodrome.rules import AtMost, Input, Length, Measured, Quantity, also, mm, rule, setting
from kinds import Post
class Mass(Quantity):
    units = {{"g": 1}}
@rule("post.some", version=1, limit=AtMost("max_mm", Length), numbers=[{numbers}])
def some(post: Post) -> Measured:
    {call}
    return Measured(mm(1))
"#
      );
      let files = [
        ("rules.some".to_owned(), source),
        ("kinds".to_owned(), KINDS.to_owned()),
      ];
      let said = declare::rule(&read(&files, None)?)?.said;
      compile(&files, &json!({ "rule": said, "examples": [] }), 1)
    };
    let gap = r#"AtMost("max_gap_mm", Length)"#;
    for key in ["max_gpa_mm", "max_gip_mm", "max_gp_mm", "max_gapp_mm"] {
      let call = format!(r#"also("{key}", mm(1))"#);
      let wrong = compile_call(gap, &call).unwrap_err();
      assert_eq!(
        wrong.at,
        Span {
          file: 0,
          line: 7,
          column: 5,
          length: call.len() as u32
        }
      );
      assert_eq!(wrong.text, format!("no number named {key}. Did you mean `max_gap_mm`?"));
    }
    let typo = r#"also("max_gip_mm", mm(1))"#;
    let unknown = r#"also("max_gip_mm", unknown)"#;
    assert_eq!(
      compile_call(gap, unknown).unwrap_err().text,
      "no number named max_gip_mm. Cannot determine the type of the second argument to `also`"
    );
    let count = compile_call(r#"AtMost("pins")"#, r#"also("pnis", 1)"#).unwrap_err();
    assert_eq!(count.text, "no number named pnis. Did you mean `pins`?");
    let check = "no number named max_gip_mm. Check the additional limits in `numbers`";
    for other in [
      r#"Input("max_gop_mm", Length)"#,
      r#"AtMost("max_gop_mm", Mass)"#,
      r#"AtMost("max_gop_mm", Length)"#,
    ] {
      let both = format!("{gap}, {other}");
      for call in [typo, unknown] {
        assert_eq!(compile_call(&both, call).unwrap_err().text, check, "{both}: {call}");
      }
    }
    assert_eq!(
      compile_call(r#"AtMost("max_width_mm", Length)"#, unknown)
        .unwrap_err()
        .text,
      check
    );
    for (numbers, call) in [
      (r#"Input("max_gap_mm", Length)"#, typo),
      (r#"AtMost("max_gap_mm", Mass)"#, typo),
      (r#"AtMost("max_gap_mm")"#, typo),
      (gap, r#"also("max_gip_mm", 1)"#),
      (gap, r#"also("max_gip_mm")"#),
      (gap, r#"also("max_tip_mm", mm(1))"#),
      (r#"AtMost("gaps", Length)"#, r#"also("gap", mm(1))"#),
      (gap, r#"setting("max_gip_mm", Length)"#),
    ] {
      let wrong = compile_call(numbers, call).unwrap_err();
      assert!(
        wrong.text.starts_with("no number named ") && !wrong.text.contains("Did you mean"),
        "{wrong}"
      );
    }
    wasmparser::validate(&compile_call(gap, r#"also("max_gap_mm", mm(1))"#).unwrap()).unwrap();
  }

  #[test]
  fn a_measurement_gets_only_what_the_schema_says() {
    let editions = json!({ "sag": "1" });
    for (line, wrong) in [
      ("sag(post)", "`sag` needs `times`"),
      ("sag(post, 1, 2)", "takes 2 values, and here are 3"),
      ("sag(post, time=2)", "has no `time`. Did you mean `times`?"),
      ("sag(post, 1, rope=post)", "`rope` is there twice"),
      ("sag(None, 1)", "`rope` takes Thing, and this is None"),
      ("sag(post, True)", "`times` takes int"),
      ("sag(post, 1.0)", "`times` takes int, and this is float"),
      (
        "sag(post, sag(post, 1))",
        "`times` takes int, and this is Length | None",
      ),
      ("spread([post], 1)", "write `2.0`"),
      ("spread(post, 1.0)", "a loop goes through a list"),
      ("spread([1], 1.0)", "`posts` takes several Post, and here are int"),
      ("spread((one for one in [post]), 1.0)", "put this in square brackets"),
      ("spread([post], 1.0)", "with which edition of `spread`"),
      ("total([1])", "write `2.0`"),
      ("total([True])", "`shares` takes several float, and here are bool"),
      ("own(post)", "only a schema adds a measurement"),
      ("near(post, post, mm(1))", "takes a kind of the schema first"),
      ("line_through([post])", "line_through takes places"),
      ("line_through([None])", "line_through takes places"),
      ("line_through(post.place(), post.place())", "write line_through(places)"),
      ("near(Line, post, mm(1))", "takes a kind of the schema first"),
      ("near(Post, None, mm(1))", "takes a place or a thing, and this is None"),
      ("near(Post, post, 1.0)", "Give the number a unit"),
      ("near(Post, post, within=mm(1))", "write `near(…, …, …)`"),
    ] {
      let said = asks(&format!("x = {line}"), &editions).unwrap_err();
      assert!(said.contains(wrong), "{line}: {said}");
    }
  }

  #[test]
  fn lines_lie_beside_the_code_and_do_not_change_it() {
    use wasmparser::{Operator, Parser, Payload};
    let words = "\
from kinds import Post
from loxodrome.rules import Length

def far(post: Post, other: Post) -> Length:
    \"\"\"How far.\"\"\"
    return post.place().distance_to(
        other.place(),
    )
";
    let kinds = "from loxodrome.rules import Point, Schema\n\nSCHEMA = Schema(\"some\", version=1)\n\n";
    let rule = format!(
      "from loxodrome.rules import AtMost, Length, Measured, mm, rule\nfrom kinds import Post\nfrom words import far\n\n{NOTE}\
def some(post: Post) -> Measured:
    most = mm(0)
    for _ in range(3):
        if far(post, post) > most:
            most = far(post, post)
        elif most == mm(0):
            most = mm(1)
    return Measured(most)
"
    );
    let kinds = kinds.to_owned() + KINDS.split_once("\n\n").unwrap().1;
    let files = [("rules.some", rule), ("kinds", kinds), ("words", words.to_owned())];
    let files = files.map(|(name, text)| (name.to_owned(), text));
    let said = read(&files, None).and_then(|world| declare::rule(&world)).unwrap().said;
    let said = json!({ "rule": said, "examples": [] });
    let without = compile(&files, &said, 1).unwrap_or_else(|wrong| panic!("{wrong}"));
    let with = compile_with_lines(&files, &said, 1).unwrap_or_else(|wrong| panic!("{wrong}"));
    wasmparser::validate(&with).unwrap();
    assert_eq!(with[..without.len()], without);

    let dwarf = gimli::Dwarf::load(|id| {
      let data = loxodrome_digest::module::section(&with, id.name()).unwrap_or_default();
      Ok::<_, gimli::Error>(gimli::EndianSlice::new(data, gimli::LittleEndian))
    });
    let dwarf = dwarf.unwrap();
    let unit = dwarf.unit(dwarf.units().next().unwrap().unwrap()).unwrap();
    let (program, _) = unit.line_program.clone().unwrap().sequences().unwrap();
    let mut rows = Vec::new();
    let mut all = unit.line_program.clone().unwrap().rows();
    while let Some((header, row)) = all.next_row().unwrap() {
      let file = row
        .file(header)
        .map(|file| dwarf.attr_string(&unit, file.path_name()).unwrap());
      let file = file.map_or_else(String::new, |file| file.to_string_lossy().into_owned());
      rows.push((row.address(), file, row.line().map_or(0, u64::from)));
    }
    assert!(
      program
        .header()
        .include_directories()
        .iter()
        .all(|one| dwarf.attr_string(&unit, *one).unwrap().slice() == b".")
    );

    // What each line calls or chooses, found again by the addresses.
    let (mut start, mut asked) = (0, Vec::new());
    for payload in Parser::new(0).parse_all(&with) {
      match payload.unwrap() {
        Payload::CodeSectionStart { unchecked_range, .. } => start = unchecked_range.start,
        Payload::CodeSectionEntry(body) => {
          for step in body.get_operators_reader().unwrap().into_iter_with_offsets() {
            let (step, at) = step.unwrap();
            if matches!(step, Operator::Call { .. } | Operator::If { .. }) {
              let row = rows.iter().rfind(|row| row.0 <= at - start).unwrap();
              asked.push((row.1.clone(), row.2));
            }
          }
        }
        _ => {}
      }
    }
    asked.sort_unstable();
    asked.dedup();
    // Line 0 is no line: the helpers of the compiler. A function counts its
    // steps where it begins.
    let rule = [0, 10, 12, 13, 14, 15, 17].map(|line| ("rules/some.py".to_owned(), line));
    let words = [4, 6, 7].map(|line| ("words.py".to_owned(), line));
    assert_eq!(asked, [&rule[..], &words[..]].concat());
  }
}
