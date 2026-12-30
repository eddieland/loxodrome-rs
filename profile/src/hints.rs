//! What to try next, and only where the numbers show it. Each says what it
//! saw, and how much of the time it is about.

use serde_json::{Value, json};

use crate::growth;

/// Less is not worth a change.
const WORTH: f64 = 0.15;
/// Less is what every module takes to start.
const START_MS: f64 = 2.0;
/// So many questions about a thing that has nothing to measure are too many.
const MANY: f64 = 8.0;

struct Hint {
  what: &'static str,
  share: f64,
  text: String,
}

/// For a rule as [`report`](crate::report::report) tells of it, the best first.
pub fn hints(rule: &Value) -> Vec<Value> {
  let mut all: Vec<_> = [
    again(rule),
    across(rule),
    start(rule),
    growth(rule),
    worst(rule),
    nothing(rule),
  ]
  .into_iter()
  .flatten()
  .filter(|hint| hint.share >= WORTH)
  .collect();
  all.sort_by(|one, other| other.share.total_cmp(&one.share));
  let told = all
    .into_iter()
    .map(|hint| json!({ "what": hint.what, "share": hint.share, "text": hint.text }));
  told.collect()
}

fn list<'a>(rule: &'a Value, name: &str) -> impl Iterator<Item = &'a Value> + use<'a> {
  rule[name].as_array().into_iter().flatten()
}

fn number(value: &Value) -> f64 {
  value.as_f64().unwrap_or(0.0)
}

fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

/// `file:line`, as a terminal and an editor open it.
fn place(line: &Value) -> String {
  format!("{}:{}", text(&line["file"]), line["line"])
}

fn percent(share: f64) -> String {
  format!("{:.0} %", share * 100.0)
}

/// The same question for the same thing.
fn again(rule: &Value) -> Option<Hint> {
  let saved = |word: &&Value| {
    let part = number(&word["again"]) / number(&word["calls"]).max(1.0);
    // What a language takes for a call counts too: that is what the lines that
    // ask it take themselves.
    let own = |line: &Value| {
      let others = line["asks"].as_object().into_iter().flatten();
      let others = others.filter(|one| word["word"] != one.0.as_str());
      number(&line["share"]) - others.map(|one| number(one.1)).sum::<f64>()
    };
    let lines = list(rule, "again").filter(|one| one["word"] == word["word"]);
    let lines = lines.filter_map(|one| list(rule, "lines").find(|line| place(line) == place(&one["from"])));
    let lines = lines.map(own).fold(0.0, f64::max);
    let share = part * number(&word["share"]).max(lines);
    // In a loop in a loop each position is asked for again and again. That is
    // not the cause, unless each answer goes through all of them.
    if is_steep(rule) && word["reads_all"] != true {
      share * 0.5
    } else {
      share
    }
  };
  let word = list(rule, "words").max_by(|one, other| saved(one).total_cmp(&saved(other)))?;
  let mut worst = list(rule, "again").filter(|one| one["word"] == word["word"]);
  let worst = worst.next()?;
  let of = text(&worst["of"]);
  let from = if worst["from"].is_null() {
    String::new()
  } else {
    format!("{} ", place(&worst["from"]))
  };
  let on = text(&worst["ids"][0]);
  Some(Hint {
    what: "asked again",
    share: saved(&word),
    text: format!(
      "{from}asks the engine {} times for {}{} while it judges {on} (`{}`). Ask once, before the loop, and keep the answer",
      worst["times"],
      text(&word["about"]),
      if of.is_empty() || of == on {
        String::new()
      } else {
        format!(", of {of},")
      },
      text(&word["word"]),
    ),
  })
}

fn across(rule: &Value) -> Option<Hint> {
  let first = list(rule, "across").find(|one| number(&one["repeats"]) > 0.0)?;
  let least = if rule["repeats_lower_bound"] == true {
    "at least "
  } else {
    ""
  };
  let share = list(rule, "across").map(|one| number(&one["share"])).sum();
  Some(Hint {
    what: "across judgements",
    share,
    text: format!(
      "{} of the time goes to repeated questions seen across judgements ({least}{} of {} calls to `{}` repeat). Check the reported lines for calls you can skip. Keep modules stateless",
      percent(share),
      first["repeats"],
      first["calls"],
      text(&first["word"])
    ),
  })
}

fn start(rule: &Value) -> Option<Hint> {
  let share = number(&rule["split_ms"]["start"]) / number(&rule["ms"]).max(1e-9);
  let mut lines: Vec<_> = list(rule, "lines")
    .filter(|line| number(&line["in_first"]) > 0.9)
    .collect();
  lines.sort_by(|one, other| number(&other["share"]).total_cmp(&number(&one["share"])));
  // The innermost of those that take the most.
  let most = lines.first().map_or(0.0, |line| number(&line["share"]));
  let line = lines
    .iter()
    .rev()
    .find(|line| number(&line["share"]) > 0.8 * most && most > 0.05);
  let place = line.map_or(String::new(), |line| format!(", most of it at {}", place(line)));
  // Starting any module takes some time. That is not up to the rule, so one of
  // its lines has to be in it.
  let is_known = line.is_some() || rule["has_lines"] == false;
  (is_known && number(&rule["split_ms"]["start"]) > START_MS).then(|| Hint {
    what: "start",
    share,
    text: format!(
      "{} of the time goes before the second thing is judged, once for each map{place}. Work out there only what \
       every thing needs, or write it down as a constant",
      percent(share)
    ),
  })
}

/// Whether a thing of twice the size takes far more than twice as long.
fn is_steep(rule: &Value) -> bool {
  let growth = &rule["each"]["growth"];
  growth::is_steep(number(&growth["twice"]), number(&growth["fits"]))
}

fn growth(rule: &Value) -> Option<Hint> {
  let growth = &rule["each"]["growth"];
  let twice = number(&growth["twice"]);
  let line = list(rule, "lines").filter(|line| number(&line["share"]) > 0.3).last();
  // A loop that asks each time for what goes through all positions grows as
  // steeply, and to ask once mends it.
  let explained = list(rule, "words")
    .filter(|word| word["reads_all"] == true)
    .map(|word| number(&word["share"]) * number(&word["again"]) / number(&word["calls"]).max(1.0));
  is_steep(rule).then(|| Hint {
    what: "growth",
    share: line.map_or(0.3, |line| number(&line["share"])) - explained.fold(0.0, f64::max),
    text: format!(
      "a thing with twice as many {} takes {twice:.1} times as long, so each is compared with each{}. Go through them \
       once, or skip early what cannot matter",
      text(&growth["with"]),
      line.map_or(String::new(), |line| format!(", at {}", place(line))),
    ),
  })
}

fn worst(rule: &Value) -> Option<Hint> {
  let each = &rule["each"];
  let one = &each["worst"][0];
  let many = number(&each["count"]) >= 10.0;
  let far = number(&one["us"]) > 20.0 * number(&each["us"]["half"]);
  let usual = number(&each["half_has"]["positions_read"]);
  let share = number(&one["share"]);
  (many && far).then(|| Hint {
    what: "one thing",
    // It makes every line slow that goes through it, so it comes before them.
    share: if share > 0.3 { 1.0 } else { share },
    text: format!(
      "one thing of {} takes {} of the time: {}. It reads {} positions, and half of the others at most {usual}. Look \
       whether it is right on the map, and whether the rule needs all of it",
      each["count"],
      percent(share),
      text(&one["ids"][0]),
      one["positions_read"],
    ),
  })
}

fn nothing(rule: &Value) -> Option<Hint> {
  let part = number(&rule["nothing"]) / number(&rule["judged"]).max(1.0);
  let share = number(&rule["each"]["share_of_nothing"]);
  // A rule that asks a thing or two first does so already.
  let asks = number(&rule["each"]["nothing_asks"]);
  (part > 0.3 && asks >= MANY).then(|| Hint {
    what: "nothing to measure",
    share: share * (1.0 - number(&rule["split_ms"]["start"]) / number(&rule["ms"]).max(1e-9)),
    text: format!(
      "on {} of the things it finds nothing to measure, and they take {} of the time and {asks:.0} questions to the \
       engine each. Ask first what rules a thing \
       out, before anything long is read",
      percent(part),
      percent(share)
    ),
  })
}

#[cfg(test)]
mod tests {
  use super::*;

  /// A rule with a loop in a loop, on things of which one takes
  /// this part of the time, as another one does of all that is asked again.
  fn first(worst: f64, asked: f64) -> String {
    let rule = json!({
      "files": ["rules/some.ts"], "ms": 100.0, "split_ms": {"start": 1.0, "own": 80.0},
      "lines": [{"file": "rules/some.ts", "line": 23, "share": 0.9, "asks": {}}],
      "words": [{"word": "line_nearest", "calls": 100.0, "again": 60.0, "share": asked, "reads_all": true}],
      "again": [{"word": "line_nearest", "times": 60, "ids": ["BIG"], "of": "BIG", "from": null}],
      "each": {
        "count": 1000, "us": {"half": 5.0}, "half_has": {"positions_read": 20},
        "growth": {"with": "positions read", "twice": 3.5, "fits": 0.9},
        "worst": [{"ids": ["BIG"], "us": 50_000.0, "share": worst, "positions_read": 8000}],
      },
    });
    text(&hints(&rule)[0]["what"]).to_owned()
  }

  #[test]
  fn one_huge_thing_comes_before_the_line_that_it_makes_slow() {
    assert_eq!(first(0.5, 0.2), "one thing");
    assert_eq!(first(0.2, 0.2), "growth");
  }

  #[test]
  fn what_is_asked_again_comes_before_the_growth_that_it_explains() {
    assert_eq!(first(0.2, 0.8), "asked again");
  }

  #[test]
  fn cross_judgement_cost_is_over_distinct_engine_calls() {
    let report = serde_json::json!({"across":[
      {"word":"along_open","calls":1994,"repeats":1594,"share":0.12},
      {"word":"along_stat","calls":1994,"repeats":1594,"share":0.08}
    ]});
    let advice = hints(&report);
    assert_eq!(advice[0]["what"], "across judgements");
    let advice = advice[0]["text"].as_str().unwrap();
    assert!(advice.contains("1594 of 1994"));
    assert!(!advice.contains("neighbour"));
    let mut limited = report;
    limited["repeats_lower_bound"] = true.into();
    assert!(text(&hints(&limited)[0]["text"]).contains("at least 1594"));
  }
}
