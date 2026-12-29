//! Advice about measured lengths. Only the rule body is interesting here.
//! Keep this separate from checking and code generation so that an uncertain
//! inference can never reject a rule or alter the bytes that a host sees.

mod rust;

use std::collections::{HashMap, HashSet};

use serde_json::{Value, json};
use toml::de::DeTable;

use crate::ast::{Do, Expr, Kind};
use crate::{LONGEST, parse, tree};

/// Inspect Python or Rust source, or the TypeScript reader's JSON tree
/// with its accompanying declaration. Settings are the adjacent TOML.
/// Each result gives a code, a one-based line, an explanation and a repair.
/// Only L003 points into the settings. No judge or example is run.
///
/// # Errors
/// The input cannot be read or there is no recognisable rule function.
pub fn inspect(language: &str, input: &str, settings: &str) -> Result<Vec<Value>, String> {
  if language != "ts" && input.len() > LONGEST {
    return Err("this file is too long for a rule".into());
  }
  let table = DeTable::parse(settings).map_err(|e| e.to_string())?;
  let mut check = Check {
    table: table.get_ref(),
    language,
    names: HashMap::new(),
    found: Vec::new(),
    limit: None,
    exact: false,
  };
  match language {
    "rs" => rust::read(input, &mut check)?,
    "py" | "ts" => check.shared(input, language == "ts")?,
    _ => return Err("give a Python, TypeScript or Rust rule".into()),
  }
  check.metres(settings);
  Ok(check.found)
}

struct Check<'a> {
  table: &'a DeTable<'a>,
  language: &'a str,
  exact: bool,
  names: HashMap<String, Fact>,
  found: Vec<Value>,
  limit: Option<String>,
}

#[derive(Clone, Debug, Default)]
enum Fact {
  #[default]
  Unknown,
  Number(f64),
  Text(String),
  Literal(f64, String),
  Reading(u32),
  Count(String),
  Rounded(String),
  Pin(u32),
  Setting(String),
}

impl Fact {
  fn call(name: &str, owner: Self, args: &[Self], line: u32) -> Self {
    use Fact::*;
    match (name, owner, args) {
      ("distance_to" | "length" | "height_at" | "left_of" | "length_before" | "border_distance", _, _) => Reading(line),
      ("setting", _, [Text(name), ..]) => Setting(name.clone()),
      ("nearest", _, _) => Pin(line),
      ("abs", Reading(at), _) => Reading(at),
      ("abs", _, [Reading(at)]) => Reading(*at),
      ("count", Reading(_), [Text(unit)]) => Count(unit.clone()),
      ("rounded", Reading(_), [Text(unit)]) => Rounded(unit.clone()),
      ("round", Count(unit), []) => Rounded(unit),
      ("round", _, [Count(unit)]) => Rounded(unit.clone()),
      ("mm" | "meters", _, [Rounded(unit)]) => Rounded(unit.clone()),
      ("mm", _, [Number(n)]) => Literal(*n, "mm".into()),
      ("meters", _, [Number(n)]) => Literal(*n, "m".into()),
      ("Length", _, [Number(n), Text(unit)]) => Literal(*n, unit.clone()),
      _ => Unknown,
    }
  }
}

fn whole(value: &toml::de::DeValue<'_>) -> Option<i64> {
  let n = value.as_integer()?;
  if n.radix() != 10 {
    return None;
  }
  n.as_str().replace('_', "").parse().ok()
}

impl Check<'_> {
  fn say(&mut self, code: &str, line: u32, message: String, fix: &str) {
    self
      .found
      .push(json!({"code": code, "line": line, "message": message, "fix": fix}));
  }

  fn example(&self) -> Option<(i64, &str)> {
    let name = self.limit.as_ref()?;
    let unit = name.rsplit_once('_')?.1;
    Some((whole(self.table.get(name.as_str())?.get_ref())?, unit))
  }

  fn edge(&self, peer: &Fact, unit: &str) -> Option<f64> {
    match peer {
      Fact::Literal(n, u) if u == unit => Some(*n),
      Fact::Setting(name) if name.rsplit_once('_')?.1 == unit => {
        let inputs = self.table.get("numbers")?.get_ref().as_table()?;
        let entry = inputs.get(name.as_str())?.get_ref().as_table()?;
        whole(entry.get("value")?.get_ref()).map(|n| n as f64)
      }
      _ => None,
    }
  }

  fn compare(&mut self, line: u32, equal: bool, a: Fact, b: Fact) {
    use Fact::*;
    match (a, b) {
      (Rounded(unit), peer) | (peer, Rounded(unit)) => {
        let why = match self.edge(&peer, &unit) {
          Some(n) if n.fract() == 0. => format!("{} {unit} and {} {unit} both round to {n} {unit}.", n - 0.4, n + 0.4),
          _ => format!("The reading can move by 0.5 {unit}."),
        };
        self.say(
          "L002",
          line,
          format!("Rounding before comparison can change the result. {why}"),
          "Compare the original length, or return it for the engine to round.",
        )
      }
      (Reading(first), Reading(second)) if equal => {
        let why = match self.example() {
          Some((n, unit)) => format!(
            "{n} and {} {unit} differ even if both display as {n} {unit}.",
            n as f64 + 0.001
          ),
          None => "A difference of just 1 µm breaks the tie.".into(),
        };
        self.say(
          "L004",
          line,
          format!("Exact equality of readings from lines {first} and {second} is fragile. {why}"),
          "Return their absolute difference and declare the allowed tolerance as a maximum.",
        )
      }
      (Reading(_), Literal(n, unit)) | (Literal(n, unit), Reading(_)) if n > 0. => self.say(
        "L001",
        line,
        format!("The rule compares a measured length with {n} {unit} in code. Profiles cannot change this threshold."),
        "Return the length for a declared limit, or declare a named input for this filter.",
      ),
      _ => {}
    }
  }

  fn distance(&mut self, line: u32, a: Fact, b: Fact) {
    if let (Fact::Pin(origin), _) | (_, Fact::Pin(origin)) = (a, b) {
      let edge = self
        .example()
        .map(|(n, unit)| format!(" near {n} {unit}"))
        .unwrap_or_default();
      let direct = match self.language {
        "ts" => "place.distanceTo(line)",
        "rs" => "place.distance_to(line)?",
        _ => "place.distance_to(line)",
      };
      self.say(
        "L005",
        line,
        format!("Remeasuring to the pin from line {origin} can change clearance{edge}. The grid step can be 0.11 mm."),
        &format!("For clearance use {direct}. Keep nearest for display."),
      );
    }
  }

  fn metres(&mut self, text: &str) {
    let table = self.table;
    let Some(name) = self.limit.as_deref().filter(|n| !self.exact && n.ends_with("_m")) else {
      return;
    };
    if table
      .get("comparison")
      .and_then(|v| v.get_ref().as_table())
      .and_then(|t| t.get(name))
      .and_then(|v| v.get_ref().as_str())
      == Some("exact")
    {
      return;
    }
    if let Some(value) = table.get(name)
      && let Some(n) = whole(value.get_ref())
    {
      let line = text[..value.span().start].lines().count() as u32;
      self.say(
        "L003",
        line,
        format!("{name} rounds to metres. {} m reads as {n} m.", n as f64 + 0.4),
        &format!(
          "For finer steps rename the limit to {name}m = {} in code and settings and rescale overrides, or declare exact comparison.",
          i128::from(n) * 1000
        ),
      );
    }
  }

  fn shared(&mut self, input: &str, script: bool) -> Result<(), String> {
    let file = if script {
      let data: Value = serde_json::from_str(input).map_err(|e| e.to_string())?;
      let limit = &data["limit"];
      if limit["of"] == "Length" {
        self.exact = limit["exact"] == true;
        self.limit = limit["name"].as_str().map(str::to_owned);
      }
      tree::file(&data["files"][0], 0)?
    } else {
      parse::parse(&input.replace("\r\n", "\n"), 0).map_err(|e| e.to_string())?
    };
    let judge = file
      .inside
      .functions
      .iter()
      .find(|f| {
        if script {
          f.name == tree::JUDGE
        } else {
          f.decorator.is_some()
        }
      })
      .ok_or("cannot read the rule function")?;
    if let Some(Expr {
      kind: Kind::Call(_, _, named),
      ..
    }) = &judge.decorator
    {
      for (key, decl) in named {
        if key == "limit"
          && let Kind::Call(_, args, options) = &decl.kind
          && let [
            Expr {
              kind: Kind::Text(name), ..
            },
            Expr {
              kind: Kind::Name(of), ..
            },
          ] = args.as_slice()
          && of == "Length"
        {
          self.exact = options
            .iter()
            .any(|(k, v)| k == "exact" && !matches!(v.kind, Kind::Bool(false)));
          self.limit = Some(name.clone());
        }
      }
    }
    // Follow single assignments only. In particular, never treat the
    // initial value of a running maximum as a hard-coded threshold.
    let mut seen = HashSet::new();
    let mut changed = HashSet::new();
    for stmt in &judge.body {
      stmt.walk(&mut |_| {}, &mut |lhs, _| {
        lhs.walk(&mut |e| {
          if let Kind::Name(n) = &e.kind
            && !seen.insert(n.clone())
          {
            changed.insert(n.clone());
          }
        })
      });
    }
    // Collect only unambiguous names. Follow immutable local aliases in
    // loops too, where authors often give a name to a clearance.
    self.bind(&judge.body, &changed);
    for stmt in &judge.body {
      stmt.walk(&mut |e| self.inspect_expr(e), &mut |_, _| {});
    }
    Ok(())
  }

  fn bind(&mut self, body: &[crate::ast::Statement], changed: &HashSet<String>) {
    for stmt in body {
      match &stmt.kind {
        Do::If(cases, other) => {
          for (_, block) in cases {
            self.bind(block, changed);
          }
          if let Some(block) = other {
            self.bind(block, changed);
          }
        }
        Do::While(_, block) | Do::For(_, _, block) => self.bind(block, changed),
        _ => {}
      }
      if let Do::Assign(target, _, value) = &stmt.kind
        && let Kind::Name(n) = &target.kind
        && !changed.contains(n)
      {
        self.names.insert(n.clone(), self.fact(value));
      }
    }
  }

  fn fact(&self, e: &Expr) -> Fact {
    match &e.kind {
      Kind::Name(n) => self.names.get(n).cloned().unwrap_or_default(),
      Kind::Int(n) => Fact::Number(*n as f64),
      Kind::Float(n) => Fact::Number(*n),
      Kind::Text(s) => Fact::Text(s.clone()),
      Kind::Call(callee, args, _) => {
        let (name, owner) = match &callee.kind {
          Kind::Attribute(owner, n) => (n.as_str(), self.fact(owner)),
          Kind::Name(n) => (n.trim_start_matches(['%', '$']), Fact::Unknown),
          _ => return Fact::Unknown,
        };
        let parts = args.iter().map(|a| self.fact(a)).collect::<Vec<_>>();
        Fact::call(name, owner, &parts, e.at.line)
      }
      _ => Fact::Unknown,
    }
  }

  fn inspect_expr(&mut self, e: &Expr) {
    match &e.kind {
      Kind::Compare(left, rest) => {
        let mut from = left.as_ref();
        for (op, right) in rest {
          if matches!(*op, "==" | "!=" | "<" | "<=" | ">" | ">=") {
            self.compare(e.at.line, matches!(*op, "==" | "!="), self.fact(from), self.fact(right));
          }
          from = right;
        }
      }
      Kind::Call(callee, args, _) => {
        if let Kind::Attribute(owner, name) = &callee.kind
          && name == "distance_to"
          && let [other] = args.as_slice()
        {
          self.distance(e.at.line, self.fact(owner), self.fact(other));
        }
      }
      _ => {}
    }
  }
}

#[cfg(test)]
mod tests {
  use super::inspect;

  #[test]
  fn compares_the_reading_not_the_running_maximum() {
    let rule = r#"@rule("trail.width", version=1, limit=AtMost("max_width_mm", Length))
def trail(path: Path) -> Measured:
    widest = mm(1)
    for p in path.places():
        gap = p.distance_to(path.end())
        if widest < gap:
            widest = gap
        if gap > mm(42):
            return Measured(gap)
    return Measured(widest)
"#;
    let found = inspect("py", rule, "max_width_mm=30").unwrap();
    assert_eq!(found.len(), 1);
    assert_eq!(found[0]["code"], "L001");
    assert_eq!(found[0]["line"], 8);
  }

  #[test]
  fn rust_before_inlining() {
    let rule = r#"const RULE: Rule<Length> = Rule::new("trail.run", 1, AtMost("max_run_m").exact());
fn judge(path: Trail, p: Post) -> Judged<Length> {
    let pin = path.nearest(p.place())?;
    let gap = pin.distance_to(p.place());
    if mm(gap.count("mm").round()) < mm(9.) {return nothing();}
    if gap == path.length() {return nothing();}
    Ok(measured(gap))
}"#;
    let found = inspect("rs", rule, "max_run_m=2").unwrap();
    assert_eq!(
      found.iter().map(|f| f["code"].as_str().unwrap()).collect::<Vec<_>>(),
      ["L005", "L002", "L004"]
    );
    assert_eq!(found[0]["line"], 4);
  }
}
