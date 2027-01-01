//! The object `cli` that `--json` before a command adds to its result.

use std::fs::File;
use std::io::{self, BufReader, Seek, SeekFrom, Write};

use serde_json::{Map, Value, json};

use crate::spelling;

/// Lists of a result that `--limit` cuts.
const LISTS: [&str; 14] = [
  "findings",
  "passed",
  "pass_readings",
  "skipped",
  "gaps",
  "rules",
  "measurements",
  "unused",
  "builds",
  "stopped",
  "notes",
  "unmeasured",
  "data",
  "occurrences",
];

/// A result before it is printed.
#[derive(Default)]
pub struct Answer {
  pub status: u8,
  pub data: Map<String, Value>,
  pub issues: Vec<Value>,
  /// The command to run next, if the result decides it.
  pub next: Option<String>,
  /// The map as it was given on the command line.
  pub map: Option<String>,
  /// The whole report, if `data` has only its first entries.
  pub spilled: Option<File>,
}

impl Answer {
  /// Print it on one line, with the slice of each list that `page` asks for.
  pub fn print(&mut self, out: &mut dyn Write, command: &str, page: Option<(usize, usize)>) -> io::Result<()> {
    let cli = self.metadata(command, page);
    if let Some(mut report) = self.spilled.take() {
      write!(out, "{{\"cli\":{},", spelling::json(&cli, true))?;
      report.seek(SeekFrom::Start(1))?;
      // The kernel cannot copy into any writer. 64 KiB at once come close.
      io::copy(&mut BufReader::with_capacity(1 << 16, report), out)?;
    } else {
      let mut all = Map::from_iter([("cli".to_owned(), cli)]);
      all.append(&mut self.data);
      writeln!(out, "{}", spelling::json(&all.into(), false))?;
    }
    out.flush()
  }

  fn metadata(&mut self, command: &str, page: Option<(usize, usize)>) -> Value {
    let status = self.status;
    let known = crate::commands::NAMES.contains(&command);
    let next = match (status, command) {
      (2, _) if known => format!("lox help {command}"),
      (2, _) => "lox help".to_owned(),
      (1, "judge") => "lox check .".to_owned(),
      _ => self.next.take().unwrap_or_else(|| usual_next(command).to_owned()),
    };
    let mut issues = std::mem::take(&mut self.issues);
    let list = |name: &str| self.data.get(name).and_then(Value::as_array).into_iter().flatten();
    for one in list("problems") {
      let text = one["text"].as_str().map_or_else(|| one.to_string(), str::to_owned);
      issues.push(problem(
        &text,
        "Correct the map and judge again.",
        self.map.as_deref(),
        None,
      ));
    }
    for one in list("stopped") {
      let why = one["why"].as_str().unwrap_or_default();
      issues.push(problem(
        why,
        "Repair the rule and run lox try .",
        one["file"].as_str(),
        one["rule"].as_str(),
      ));
    }
    let why = &self.data.get("why").unwrap_or(&Value::Null);
    if let ("explain", Some(why)) = (command, why.as_str())
      && status != 0
    {
      let rule = self.data.get("rule").and_then(Value::as_str);
      issues.push(problem(why, "Check the input and rule.", None, rule));
    }
    if issues.is_empty() && !matches!(status, 0 | 4) {
      let what = match status {
        1 => "Check failed.",
        2 => "Setup failed.",
        3 => "Map refused.",
        _ => "Command failed.",
      };
      issues.push(problem(what, &next, None, None));
    }
    let mut cli = json!({"command": command, "version": crate::VERSION, "ok": status == 0, "exit": status,
      "problems": issues, "next": next});
    if status == 4 {
      cli["status"] = "findings".into();
    }
    if let Some((start, limit)) = page {
      self.cut(command, &mut cli, start, limit);
    }
    cli
  }

  fn cut(&mut self, command: &str, cli: &mut Value, start: usize, limit: usize) {
    let mut totals = Map::new();
    let mut lists = |prefix: &str, data: &mut Map<String, Value>| {
      for name in LISTS {
        if let Some(count) = data.get_mut(name).and_then(|value| slice(value, start, limit)) {
          totals.insert(format!("{prefix}{name}"), count.into());
        }
      }
    };
    lists("", &mut self.data);
    if let Some(tried) = self.data.get_mut("tried").and_then(Value::as_object_mut) {
      lists("tried.", tried);
    }
    let count = slice(&mut cli["problems"], start, limit);
    totals.insert("cli.problems".into(), count.into());
    let above = |least: usize| totals.values().any(|n| n.as_u64() > Some(least as u64));
    let (more, any) = (above(start + limit), above(limit));
    let mut page = json!({"offset": start, "limit": limit, "totals": totals});
    let hits = self.data.get_mut("rules").and_then(Value::as_array_mut);
    let hits = hits.filter(|hits| command == "find" && !hits.is_empty());
    let omitted = hits.is_some();
    for hit in hits.into_iter().flatten().filter_map(Value::as_object_mut) {
      hit.shift_remove("uses");
    }
    if omitted {
      page["omitted"] = json!(["rules[].uses"]);
    }
    if more {
      page["more"] = format!("--limit {limit} --offset {}", start + limit).into();
    }
    if start > 0 || omitted || any {
      page["full"] = "--json --full".into();
      cli["page"] = page;
    }
  }
}

/// Keep only this part of a list, and say how long it was.
fn slice(value: &mut Value, start: usize, limit: usize) -> Option<usize> {
  match value {
    Value::Array(all) => {
      let count = all.len();
      *all = std::mem::take(all).into_iter().skip(start).take(limit).collect();
      Some(count)
    }
    Value::Object(all) => {
      let count = all.len();
      *all = std::mem::take(all).into_iter().skip(start).take(limit).collect();
      Some(count)
    }
    _ => None,
  }
}

fn usual_next(command: &str) -> &'static str {
  match command {
    "judge" => "lox explain bin.fill/B --map map.json",
    "explain" => "lox try .",
    "report" => "lox explain bin.fill/B --map map.json",
    "find" | "schema-change" => "lox check .",
    "replay" => "lox report run.lox",
    "layout" => "lox compile .",
    "json-schema" => "lox layout .",
    "describe" => "lox find .",
    "types" => "lox check .",
    "lox" => "lox init",
    _ => "lox help",
  }
}

/// One entry of `cli.problems`. What is not known stays null.
pub fn problem(message: &str, action: &str, file: Option<&str>, rule: Option<&str>) -> Value {
  let place = place(message);
  json!({"message": message, "file": file.or(place.map(|one| one.0)), "line": place.map(|one| one.1), "rule": rule,
    "action": action})
}

/// What the host printed when it gave no report: the first line that names a
/// place in a file, or else its first line.
pub fn diagnosed(text: &str) -> Vec<Value> {
  let line = text.lines().find(|line| place(line).is_some()).or(text.lines().next());
  let line = line.into_iter();
  line
    .map(|line| problem(line, "Fix the diagnostic and retry.", None, None))
    .collect()
}

/// The first `file.toml:12` in a text.
fn place(text: &str) -> Option<(&str, u64)> {
  text.lines().find_map(|line| {
    let parts: Vec<_> = line.split(':').collect();
    parts.windows(2).find_map(|pair| {
      let (name, ending) = pair[0].rsplit_once('.')?;
      let digits = pair[1].bytes().take_while(u8::is_ascii_digit).count();
      let known = matches!(ending, "py" | "rs" | "ts" | "toml" | "json");
      let line = pair[1][..digits].parse().ok()?;
      (known && !name.is_empty()).then_some((pair[0], line))
    })
  })
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{Answer, diagnosed, place};

  #[test]
  fn places_in_messages() {
    assert_eq!(place("park/schema.toml:3: no kind"), Some(("park/schema.toml", 3)));
    assert_eq!(place("a: b.py: c.json:12:4 d"), Some((" c.json", 12)));
    assert_eq!(place("there is no map m.json"), None);
    assert_eq!(place(".toml:3 a.wasm:4"), None);
    assert_eq!(diagnosed("first\nb.toml:7: second")[0]["line"], 7);
    assert_eq!(diagnosed("first\nsecond")[0]["message"], "first");
  }

  #[test]
  fn a_page_counts_before_it_cuts() {
    let mut answer = Answer::default();
    let data = json!({"findings":[1,2,3],"builds":{"a":1,"b":2},"tried":{"gaps":[1]}});
    answer.data = data.as_object().unwrap().clone();
    let cli = answer.metadata("judge", Some((1, 1)));
    assert_eq!(
      cli["page"],
      json!({"offset":1,"limit":1,"totals":{"findings":3,"builds":2,"tried.gaps":1,"cli.problems":0},
        "more":"--limit 1 --offset 2","full":"--json --full"})
    );
    assert_eq!(
      json!(answer.data),
      json!({"findings":[2],"builds":{"b":2},"tried":{"gaps":[]}})
    );
  }
}
