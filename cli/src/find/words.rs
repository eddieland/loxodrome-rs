//! Rank a rule's own words and keep the line behind the score.

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::path::Path;

use serde_json::{Value, json};

use super::uses::Use;
use crate::explain::{limits, list};
use crate::schemas::{beside, text};
use crate::spelling::truthy;

const COMMON: [&str; 35] = [
  "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from", "how", "if", "in", "is", "it", "its",
  "of", "on", "or", "that", "the", "there", "this", "to", "was", "what", "where", "with", "not", "around", "every",
  "no", "between",
];

/// A line of the declaration or the settings.
#[derive(Clone)]
pub struct Line {
  field: &'static str,
  pub text: String,
  pub file: String,
  pub line: Option<usize>,
}

impl Line {
  pub fn json(&self) -> Value {
    json!({"field":self.field,"text":self.text,"file":self.file,"line":self.line})
  }

  fn weight(&self) -> f64 {
    match self.field {
      "title" => 4.0,
      "id" | "message" | "operation" => 3.0,
      "why" | "comment" => 2.0,
      _ => 1.0,
    }
  }
}

/// The helpers of the library. Modules without a `lox.calls` entry for
/// `incoming` still have it among their sites.
pub fn calls(section: &Value) -> BTreeSet<&str> {
  let mut names: BTreeSet<_> = list(section, "calls").iter().map(text).collect();
  let is_incoming = |site: &Value| site["word"] == "incoming" && site["via"] == "judge";
  if list(section, "sites").iter().any(is_incoming) {
    names.insert("incoming");
  }
  names
}

/// The same text as in the declaration, plus comments if the settings file is
/// beside the module.
pub fn lines(file: &str, section: &Value, schema: &str) -> Vec<Line> {
  let rule = &section["rule"];
  let settings = beside(file, "toml");
  let read = |name: &str| {
    let text = Path::new(name)
      .is_file()
      .then(|| fs::read_to_string(name).ok())
      .flatten();
    let text = text.unwrap_or_default().replace("\r\n", "\n").replace('\r', "\n");
    crate::spelling::lines(&text)
      .into_iter()
      .map(str::to_owned)
      .collect::<Vec<_>>()
  };
  let (author, shared) = (read(&settings), read(schema));
  let mut found = Vec::new();
  let mut add = |field, all: &str, source: Option<(&str, &[String])>| {
    for part in crate::spelling::lines(all)
      .into_iter()
      .map(str::trim)
      .filter(|part| !part.is_empty())
    {
      let place = source.and_then(|(name, lines)| Some((name, lines.iter().position(|raw| raw.contains(part))? + 1)));
      found.push(Line {
        field,
        text: part.to_owned(),
        file: place.map_or(file, |one| one.0).to_owned(),
        line: place.map(|one| one.1),
      });
    }
  };
  // A lowered helper can be invisible in the author's wording. Keep the
  // evidence separate from the title and from map dependencies.
  let helpers = calls(section);
  let calls = |name: &str| truthy(&section[name]) || helpers.contains(name);
  let title = text(&rule["text"]);
  if helpers.contains("incoming") {
    let what = "incoming follows reverse links in row order, including repeats";
    add("operation", what, None);
  }
  if calls("reachable") || pieces(title).any(|(word, _)| word.eq_ignore_ascii_case("reachable")) {
    let what = "reachable follows links downstream to connected things in breadth first order and excludes the start";
    add("operation", what, None);
  }
  if calls("in_order") {
    add("operation", "in_order: first by id, stable sort with ties by id", None);
  }
  add("id", text(&rule["id"]), None);
  for (n, part) in crate::spelling::lines(title).into_iter().enumerate() {
    add(if n == 0 { "title" } else { "message" }, part, None);
  }
  add("message", text(&rule["when"]), None);
  if section["format"] == 4 {
    // Reasons of a decision or a skip, and texts that the rule compares.
    for literal in list(section, "texts").iter().filter_map(Value::as_str) {
      add("message", literal, None);
    }
  }
  for example in list(section, "examples") {
    add("example", text(&example["name"]), None);
  }
  let limits = limits(rule);
  for item in limits.chain(list(rule, "ends")).chain(list(rule, "exceptions")) {
    let source = if truthy(&item["shared"]) {
      (schema, shared.as_slice())
    } else {
      (settings.as_str(), author.as_slice())
    };
    add("why", text(&item["why"]), Some(source));
  }
  for (n, raw) in author.iter().enumerate() {
    if let Some(comment) = comment(raw).map(str::trim).filter(|text| !text.is_empty()) {
      found.push(Line {
        field: "comment",
        text: comment.to_owned(),
        file: settings.clone(),
        line: Some(n + 1),
      });
    }
  }
  found
}

/// What follows the first `#` outside of a quoted text.
fn comment(raw: &str) -> Option<&str> {
  let mut rest = raw;
  while let Some(at) = rest.find(['"', '\'', '#']) {
    let (quote, after) = (rest.as_bytes()[at], &rest[at + 1..]);
    if quote == b'#' {
      return Some(after);
    }
    let mut skip = false;
    let end = after.bytes().position(|letter| {
      let end = letter == quote && !skip;
      skip = letter == b'\\' && quote == b'"' && !skip;
      end
    });
    // An open quote is only a letter.
    rest = end.map_or(after, |end| &after[end + 1..]);
  }
  None
}

/// Letters, digits and underscores in a row, each with what follows them.
fn pieces(text: &str) -> impl Iterator<Item = (&str, &str)> {
  let is_word = |letter: char| letter.is_alphanumeric() || letter == '_';
  let mut rest = text.trim_start_matches(move |letter| !is_word(letter));
  std::iter::from_fn(move || {
    if rest.is_empty() {
      return None;
    }
    let (word, after) = rest.split_at(rest.find(move |letter| !is_word(letter)).unwrap_or(rest.len()));
    let (between, next) = after.split_at(after.find(is_word).unwrap_or(after.len()));
    rest = next;
    Some((word, between))
  })
}

/// Case-fold, split identifiers and handle simple English inflections.
pub fn tokens(text: &str) -> BTreeSet<String> {
  let text = text.to_lowercase().replace('ß', "ss");
  let mut found = BTreeSet::new();
  let mut after_breadth = false;
  for (word, between) in pieces(&text) {
    // "breadth first" is not "first by id".
    let skip = after_breadth && word == "first";
    after_breadth = word == "breadth" && joins(between);
    if !skip {
      found.extend(
        word
          .split('_')
          .filter(|part| !part.is_empty() && !COMMON.contains(part))
          .map(stem),
      );
    }
  }
  found
}

/// [`tokens`] of a question about measurements. It keeps the method `between`
/// and recognises a count in names and descriptions.
pub fn terms(text: &str) -> BTreeSet<String> {
  let mut parts: Vec<(&str, &str)> = Vec::new();
  for (word, between) in pieces(text) {
    let is = |known: &str| word.eq_ignore_ascii_case(known);
    let after_how = parts
      .last()
      .is_some_and(|(word, between)| word.eq_ignore_ascii_case("how") && joins(between));
    if after_how && is("many") {
      parts.pop();
    }
    let known = [
      ("how_many", "count"),
      ("deep", "depth"),
      (if after_how { "many" } else { "" }, "count"),
    ];
    let known = known.into_iter().find(|(from, _)| is(from));
    parts.push((known.map_or(word, |known| known.1), between));
  }
  let mut found = tokens(&parts.iter().flat_map(|part| [part.0, part.1]).collect::<String>());
  let has_between = pieces(text).any(|(word, _)| word.eq_ignore_ascii_case("between"));
  found.extend(has_between.then(|| "between".to_owned()));
  found
}

/// Whether two words with this between them can be a phrase.
fn joins(between: &str) -> bool {
  !between.is_empty() && between.chars().all(|one| one.is_whitespace() || one == '-')
}

fn stem(word: &str) -> String {
  let mut word: Vec<char> = word.chars().collect();
  let ends = |word: &[char], endings: &[&str]| {
    let same = |ending: &&str| word.ends_with(&ending.chars().collect::<Vec<_>>());
    endings.iter().any(same)
  };
  if word.len() > 4 && ends(&word, &["ies", "ied"]) {
    word.truncate(word.len() - 3);
    word.push('y');
    return word.into_iter().collect();
  }
  if word.len() > 4 && ends(&word, &["sses", "ches", "shes", "xes"]) {
    word.truncate(word.len() - 2);
  } else if word.len() > 3 && ends(&word, &["s"]) && !ends(&word, &["ss", "us"]) {
    word.pop();
  }
  if word.len() > 5 && ends(&word, &["ing"]) && word != ['s', 'w', 'i', 'n', 'g'] {
    word.truncate(word.len() - 3);
  } else if word.len() > 4 && ends(&word, &["ed"]) {
    word.truncate(word.len() - 2);
  }
  if word.len() > 3 && ends(&word, &["pp", "nn", "tt"]) {
    word.pop();
  }
  if word.len() > 4 && ends(&word, &["e"]) {
    word.pop();
  }
  word.into_iter().collect()
}

/// `sum(numbers)`, which Python compensates for rounding.
fn sum(numbers: impl Iterator<Item = f64>) -> f64 {
  let (mut total, mut lost) = (0.0f64, 0.0);
  for number in numbers {
    let next = total + number;
    lost += if total.abs() >= number.abs() {
      (total - next) + number
    } else {
      (number - next) + total
    };
    total = next;
  }
  total + lost
}

/// `round(number, 5)`
pub fn rounded(number: f64) -> f64 {
  format!("{number:.5}").parse().unwrap_or(number)
}

/// A rare word counts more. Ten similar names of examples count only once.
pub struct Corpus {
  documents: HashMap<String, Vec<(Line, BTreeSet<String>)>>,
  weight: HashMap<String, f64>,
}

impl Corpus {
  pub fn new(documents: Vec<(String, Vec<Line>)>) -> Self {
    let split = |lines: Vec<Line>| lines.into_iter().map(|line| (tokens(&line.text), line));
    let documents: HashMap<_, Vec<_>> = documents
      .into_iter()
      .map(|(id, lines)| (id, split(lines).map(|(words, line)| (line, words)).collect()))
      .collect();
    let mut counts: HashMap<String, usize> = HashMap::new();
    for lines in documents.values() {
      let words: BTreeSet<_> = lines.iter().flat_map(|one| &one.1).collect();
      for word in words {
        *counts.entry(word.clone()).or_default() += 1;
      }
    }
    let all = (1 + documents.len()) as f64;
    let weight = counts
      .into_iter()
      .map(|(word, count)| (word, 1.0 + (all / (1 + count) as f64).ln()));
    Self {
      weight: weight.collect(),
      documents,
    }
  }

  /// Best supporting line first, with some credit for other words elsewhere.
  pub fn search(&self, query: &str, rule: &str) -> Option<(f64, &Line)> {
    let terms = tokens(query);
    let weigh = |words: &BTreeSet<&String>| sum(words.iter().map(|word| self.weight[*word]));
    let (mut best, mut matched, mut seen) = (0.0, None, BTreeSet::new());
    for (line, words) in &self.documents[rule] {
      let hits: BTreeSet<_> = words.intersection(&terms).collect();
      if hits.is_empty() {
        continue;
      }
      let mut score = weigh(&hits) * line.weight();
      seen.extend(hits);
      if query.to_lowercase() == line.text.to_lowercase() {
        score *= 2.0;
      }
      if score > best {
        (best, matched) = (score, Some(line));
      }
    }
    matched.map(|line| (rounded(best + weigh(&seen)), line))
  }

  /// The most prominent occurrence of each stem.
  fn vector(&self, rule: &str) -> BTreeMap<String, f64> {
    let mut found: BTreeMap<String, f64> = BTreeMap::new();
    for (line, words) in &self.documents[rule] {
      for word in words {
        let score = found.entry(word.clone()).or_default();
        *score = score.max(self.weight[word] * line.weight());
      }
    }
    found
  }

  /// A word as the author wrote it.
  fn spelling(&self, rule: &str, wanted: &str) -> String {
    let mut lines: Vec<_> = self.documents[rule]
      .iter()
      .filter(|one| one.1.contains(wanted))
      .collect();
    lines.sort_by(|one, other| other.0.weight().total_cmp(&one.0.weight()));
    for (line, _) in lines {
      let words = pieces(&line.text).flat_map(|(word, _)| word.split('_'));
      let mut words = words.filter(|word| stem(&word.to_lowercase()) == wanted);
      if let Some(word) = words.next() {
        return word.to_owned();
      }
    }
    wanted.to_owned()
  }
}

/// Weighted overlap, with the strongest evidence in each dimension.
pub struct Similarity {
  use_score: f64,
  word_score: f64,
  uses: Vec<String>,
  words: Vec<String>,
}

impl Similarity {
  /// Compare to the draft, even if an existing rule has the same id.
  pub fn new(corpus: &Corpus, draft: &[Use], facts: &[Use], other: &str) -> Self {
    let (use_score, uses) = overlap(&features(draft), &features(facts));
    let (word_score, words) = overlap(&corpus.vector(""), &corpus.vector(other));
    Self {
      use_score,
      word_score,
      uses,
      words: words.iter().map(|word| corpus.spelling(other, word)).collect(),
    }
  }

  /// A shared operation is a stronger clue than a repeated phrase.
  pub fn score(&self) -> f64 {
    rounded(0.6 * self.use_score + 0.4 * self.word_score)
  }

  pub fn reason(&self) -> String {
    let said = |verb: &str, all: &[String]| {
      let most = &all[..all.len().min(3)];
      (!all.is_empty()).then(|| format!("both {verb} {}", most.join(", ")))
    };
    let parts = [said("use", &self.uses), said("say", &self.words)];
    parts.into_iter().flatten().collect::<Vec<_>>().join(" / ")
  }

  pub fn json(&self) -> Value {
    json!({"use_score":self.use_score,"word_score":self.word_score,"uses":self.uses,"words":self.words})
  }
}

fn features(facts: &[Use]) -> BTreeMap<String, f64> {
  let mut found = BTreeMap::new();
  for one in facts {
    let (name, weight) = match one.what {
      "field" | "link" => {
        let column = one.name.split_once('.').map(|name| name.1);
        if one.direction == "reverse" && one.path.last().map(String::as_str) != column {
          continue; // backing column of the reverse link
        }
        let weight = if one.via == "drawing or pin" { 0.5 } else { 3.0 };
        (one.name.clone(), weight)
      }
      "search" => (format!("{}({})", one.name, one.target), 3.0),
      "judge" | "height" | "measure" | "text" => (format!("{} {}", one.what, one.name), 2.0),
      "limit" | "report" => (format!("{} {}", one.what, one.name), 1.0),
      _ => continue,
    };
    found.insert(name, weight);
  }
  found
}

/// Weighted Jaccard. One rule asking ten more questions is a weaker match.
fn overlap(one: &BTreeMap<String, f64>, other: &BTreeMap<String, f64>) -> (f64, Vec<String>) {
  let of = |all: &BTreeMap<String, f64>, key: &str| all.get(key).copied().unwrap_or_default();
  let least = |key: &str| of(one, key).min(of(other, key));
  let mut common: Vec<_> = one.keys().filter(|key| other.contains_key(*key)).cloned().collect();
  common.sort_by(|a, b| least(b).total_cmp(&least(a)).then_with(|| a.cmp(b)));
  let shared = sum(common.iter().map(|key| least(key)));
  let all: BTreeSet<_> = one.keys().chain(other.keys()).collect();
  let total = sum(all.into_iter().map(|key| of(one, key).max(of(other, key))));
  let score = if total > 0.0 { rounded(shared / total) } else { 0.0 };
  (score, common)
}

#[cfg(test)]
mod tests {
  use super::{comment, terms, tokens};

  #[test]
  fn comments_outside_of_quotes() {
    assert_eq!(comment(r#"why = "No. #3 \" # in" # here"#), Some(" here"));
    assert_eq!(comment("a = '#' 'it"), None);
    assert_eq!(comment("it's # it"), Some(" it"));
  }

  #[test]
  fn words_of_a_question() {
    let all = |words: &[&str]| words.iter().map(|word| (*word).to_owned()).collect();
    assert_eq!(
      tokens("Breadth-first by the swings_edges"),
      all(&["breadth", "edge", "swing"])
    );
    assert_eq!(terms("How many posts between"), all(&["between", "count", "post"]));
    assert_eq!(terms("how, many deep"), all(&["depth", "many"]));
  }
}
