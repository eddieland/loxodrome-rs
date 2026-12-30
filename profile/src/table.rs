//! The report as text for a terminal. It has nothing that the JSON has not.

use std::fmt::Write;

use serde_json::Value;

/// So many lines, words and things are shown.
const SHOWN: usize = 6;
/// Longest text of a line of code.
const WIDE: usize = 64;

fn number(value: &Value) -> f64 {
  value.as_f64().unwrap_or(0.0)
}

fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

fn list(value: &Value) -> impl Iterator<Item = &Value> {
  value.as_array().into_iter().flatten()
}

fn percent(share: f64) -> String {
  format!("{:.0} %", share * 100.0)
}

/// A time in the unit that suits it.
pub fn time(ms: f64) -> String {
  let (value, unit) = match ms {
    ms if ms >= 1e3 => (ms / 1e3, "s"),
    ms if ms >= 1.0 => (ms, "ms"),
    ms => (ms * 1e3, "µs"),
  };
  match value {
    value if value >= 99.95 => format!("{value:.0} {unit}"),
    value if value >= 9.995 => format!("{value:.1} {unit}"),
    value => format!("{value:.2} {unit}"),
  }
}

/// With a space between thousands.
fn count(value: f64) -> String {
  if value < 100.0 && value.fract() != 0.0 {
    return format!("{value:.1}");
  }
  let digits = format!("{value:.0}");
  let mut out = String::new();
  for (at, digit) in digits.chars().enumerate() {
    if at > 0 && (digits.len() - at) % 3 == 0 {
      out.push(' ');
    }
    out.push(digit);
  }
  out
}

fn cut(text: &str, longest: usize) -> String {
  if text.chars().count() <= longest {
    return text.to_owned();
  }
  text.chars().take(longest - 1).chain(['…']).collect()
}

/// Render the JSON report from [`crate::Profile::finish`] as plain text.
/// One rule gets a detailed breakdown. An empty list still gets a map
/// summary. Pass the report, not the flame graph.
pub fn table(report: &Value) -> String {
  let mut out = String::new();
  let map = &report["map"];
  let maps = number(&map["maps"]);
  let _ = writeln!(
    out,
    "Map: {} things{}. Reading and opening it takes {}.",
    count(number(&map["things"])),
    if maps > 1.0 {
      format!(" in {maps} pieces")
    } else {
      String::new()
    },
    time(number(&map["open_ms"]))
  );
  let rules: Vec<_> = list(&report["rules"]).collect();
  let width = rules
    .iter()
    .map(|rule| text(&rule["id"]).len())
    .max()
    .unwrap_or(0)
    .max(4);
  let _ = writeln!(
    out,
    "\n{:width$}  {:>8}  {:>9}  {:>6}  {:>8}  {:>8}  {:>6}  {:>6}  {:>8}",
    "rule", "time", "per thing", "engine", "measures", "own code", "start", "around", "to ready"
  );
  for rule in &rules {
    if let Some(why) = rule["stopped"].as_str() {
      let _ = writeln!(out, "It stopped, and all that follows is from before that: {why}.");
    }
    let all = number(&rule["ms"]).max(1e-9);
    let part = |name: &str| percent(number(&rule["split_ms"][name]) / all);
    let _ = writeln!(
      out,
      "{:width$}  {:>8}  {:>9}  {:>6}  {:>8}  {:>8}  {:>6}  {:>6}  {:>8}",
      text(&rule["id"]),
      time(all),
      time(all / number(&rule["judged"]).max(1.0)),
      part("words"),
      part("measurements"),
      part("own"),
      part("start"),
      part("around"),
      time(number(&rule["ready_ms"])),
    );
  }
  out.push_str(
    "\nengine: words of the engine that it asks. measures: measurements of the schema. start: once for each map.\n\
     around: the engine finds limits and writes findings. to ready: making machine code, once for each process.\n",
  );
  for rule in &rules {
    if list(&rule["words"]).any(|one| one["word"] == "line_new") {
      let _ = writeln!(
        out,
        "\nFor {} repeat counts omit temporary lines and their profiles. These lines can grow.",
        text(&rule["id"])
      );
    }
    if rule["repeat_sites_limited"] == true {
      let _ = writeln!(
        out,
        "\nFor {} the profiler reached its source location limit. Calls from further locations still count without a line.",
        text(&rule["id"])
      );
    }
    if rule["repeats_lower_bound"] == true {
      let _ = writeln!(
        out,
        "\nFor {} the profiler reached its limit of {} entries per table. Repeat counts are lower bounds. All calls still count.",
        text(&rule["id"]),
        rule["repeat_limit"]
      );
    }
  }
  if let [rule] = rules[..] {
    one(&mut out, rule);
  } else {
    for rule in rules {
      if let Some(hint) = list(&rule["try"]).next() {
        let _ = writeln!(out, "\n{}: {}.", text(&rule["id"]), text(&hint["text"]));
      }
      compared(&mut out, rule);
    }
  }
  out
}

fn one(out: &mut String, rule: &Value) {
  if number(&rule["judged"]) == 0.0 {
    let _ = writeln!(
      out,
      "\nNothing was judged: this map has no {} where the rule holds, or nobody knows what it needs. Take another one.",
      text(&rule["kind"])
    );
    return;
  }
  let shown = |all: &Value| {
    list(all)
      .filter(|one| number(&one["share"]) >= 0.02)
      .take(SHOWN)
      .cloned()
      .collect::<Vec<_>>()
  };
  let lines = shown(&rule["lines"]);
  if lines.is_empty() {
    out.push_str("\nNo lines: the module was built without them, or the rule is too quick to see any.\n");
  } else {
    out.push_str("\nWhere the time goes, with everything that a line calls:\n");
    let place = |line: &Value| format!("{}:{}", text(&line["file"]), line["line"]);
    let width = lines.iter().map(|line| place(line).len()).max().unwrap_or(0);
    for line in &lines {
      let _ = writeln!(
        out,
        "  {:>5}  {:width$}  {}",
        percent(number(&line["share"])),
        place(line),
        cut(text(&line["text"]), WIDE)
      );
    }
  }
  let nowhere = number(&rule["in_no_line"]);
  if !lines.is_empty() && nowhere >= 0.1 {
    let _ = writeln!(
      out,
      "  {:>5}  in no line of the rule: its language, and the library for rules",
      percent(nowhere)
    );
  }
  let functions: Vec<_> = list(&rule["functions"])
    .filter(|one| number(&one["share"]) >= 0.02)
    .take(SHOWN)
    .collect();
  if functions.len() > 1 {
    out.push_str("\nFunctions, with what they call, and their own code alone:\n");
    for one in functions {
      let _ = writeln!(
        out,
        "  {:>5}  {:>5}  {} ({})",
        percent(number(&one["share"])),
        percent(number(&one["own_share"])),
        text(&one["name"]),
        text(&one["file"])
      );
    }
  }
  let words = list(&rule["words"])
    .filter(|one| number(&one["share"]) >= 0.02 || number(&one["each"]) >= 10.0 || number(&one["again"]) > 0.0);
  let words: Vec<_> = words.take(SHOWN).collect();
  if !words.is_empty() {
    out.push_str(
      "\nWhat it asks the engine: share of the time, times for each thing, and repeats found within a judgement:\n",
    );
    for one in words {
      let again = number(&one["again"]) / number(&one["calls"]).max(1.0);
      let _ = writeln!(
        out,
        "  {:>5}  {:>9}  {:>5}  {}: {}",
        percent(number(&one["share"])),
        count(number(&one["each"])),
        percent(again),
        text(&one["word"]),
        text(&one["about"])
      );
    }
  }
  for one in list(&rule["measurements"]) {
    let _ = writeln!(
      out,
      "  {:>5}  {:>9}         {}: a measurement of the schema",
      percent(number(&one["share"])),
      count(number(&one["each"])),
      text(&one["name"])
    );
  }
  if list(&rule["across"]).next().is_some() {
    out.push_str("\nRepeats found across judgements (estimated time in repeated calls):\n");
    for one in list(&rule["across"]).take(SHOWN) {
      let _ = writeln!(
        out,
        "  {}  {} of {}  {}",
        text(&one["word"]),
        one["repeats"],
        one["calls"],
        time(number(&one["ms"]))
      );
      for site in list(&one["lines"]).take(SHOWN) {
        if !site["line"].is_null() {
          let _ = writeln!(
            out,
            "    {}:{}  {} of {}  {}",
            text(&site["file"]),
            site["line"],
            site["repeats"],
            site["calls"],
            time(number(&site["ms"]))
          );
        }
      }
    }
  }
  things(out, &rule["each"]);
  compared(out, rule);
  let mut hints = list(&rule["try"]);
  if let Some(first) = hints.next() {
    let _ = writeln!(out, "\nTry next: {}.", text(&first["text"]));
    for hint in hints.take(2) {
      let _ = writeln!(out, "Also: {}.", text(&hint["text"]));
    }
  } else if rule["repeats_lower_bound"] != true {
    out.push_str("\nNothing stands out that a change would clearly help.\n");
  }
  if number(&rule["noise"]) > 0.1 {
    let _ = writeln!(
      out,
      "The runs differ by {}, so this computer is busy: look at shares, and not at times.",
      percent(number(&rule["noise"]))
    );
  }
}

fn things(out: &mut String, each: &Value) {
  let us = |name: &str| time(number(&each["us"][name]) / 1e3);
  let _ = writeln!(
    out,
    "\nThings: half take up to {}, 9 of 10 up to {}, 99 of 100 up to {}, the worst {}. The slowest 1 in 100 take {} of the time.",
    us("half"),
    us("tenth"),
    us("hundredth"),
    us("worst"),
    percent(number(&each["share_of_worst_hundredth"]))
  );
  if let Some(twice) = each["growth"]["twice"].as_f64() {
    let _ = writeln!(
      out,
      "Twice as many {}: {twice:.1} times as long.",
      text(&each["growth"]["with"])
    );
  }
  let worst: Vec<_> = list(&each["worst"]).take(SHOWN).collect();
  if worst.is_empty() {
    return;
  }
  let name = |one: &Value| list(&one["ids"]).map(text).collect::<Vec<_>>().join(" → ");
  let width = worst
    .iter()
    .map(|one| name(one).chars().count())
    .max()
    .unwrap_or(0)
    .max(5);
  let _ = writeln!(
    out,
    "\n  {:width$}  {:>8}  {:>6}  {:>9}  {:>9}  {:>9}  at",
    "slowest", "time", "share", "positions", "read", "asks"
  );
  for one in worst {
    let at = one["at"].as_array().map_or(String::new(), |at| {
      format!("{:.6}, {:.6}", number(&at[0]), number(&at[1]))
    });
    let _ = writeln!(
      out,
      "  {:width$}  {:>8}  {:>6}  {:>9}  {:>9}  {:>9}  {at}",
      name(one),
      time(number(&one["us"]) / 1e3),
      percent(number(&one["share"])),
      count(number(&one["positions"])),
      count(number(&one["positions_read"])),
      count(number(&one["calls"])),
    );
  }
}

/// "3 findings only before, 36 times no verdict only now".
fn differs(both: &Value) -> String {
  let mut said = Vec::new();
  for (list, name) in [
    ("findings", "findings"),
    ("no_verdict", "times no verdict"),
    ("not_in_data", "values not in the data"),
  ] {
    for (when, then) in [("only_before", "only before"), ("only_now", "only now")] {
      let many = number(&both[list][when]);
      if many > 0.0 {
        said.push(format!("{many} {name} {then}"));
      }
    }
  }
  said.join(", ")
}

fn compared(out: &mut String, rule: &Value) {
  for one in list(&rule["compared"]) {
    if let Some(why) = one["why_not"].as_str() {
      let _ = writeln!(
        out,
        "\n{} cannot be compared with {}: {why}",
        text(&rule["id"]),
        text(&one["with"])
      );
      continue;
    }
    let _ = writeln!(
      out,
      "\n{} against {}: {}, {} before and {} now.{}",
      text(&rule["id"]),
      text(&one["with"]),
      text(&one["text"]),
      time(number(&one["was_ms"])),
      time(number(&one["now_ms"])),
      match one["finds_the_same"].as_bool() {
        Some(true) => " It finds the same.".to_owned(),
        Some(false) => format!(" IT DOES NOT SAY THE SAME: {}.", differs(&one["differs"])),
        None => String::new(),
      },
    );
    for word in list(&one["calls"]) {
      let (was, now) = (count(number(&word["was"])), count(number(&word["now"])));
      let _ = writeln!(out, "  asks {}: {was} times before, {now} now", text(&word["word"]));
    }
  }
}
