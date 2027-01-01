//! `find`: compiled rules by use or wording, and measurements by what they do.

mod measurements;
mod query;
mod uses;
mod words;

use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};

use clap::ArgMatches;
use loxodrome_host::Measures;
use serde_json::{Value, json};

use self::measurements::{Examples, Measurement, remember, search};
use self::query::{Query, Terms};
use self::uses::{Use, When, dependencies, inventory};
use self::words::{Corpus, Line, Similarity, lines, terms};
use crate::envelope::Answer;
use crate::files::Files;
use crate::folder::join;
use crate::format::{Format, Mode};
use crate::outcome::{Done, Failure};
use crate::outside::Outside;
use crate::schemas::{Schema, rules, sections, text};
use crate::spelling::{Dump, lines as split, path, quoted, shell};

const LIMITS: &str =
  "Possible uses include computed operands, drawing pins and ambiguous paths. No map or external profile was run.";
/// Rules that `--like` names.
const NEAREST: usize = 5;

struct Call {
  folder: String,
  terms: Vec<String>,
  /// The query as it was given to `--words`.
  words: Option<String>,
  /// The same with the terms that belong to the question.
  question: String,
  measurements: bool,
  unused: bool,
  only: bool,
  filters: bool,
  /// The name of a measurement, if the only term can be one.
  exact: Option<String>,
  reference: Option<String>,
}

struct Hit {
  id: String,
  title: String,
  file: String,
  line: Option<usize>,
  reason: String,
  score: Option<f64>,
  similarity: Option<Similarity>,
  excerpt: Option<Line>,
  matches: Vec<Use>,
  uses: Vec<Use>,
}

pub fn run(given: &ArgMatches, format: &Format, outside: &mut Outside) -> Result<Done, Failure> {
  let word = |name: &str| given.get_one::<String>(name).cloned();
  let all = |name: &str| -> Vec<String> {
    let all = given.get_many::<String>(name);
    all.into_iter().flatten().cloned().collect()
  };
  let like = word("like").map(|file| path(&file));
  let folder = match (word("folder"), &like) {
    (Some(folder), _) => path(&folder),
    (None, None) => return Err("give a rule folder or --like RULE".to_owned().into()),
    (None, Some(like)) => above(like),
  };
  if !Path::new(&folder).is_dir() {
    return Err(format!("give a folder with a schema, got {folder}").into());
  }
  let schema = schema_at(&folder)?;
  let terms_ = Terms {
    all: all("terms"),
    any: all("any"),
    only: all("only"),
    without: all("without"),
  };
  let mut call = Call {
    terms: terms_.all.clone(),
    words: word("words"),
    question: word("words").unwrap_or_default(),
    measurements: given.get_flag("measurements"),
    unused: given.get_flag("unused"),
    only: !terms_.only.is_empty(),
    filters: !(terms_.any.is_empty() && terms_.only.is_empty() && terms_.without.is_empty()),
    exact: None,
    reference: None,
    folder,
  };
  let query = Query::new(&schema, terms_)?;
  if call.question.split_whitespace().count() == 1 {
    let plain = call.terms.iter().take_while(|term| !term.contains([':', '.']));
    for term in plain {
      call.question += &format!(" {term}");
    }
  }
  if call.words.is_some() && terms(&call.question).is_empty() {
    return Err("give --words some words to search for".to_owned().into());
  }
  if let Some(like) = like {
    call.reference = Some(reference(&call.folder, &like)?);
  }
  call.exact = call.exact();
  let found = call.search(&schema, &query)?;
  if format.mode == Mode::Json {
    let data = found.json().as_object().cloned().unwrap_or_default();
    return Ok(Done::Answer(Box::new(Answer {
      data,
      ..Answer::default()
    })));
  }
  let text = if format.is_local() {
    let spaced = Dump {
      spaced: true,
      ..Dump::default()
    };
    spaced.text(&found.json()) + "\n"
  } else {
    call.lines(&found)
  };
  outside.print(&text)?;
  Ok(Done::Printed(0))
}

/// The folder of a rule in `rules`, or the one that it lies in.
fn above(like: &str) -> String {
  let file = Path::new(like).canonicalize().ok().filter(|file| file.is_file());
  let folder = file.and_then(|file| file.parent().map(Path::to_owned));
  let folder = folder
    .or_else(|| std::env::current_dir().ok())
    .unwrap_or_else(|| PathBuf::from("."));
  let folder = if folder.ends_with("rules") {
    folder.parent().unwrap_or(&folder)
  } else {
    &folder
  };
  folder.display().to_string()
}

fn schema_at(folder: &str) -> Result<Schema, Failure> {
  let has = |name: &str| Path::new(&join(folder, name)).is_file();
  if !has("schema.toml") && has("schema.json") {
    Schema::compiled(folder)
  } else {
    Ok(Schema::open(folder)?)
  }
}

/// Whether a file is the one with this resolved name, or a link to it.
fn is_same(file: &str, resolved: &str) -> bool {
  Path::new(file)
    .canonicalize()
    .is_ok_and(|file| file == Path::new(resolved))
}

fn reference(folder: &str, like: &str) -> Result<String, Failure> {
  let inside = |folder: &str| Path::new(folder).join(like);
  let options = [PathBuf::from(like), inside(folder), inside(&join(folder, "rules"))];
  let file = options
    .into_iter()
    .find(|file| file.is_file())
    .and_then(|file| file.canonicalize().ok());
  let file = file
    .ok_or_else(|| format!("no rule file {like}"))?
    .display()
    .to_string();
  if file.ends_with(".wasm") {
    Ok(file)
  } else {
    Err(Failure::source(like, folder))
  }
}

struct Found {
  /// How many rules were searched.
  count: usize,
  hits: Vec<Hit>,
  measurements: Vec<Measurement>,
  unused: Vec<Use>,
  /// Files that were not searched.
  left: Option<Value>,
  /// Sources that stand for the module beside them without an id to read.
  unread: Option<Value>,
}

impl Found {
  fn json(&self) -> Value {
    let hits = self.hits.iter().map(|hit| {
      let uses = |all: &[Use]| all.iter().map(Use::json).collect::<Vec<_>>();
      json!({"id":hit.id,"title":hit.title,"file":hit.file,"line":hit.line,"reason":hit.reason,"score":hit.score,
        "similarity":hit.similarity.as_ref().map(Similarity::json),"excerpt":hit.excerpt.as_ref().map(Line::json),
        "matches":uses(&hit.matches),"uses":uses(&hit.uses)})
    });
    let mut all = json!({"format":1,"rules":hits.collect::<Vec<_>>(),
      "measurements":self.measurements.iter().map(Measurement::json).collect::<Vec<_>>(),
      "unused":self.unused.iter().map(Use::json).collect::<Vec<_>>(),"limitations":LIMITS});
    if let Some(left) = &self.left {
      all["left_out"] = left.clone();
    }
    if let Some(unread) = &self.unread {
      all["unread_ids"] = unread.clone();
    }
    all
  }
}

impl Call {
  /// Only a single term can be the exact name of a measurement.
  fn exact(&self) -> Option<String> {
    let [term] = &self.terms[..] else { return None };
    if self.filters || self.unused || self.measurements || self.reference.is_some() || !self.question.is_empty() {
      return None;
    }
    match term.rsplit_once(':').unwrap_or(("", term)) {
      ("text", name) => Some(format!("text_{name}")),
      ("" | "measure" | "search", name) => Some(name.to_owned()),
      _ => None,
    }
  }

  fn search(&self, schema: &Schema, query: &Query) -> Result<Found, Failure> {
    let files = Files::of(&self.folder)?;
    let (mut entries, draft) = self.entries(schema, &files)?;
    let id = |section: &Value| text(&section["rule"]["id"]).to_owned();
    let mut searched: Vec<_> = entries
      .iter()
      .map(|(file, section)| (file.clone(), id(section)))
      .collect();
    if let Some((reference, section)) = &draft {
      // It was resolved before, and can be a link in this folder.
      let same = files.all.iter().filter(|file| is_same(file, reference));
      searched.extend(same.map(|file| (file.clone(), id(section))));
    }
    let left = files.left_out(&searched, None, false);
    let unread = files.unread_ids(&searched);
    let has_words = self.words.as_ref().is_some_and(|words| !words.is_empty());
    let mut corpus = None;
    let mut draft_uses = None;
    if has_words || draft.is_some() {
      let mut documents = Vec::new();
      if let Some((file, section)) = &draft {
        documents.push((String::new(), lines(file, section, &schema.file)));
        draft_uses = Some(dependencies(schema, file, section)?);
      }
      for (file, section) in &entries {
        let id = text(&section["rule"]["id"]).to_owned();
        documents.push((id, lines(file, section, &schema.file)));
      }
      corpus = Some(Corpus::new(documents));
    }
    let wants_measurements = has_words || self.measurements || self.exact.is_some();
    let (mut hits, mut examples, mut used) = (Vec::new(), Examples::new(), HashSet::new());
    let count = entries.len();
    for (file, section) in entries.drain(..) {
      let facts = dependencies(schema, &file, &section)?;
      if self.unused {
        for fact in facts.iter().filter(|fact| fact.what == "kind" || fact.is_column()) {
          if fact.what == "kind" {
            used.extend(query.related[&fact.name].iter().cloned());
          }
          used.insert(fact.name.clone());
        }
        continue;
      }
      if wants_measurements {
        remember(&mut examples, schema, &section);
      }
      if self.measurements {
        continue;
      }
      let compared = corpus.as_ref().map(|corpus| (corpus, draft_uses.as_deref()));
      if let Some(matched) = query.select(&facts) {
        hits.extend(self.hit(file, &section["rule"], matched, facts, compared));
      }
    }
    hits.sort_by(|one, other| {
      let score = |hit: &Hit| hit.score.unwrap_or_default();
      score(other).total_cmp(&score(one)).then_with(|| one.id.cmp(&other.id))
    });
    if draft_uses.is_some() {
      hits.truncate(NEAREST);
    }
    let mut unused = Vec::new();
    if self.unused {
      unused = inventory(schema);
      unused.retain(|one| !used.contains(&one.name) && query.includes(one));
    }
    let mut measurements = Vec::new();
    if wants_measurements {
      measurements = search(schema, &self.question, &examples);
      measurements.retain(|word| self.exact.as_ref().is_none_or(|exact| word.name == *exact));
    }
    Ok(Found {
      count,
      hits,
      measurements,
      unused,
      left,
      unread,
    })
  }

  /// The rules of `rules/` or of the flat folder that lox compile wrote, and
  /// the one that `--like` names.
  fn entries(&self, schema: &Schema, files: &Files) -> Result<(Vec<Entry>, Option<Entry>), Failure> {
    let mut modules = rules(&self.folder, files)?;
    if modules.is_empty() {
      modules = files
        .all
        .iter()
        .filter(|file| file.ends_with(".wasm"))
        .cloned()
        .collect();
    }
    let (mut own, mut extra) = (Vec::new(), Vec::new());
    for file in modules {
      let bytes = fs::read(&file).map_err(|error| Failure::file(&error, &file))?;
      // A flat build has the measurements beside the rules.
      if Measures::said_in(&bytes).1.is_empty() {
        own.push(file);
      } else {
        extra.push(bytes);
      }
    }
    let mut draft = None;
    if let Some(reference) = &self.reference {
      own.retain(|file| !is_same(file, reference));
      // It can be a draft that still has the id of another rule.
      draft = sections(schema, std::slice::from_ref(reference), &extra, true)?.pop();
    }
    Ok((sections(schema, &own, &extra, true)?, draft))
  }

  fn hit(
    &self,
    file: String,
    rule: &Value,
    matches: Vec<Use>,
    uses: Vec<Use>,
    corpus: Option<(&Corpus, Option<&[Use]>)>,
  ) -> Option<Hit> {
    let id = text(&rule["id"]).to_owned();
    let title = split(text(&rule["text"]))
      .first()
      .map_or(id.clone(), |line| (*line).to_owned());
    let mut reasons = reasons(&matches, self.only);
    let mut hit = Hit {
      id,
      title,
      file,
      line: None,
      reason: String::new(),
      score: None,
      similarity: None,
      excerpt: None,
      matches,
      uses,
    };
    match corpus {
      Some((corpus, Some(draft))) => {
        let similarity = Similarity::new(corpus, draft, &hit.uses, &hit.id);
        hit.score = Some(similarity.score()).filter(|score| *score > 0.0);
        hit.score?;
        reasons.insert(0, similarity.reason());
        hit.similarity = Some(similarity);
      }
      Some((corpus, None)) => {
        let (score, line) = corpus.search(self.words.as_deref().unwrap_or_default(), &hit.id)?;
        hit.score = Some(score);
        hit.file.clone_from(&line.file);
        hit.line = line.line;
        reasons.insert(0, line.text.clone());
        hit.excerpt = Some(line.clone());
      }
      None => {}
    }
    hit.reason = reasons.join(" / ");
    if hit.reason.is_empty() {
      hit.reason.clone_from(&hit.title);
    }
    Some(hit)
  }

  fn lines(&self, found: &Found) -> String {
    let mut out = Vec::new();
    let has_words = self.words.as_ref().is_some_and(|words| !words.is_empty());
    let at = |file: &str, line: Option<String>| line.map_or(file.to_owned(), |line| format!("{file}:{line}"));
    if !found.unused.is_empty() {
      let rows = found.unused.iter().map(|one| {
        let line = one.line.map(|line| line.to_string());
        [one.name.clone(), one.what.to_owned(), at(&one.file, line)]
      });
      table(&mut out, ["NAME", "UNUSED", "OPEN"], rows.collect());
    }
    if !found.hits.is_empty() {
      let rows = found.hits.iter().map(|hit| {
        let line = hit.line.map(|line| line.to_string());
        [hit.id.clone(), hit.reason.clone(), at(&hit.file, line)]
      });
      table(&mut out, ["RULE", "WHY", "OPEN"], rows.collect());
    }
    let folder = shell(&[&self.folder]);
    let question = quoted(&self.question);
    if !found.measurements.is_empty() {
      out.push("MEASUREMENTS".into());
      if has_words {
        out.push("  closest matches, read what each does".into());
      }
      for word in &found.measurements {
        let source = if word.source == "measures/" {
          "kinds.py (custom, measures/)"
        } else {
          word.source
        };
        let rule = word
          .rule
          .as_ref()
          .map_or(String::new(), |rule| format!("  Rule: {rule}"));
        out.push(format!("  {}  [{source}]", word.signature));
        out.push(format!("    {}", word.about));
        out.push(format!(
          "    Unit: {}  Kinds: {}{rule}",
          word.unit,
          word.kinds.join(", ")
        ));
      }
    } else if has_words && !found.hits.is_empty() {
      out.push(format!(
        "No matching measurements for {question}. Try lox find {folder} --measurements."
      ));
    }
    if found.hits.is_empty() && found.unused.is_empty() && found.measurements.is_empty() {
      self.nothing(&mut out, found.count, &folder, &question);
    }
    for warning in [&found.left, &found.unread].into_iter().flatten() {
      out.push(format!("Warning · {}", text(&warning["why"])));
    }
    out.join("\n") + "\n"
  }

  fn nothing(&self, out: &mut Vec<String>, count: usize, folder: &str, question: &str) {
    let reference = self.reference.as_ref().and_then(|file| Path::new(file).file_name());
    let reference = reference.map(|name| name.to_string_lossy().into_owned());
    out.push(match &reference {
      Some(name) if count == 0 => format!("No other rules in {} to compare with {name}.", self.folder),
      _ if count == 0 && !self.unused => format!(
        "No rules to search in '{}'. Check the folder or add the first rule under rules/.",
        self.folder
      ),
      _ => "No matches.".into(),
    });
    out.push(if !self.question.is_empty() {
      if count > 0 {
        format!("Searched {count} rules and the measurements in {folder} for {question}.")
      } else {
        format!("No matching measurements for {question} in {folder}.")
      }
    } else if self.unused {
      format!("Checked kinds, fields and links against {count} rules in {folder}.")
    } else {
      let scope = if self.exact.is_some() {
        " and measurement names"
      } else {
        ""
      };
      let filters = if self.terms.is_empty() {
        reference.unwrap_or_else(|| "the given filters".into())
      } else {
        self.terms.join(" ")
      };
      format!("Searched {count} rules{scope} in {folder} for {filters}.")
    });
    out.push(format!(
      "Try fewer terms or list available words with lox find {folder} --measurements."
    ));
  }
}

/// A module and what it says.
type Entry = (String, Value);

fn table(out: &mut Vec<String>, columns: [&str; 3], mut rows: Vec<[String; 3]>) {
  rows.insert(0, columns.map(str::to_owned));
  let widest = |n: usize| rows.iter().map(|row| row[n].chars().count()).max().unwrap_or_default();
  let (first, second) = (widest(0), widest(1).min(72));
  let line = |[a, b, c]: &[String; 3]| format!("{a:<first$}  {b:<second$}  {c}");
  out.extend(rows.iter().map(line));
}

fn when(when: When) -> &'static str {
  match when {
    When::Always => "always",
    When::Branch => "on a branch",
    When::Possible | When::Unused => "possible",
  }
}

fn unique(all: impl Iterator<Item = String>) -> Vec<String> {
  let mut seen = HashSet::new();
  all.filter(|one| seen.insert(one.clone())).collect()
}

/// A sample path for a cycle. Every route stays in the matches.
fn reasons(matches: &[Use], only: bool) -> Vec<String> {
  if only {
    let mut inputs: Vec<(When, Vec<String>)> = Vec::new();
    for one in matches.iter().filter(|one| one.is_column() && !one.on.is_empty()) {
      match inputs.iter_mut().find(|group| group.0 == one.when) {
        Some(group) => group.1.push(one.name.clone()),
        None => inputs.push((one.when, vec![one.name.clone()])),
      }
    }
    if !inputs.is_empty() {
      let inputs = inputs.into_iter();
      let said = |(on, names): (_, Vec<String>)| format!("{} ({})", unique(names.into_iter()).join(", "), when(on));
      return inputs.map(said).collect();
    }
  }
  let mut seen = HashSet::new();
  let samples = matches
    .iter()
    .filter(|one| seen.insert((one.what, &one.name, one.direction, one.path.len() <= 2)));
  let mut reasons = unique(samples.map(reason));
  if reasons.len() > 2 {
    let more = reasons.len() - 2;
    reasons.truncate(2);
    reasons.push(format!("+{more} more"));
  }
  reasons
}

fn reason(one: &Use) -> String {
  let path = one.path.join(" -> ");
  let place = if path.is_empty() { &one.name } else { &path };
  let mut said = match one.what {
    "link" => format!("{place} ({})", one.direction),
    "judge" => format!("judges {place}"),
    "kind" if one.via == "judgement" => format!("judges {place}"),
    "report" => format!("can report on {place}"),
    "field" | "height" | "geometry" => format!("can read {place}"),
    "kind" | "search" => place.clone(),
    what => format!("{what} {place}"),
  };
  if !matches!(one.via.as_str(), "judge" | "judgement") && !matches!(one.what, "setting" | "limit") {
    said += &format!(" via {}", one.via);
  }
  format!("{said} ({})", when(one.when))
}
