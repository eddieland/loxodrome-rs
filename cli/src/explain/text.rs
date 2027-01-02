//! Plain words shared by the terminal and the offline page.

use serde_json::Value;

use super::facts::{is, list};
use crate::spelling::{Dump, plain, truthy};

pub const PLAN_DISTANCES: [&str; 4] = [
  "place_distance",
  "distance_to_thing",
  "thing_distance",
  "border_distance",
];
const HEIGHTS: [&str; 2] = ["geometry_height", "vertex_height"];
const LENGTHS: [&str; 2] = ["line_length", "geometry_length"];

pub fn status(value: &Value) -> &'static str {
  match value["status"].as_str().unwrap_or_default() {
    "gap" => "Gap · no verdict",
    "pass" => "Pass",
    "skip" => "Skipped",
    "finding" => "Finding",
    "off" => "Switched off",
    "schema" => "Schema finding",
    "stopped" => "Rule stopped",
    "refused" => "Map refused",
    "unknown_rule" => "Unknown rule",
    "unknown_id" => "Unknown id",
    "not_judged" => "Nobody judged this key",
    _ => "No comparison for this key",
  }
}

/// All occurrences of this one key in order.
pub fn lines(result: &Value) -> Vec<String> {
  let mut out = vec![format!("{}   {}", status(result), plain(&result["key"]))];
  if truthy(&result["text"]) {
    out.push(format!("Rule · {}", plain(&result["text"])));
  }
  out.extend(context(result));
  let occurrences = list(result, "occurrences");
  for (n, answer) in occurrences.iter().enumerate() {
    if occurrences.len() > 1 {
      out.push(format!("\nOccurrence {} · {}", n + 1, status(answer)));
    }
    for (heading, items) in sections(answer) {
      if !items.is_empty() {
        out.push(heading.to_owned());
        out.extend(items.into_iter().map(|item| format!("  {item}")));
      }
    }
  }
  out
}

/// The scope of the run, its trial status and any absence the engine can
/// establish.
pub fn context(result: &Value) -> Vec<String> {
  let mut out = Vec::new();
  if truthy(&result["warning"]) {
    out.push(format!("Warning · {}", plain(&result["warning"])));
  }
  if truthy(&result["left_out"]) {
    out.push(format!("Warning · {}", plain(&result["left_out"]["why"])));
  }
  if truthy(&result["trial"]) {
    out.push("On trial. This result does not count.".into());
  }
  if truthy(&result["problem"]) {
    out.push(problem(&result["problem"]));
  }
  if truthy(&result["why"]) {
    out.push(plain(&result["why"]));
  }
  let stop = &result["stop"];
  if truthy(stop) {
    for row in list(stop, "rows") {
      let place = if stop.get("example").is_some() {
        "example".to_owned()
      } else {
        format!("row {}", row.get("row").map_or("?".into(), plain))
      };
      let values = row.get("values").map_or("{}".into(), |values| value(values, true));
      out.push(format!(
        "{} {} · {place} · {values}",
        plain(&row["kind"]),
        plain(&row["id"])
      ));
    }
    out.extend(stack(stop));
  }
  if truthy(&result["unknown"]) {
    let all: Vec<_> = list(result, "unknown").iter().map(|id| value(id, false)).collect();
    out.push(format!("No row found for {}.", all.join(", ")));
  }
  let absent = match result["status"].as_str().unwrap_or_default() {
    "no_comparison" => "The rule reached the judged ends but recorded no comparison for this key.",
    "not_judged" => "No matching job was recorded. Check the kind, links and supplied tables.",
    "off" => "The settings disabled this check.",
    "unknown_rule" => "No matching rule was loaded.",
    "unknown_id" => "Check the ids and the extent of the map.",
    "stopped" => "All answers of this rule were discarded.",
    _ => "",
  };
  if !absent.is_empty() {
    out.push(format!("{absent} This is not a pass."));
  }
  let profile = &result["profile"];
  let profile = if truthy(profile) {
    format!(" · profile {}", plain(profile))
  } else {
    String::new()
  };
  out.push(format!("Map {}{profile}", plain(&result["map"])));
  out
}

fn stack(source: &Value) -> Vec<String> {
  let frames = list(source, "stack").iter();
  let mut out: Vec<_> = frames
    .map(|frame| format!("  {} · {}", plain(&frame["name"]), location(frame)))
    .collect();
  if truthy(&source["help"]) {
    out.push(plain(&source["help"]));
  }
  out
}

/// The verdict, measurement, limits, next check and evidence together.
pub fn sections(a: &Value) -> Vec<(&'static str, Vec<String>)> {
  let mut out = Vec::new();
  if a.get("gap").is_some() {
    out.push(("Missing", gap(a)));
  }
  let heading = if truthy(&a["readings"]) {
    "Measurement"
  } else {
    "Decision"
  };
  out.push((heading, measurement(a)));
  out.push(("Limits here", limits(a)));
  out.push(("What would change the answer", change(a)));
  out.push(("What the rule read", reads(a)));
  let code = &a["code"];
  if truthy(code) {
    let heading = if a["status"] == "gap" {
      "Gap recorded at"
    } else {
      "Answer formed at"
    };
    let mut items = vec![location(code)];
    let sites = list(a, "readings").iter().filter(|reading| truthy(&reading["code"]));
    items.extend(sites.map(|r| format!("{} · {}", plain(&r["name"]), location(&r["code"]))));
    items.extend(stack(code));
    out.push((heading, items));
  } else if truthy(&a["source_help"]) {
    out.push(("Source", vec![plain(&a["source_help"])]));
  }
  out
}

/// Keep the digits of a full reading in its original unit.
pub fn amount(number: &Value, unit: &str, full: bool) -> String {
  let number = value(number, full);
  if unit.is_empty() {
    number
  } else {
    format!("{number} {unit}")
  }
}

fn unit(of: &Value) -> &str {
  of["unit"].as_str().unwrap_or_default()
}

/// Whether this comparison needs all the digits, including on the plan.
pub fn full_readings(a: &Value) -> bool {
  list(a, "readings").iter().any(|r| r["comparison"] == "exact")
}

/// Map order, longitude first.
fn point(p: &Value) -> String {
  let name = p.get("id").map_or(String::new(), |id| format!("{} ", plain(id)));
  format!("{name}({}, {})", plain(&p["lon_ndeg"]), plain(&p["lat_ndeg"]))
}

fn points(all: &Value) -> String {
  let all: Vec<_> = all.as_array().into_iter().flatten().map(point).collect();
  all.join(", ")
}

fn capitalized(text: &str) -> String {
  let mut letters = text.chars();
  letters.next().map_or(String::new(), |first| {
    first
      .to_uppercase()
      .chain(letters.flat_map(char::to_lowercase))
      .collect()
  })
}

fn measurement(a: &Value) -> Vec<String> {
  let mut out = Vec::new();
  if a["status"] == "skip" {
    out.push(plain(&a["reason"]));
  }
  let severity = capitalized(&plain(&a["finding"]["severity"]));
  if truthy(&a["finding"]["reason"]) {
    out.push(format!("{severity} · {}", plain(&a["finding"]["reason"])));
  } else if truthy(&a["finding"]) {
    let reported = &a["finding"]["limit"];
    out.push(format!("{severity} · reported against {}", plain(&reported["name"])));
    if reported["certain"] == false {
      out.push("A finding is certain. Which limit applies is still unknown.".into());
    }
  }
  for (n, r) in list(a, "readings").iter().enumerate() {
    let Some(measured) = r.get("measured") else { continue };
    let mut prefix = "";
    if let Some(b) = a.get("bound").filter(|_| n == 0) {
      prefix = if b["direction"] == "lower" {
        "at least "
      } else {
        "at most "
      };
      let direction = capitalized(&plain(&b["direction"]));
      out.push(format!(
        "{direction} bound only · {} on {}",
        plain(&b["reason"]),
        plain(&b["about"])
      ));
    }
    let action = if truthy(&r["unit"]) { "Measured" } else { "Counted" };
    let mode = if truthy(&r["comparison"]) {
      format!(" ({})", plain(&r["comparison"]))
    } else {
      String::new()
    };
    let said = amount(measured, unit(r), r["comparison"] == "exact");
    out.push(format!("{action} {prefix}{said} against {}{mode}", plain(&r["name"])));
  }
  for read in list(a, "reads") {
    if let Some(drawn) = read.get("drawn_mm") {
      let exact = amount(&read["value"], "mm", full_readings(a));
      let drawn = amount(drawn, "mm", false);
      out.push(format!(
        "{} is {exact}. The rounded map points are {drawn} apart.",
        distance_label(read)
      ));
    }
  }
  if truthy(&a["no_place"]) {
    out.push("No map pin. The kinds in this key have no geometry.".into());
  }
  let mut pins = Vec::new();
  if truthy(&a["at"]) {
    let label = if truthy(&a["explicit"]) {
      "Marked"
    } else {
      "Default map pin (first position only)"
    };
    pins.push(format!("{label} {}", point(&a["at"])));
  }
  let shown = a["shown"].as_object().into_iter().flatten();
  pins.extend(shown.map(|(name, p)| format!("{name} {}", point(p))));
  if !pins.is_empty() {
    out.push(pins.join(" · ") + " (longitude, latitude in nanodegrees)");
  }
  out
}

/// The passing side of a comparison, including equality.
fn condition(r: &Value, limit: &Value) -> String {
  let edge = amount(&limit["value"], unit(r), false);
  if let Some(upper) = limit.get("upper") {
    return format!("at most {edge} or at least {}", amount(&upper["value"], unit(r), false));
  }
  let sense = match r["sense"].as_str().unwrap_or_default() {
    "at_most" => "at most",
    "at_least" => "at least",
    "below" => "less than",
    _ => "more than",
  };
  format!("{sense} {edge}")
}

fn limits(a: &Value) -> Vec<String> {
  let mut out = Vec::new();
  let (ends, readings) = (list(a, "ends"), list(a, "readings"));
  if ends.len() > 1 && !readings.is_empty() {
    out.push("Both ends must clear their active limits. Either can cause a finding.".into());
  }
  for end in ends {
    let cases = list(end, "cases");
    for case in cases {
      let mut subject = plain(&end["id"]);
      if cases.len() > 1 {
        let when = case["when"].as_object().into_iter().flatten();
        let tests: Vec<_> = when
          .filter(|(name, given)| cases.iter().any(|one| one["when"][name.as_str()] != **given))
          .map(|(name, given)| {
            if truthy(given) {
              let all: Vec<_> = given
                .as_array()
                .into_iter()
                .flatten()
                .map(|v| value(v, false))
                .collect();
              format!("{name} = {}", all.join(", "))
            } else {
              format!("{name} takes the default")
            }
          })
          .collect();
        subject += &format!(" if {}", tests.join(" and "));
      }
      let switch = &case["switch"];
      if truthy(switch) {
        let state = if truthy(&switch["value"]) {
          "Disabled"
        } else {
          "Enabled"
        };
        out.push(format!("{subject} · {state} by {}", origin(switch)));
      }
      if truthy(&case["off"]) || case["result"] == "off" {
        continue;
      }
      for (n, (r, limit)) in readings.iter().zip(list(case, "limits")).enumerate() {
        let mut comparison = format!("{subject} · Requires {}.", condition(r, limit));
        if let (Some(result), Some(measured)) = (limit.get("result"), r.get("measured")) {
          let result = match result.as_str().unwrap_or_default() {
            "pass" => "passes",
            "finding" => "fails",
            _ => "leaves the answer open",
          };
          let prefix = match a["bound"]["direction"].as_str().filter(|_| n == 0) {
            Some("lower") => "At least ",
            Some("upper") => "At most ",
            _ => "",
          };
          let said = amount(measured, unit(r), r["comparison"] == "exact");
          comparison += &format!(" {prefix}{said} {result}.");
        }
        out.push(comparison);
        out.push(format!("  {}", origin(limit)));
        if let Some(upper) = limit.get("upper") {
          out.push(format!("  {}", origin(upper)));
        }
      }
    }
  }
  out
}

fn origin(limit: &Value) -> String {
  let mut label = plain(&limit["name"]);
  if label == "off" {
    label += &format!(" = {}", value(&limit["value"], false));
  }
  if let Some(place) = limit.get("where") {
    let selector: Vec<_> = place
      .as_object()
      .into_iter()
      .flatten()
      .map(|(name, v)| format!("{name} = {}", value(v, false)))
      .collect();
    let number = plain(&limit["exception"]);
    label += &format!(" · exception {number} for {}", selector.join(", "));
  }
  let source = &limit["source"];
  if !truthy(source) {
    return label + " · source unrecorded";
  }
  label += &format!(" · {} {}", plain(&source["layer"]), location(source));
  if truthy(&source["shared"]) {
    label += &format!(" · shared {}", plain(&source["shared"]));
  }
  if truthy(&source["why"]) {
    label += &format!(" · {}", plain(&source["why"]));
  }
  label
}

fn no_verdict(a: &Value) -> Vec<String> {
  let gap = &a["gap"];
  let mut out = vec![match gap["reason"].as_str().unwrap_or_default() {
    "schema" => {
      "Correct the reported data and judge again. The invalid or missing data prevents this measurement.".into()
    }
    "outside_coverage" => format!(
      "Extend the verified {} survey to cover the whole search.",
      plain(&gap["about"])
    ),
    "missing_table" => format!(
      "Supply the {} table. Use [] only if it is known to be empty.",
      plain(&gap["about"])
    ),
    "missing_link" | "missing_value" | "not_in_data" | "missing_height" | "unknown_incoming" => {
      "Supply the missing observation and judge again.".into()
    }
    "cannot_measure" | "arithmetic" | "too_short" => {
      "The rule could not take this measurement. Check the recorded inputs before judging again.".into()
    }
    "horizon" => "The rule stopped measuring at its declared horizon.".into(),
    _ => "The rule gave no verdict. No change is established.".into(),
  }];
  if truthy(&a["alternatives"]) {
    let m = &a["missing"];
    for outcome in list(a, "alternatives") {
      let mut said = status(outcome).to_owned();
      if let Some(detail) = [&outcome["reason"], &outcome["why"]]
        .into_iter()
        .find(|one| truthy(one))
      {
        said += &format!(" · {}", plain(detail));
      }
      let value = value(&outcome["value"], false);
      out.push(format!(
        "If {}.{} = {value} → {said}",
        plain(&m["id"]),
        plain(&m["property"])
      ));
    }
  } else if !list(a, "readings").iter().any(|r| r.get("measured").is_some()) {
    out.push("The resulting measurement is unknown.".into());
    out.extend(possibilities(a));
  }
  out
}

fn change(a: &Value) -> Vec<String> {
  let finding = match a["status"].as_str().unwrap_or_default() {
    "gap" => return no_verdict(a),
    "finding" if a.get("changes").is_some() => true,
    "pass" if a.get("changes").is_some() => false,
    _ => return Vec::new(),
  };
  let mut out = Vec::new();
  let goal = if finding { "pass" } else { "produce a finding" };
  let (bound, together) = (truthy(&a["bound"]), truthy(&a["together"]));
  let changes = list(a, if together { "together" } else { "changes" });
  if together {
    if bound {
      out.push("Complete the missing survey. The exact change is unknown.".into());
    } else if changes.len() > 1 {
      out.push("All of these changes are needed together.".into());
    }
  }
  if changes.is_empty() {
    if bound {
      out.push("Complete the measurement first. Moving this bound alone cannot prove the opposite verdict.".into());
    } else {
      let which = if full_readings(a) { "reading" } else { "rounded reading" };
      out.push(format!(
        "No single {which} can reverse this verdict with all others fixed."
      ));
    }
    out.extend(edit(a));
    return out;
  }
  if finding {
    for read in list(a, "reads") {
      if is(read, &["knows_height"]) && read["value"] == false {
        out.push(format!("Check the missing height at {}.", point(&read["at"])));
      }
    }
  }
  let readings = list(a, "readings");
  for (n, change) in changes.iter().enumerate() {
    let delta = &change["delta"];
    let lead = if n > 0 && !together {
      "Or".to_owned()
    } else {
      format!("To {goal},")
    };
    let name = if readings.len() > 1 {
      format!(" for {}", plain(&change["name"]))
    } else {
      String::new()
    };
    let full = change["comparison"] == "exact";
    let target = amount(&change["to"], unit(change), full);
    let distance = |full| amount(&absolute(delta), unit(change), full);
    if bound && together && change["name"] == readings[0]["name"] {
      out.push(format!(
        "{lead} aim for a complete reading of {target}. The known bound is already {} away.",
        distance(full)
      ));
      continue;
    }
    let direction = if delta.as_f64() > Some(0.0) {
      "increase"
    } else {
      "decrease"
    };
    let quantity = if truthy(&change["unit"]) {
      "rounded measurement"
    } else {
      "count"
    };
    out.push(if full {
      format!(
        "{lead} one possible target{name} is {target} ({} {direction}).",
        distance(true)
      )
    } else {
      format!(
        "{lead} {direction} the {quantity}{name} by {}, to {target}.",
        distance(false)
      )
    });
  }
  out.extend(edit(a));
  out
}

fn absolute(number: &Value) -> Value {
  match number.as_i64() {
    Some(whole) => whole.unsigned_abs().into(),
    None => number.as_f64().map(f64::abs).into(),
  }
}

/// A target for the result does not identify the inputs that one should
/// change.
fn edit(a: &Value) -> Vec<String> {
  let mut out = vec!["The exact map edit is unknown. Recheck the comparison and its limits after any edit.".into()];
  let (reads, full) = (list(a, "reads"), full_readings(a));
  // A count does not identify entries to remove. Keep every actual lookup
  // below, including repeated ids at different indices.
  for read in reads {
    if is(read, &["written", "link_count"]) && truthy(&read["known"]) && read["value"].as_f64() > Some(1.0) {
      out.push(format!(
        "The rule read the size of {}.{} ({} entries). The count cannot say which to change.",
        plain(&read["id"]),
        plain(&read["property"]),
        plain(&read["value"])
      ));
      return out;
    }
  }
  // Show the inputs of a calculation without guessing the formula from
  // matching values. The evidence section retains the full trace.
  let mut inputs = Vec::new();
  for read in reads.iter().filter(|read| read["known"] != false) {
    if is(read, &["number_of", "text_of"]) {
      inputs.push(format!("{}.{}", plain(&read["id"]), self::read(read, full)));
    } else if is(read, &LENGTHS) {
      let label = if truthy(&read["constructed"]) {
        "constructed line".into()
      } else {
        plain(&read["id"])
      };
      inputs.push(format!(
        "length of {label} = {}",
        amount(&read["value"], unit(read), full)
      ));
    } else if is(read, &HEIGHTS) {
      inputs.push(self::read(read, full));
    }
  }
  if let [first @ .., last] = &inputs[..]
    && matches!(first.len(), 1 | 2)
  {
    out.push(format!("The rule read {} and {last}.", first.join(", ")));
  }
  out
}

/// Conditional comparisons, never predictions of what a repaired map will
/// contain, or even that it will emit this key.
fn possibilities(a: &Value) -> Option<String> {
  let ([end], [r]) = (list(a, "ends"), list(a, "readings")) else {
    return None;
  };
  let [case] = list(end, "cases") else { return None };
  let limit = list(case, "limits").first()?;
  let edge = amount(&limit["value"], unit(r), false);
  let fail = match r["sense"].as_str().unwrap_or_default() {
    "band" => format!(
      "between {edge} and {} (exclusive)",
      amount(&limit["upper"]["value"], unit(r), false)
    ),
    "at_most" => format!("> {edge}"),
    "at_least" => format!("< {edge}"),
    "above" => format!("≤ {edge}"),
    _ => format!("≥ {edge}"),
  };
  Some(format!(
    "If compared under this limit, a reading {} passes. A reading {fail} fails.",
    condition(r, limit)
  ))
}

fn problem(problem: &Value) -> String {
  let said = ["detail", "text", "expected"].into_iter().map(|name| &problem[name]);
  let said = said.clone().find(|one| truthy(one)).unwrap_or(&problem["expected"]);
  format!("{} [{}]", plain(said), plain(&problem["key"]))
}

fn gap(a: &Value) -> Vec<String> {
  let (gap, m) = (&a["gap"], &a["missing"]);
  let mut out = vec![format!("{} · {}", plain(&gap["reason"]), plain(&gap["about"]))];
  if truthy(&a["problem"]) {
    out.push(problem(&a["problem"]));
  }
  if let Some(id) = m.get("id") {
    let mut line = String::new();
    if let Some(row) = m.get("row") {
      line += &format!("{} row {} · ", plain(&m["kind"]), plain(row));
    }
    line += &plain(id);
    if truthy(&m["property"]) {
      line += &format!(".{}", plain(&m["property"]));
    }
    if truthy(&m["sample"]) {
      line += " height";
    }
    if truthy(&m["at"]) {
      line += &format!(" at {}", point(&m["at"]));
    }
    out.push(line);
    if truthy(&m["sample"]) {
      out.push("Survey this height. The limit applies to the rule’s measurement.".into());
    }
  }
  out
}

fn location(source: &Value) -> String {
  format!("{}:{}", plain(&source["file"]), plain(&source["line"]))
}

fn value(value: &Value, full: bool) -> String {
  if !full && let Some(number) = value.as_f64().filter(|_| value.is_f64()) {
    let text = format!("{number:.6}");
    return text.trim_end_matches('0').trim_end_matches('.').to_owned();
  }
  Dump {
    spaced: true,
    ..Dump::default()
  }
  .text(value)
}

fn reads(a: &Value) -> Vec<String> {
  let mut out = Vec::new();
  let reads = list(a, "reads");
  if reads.is_empty() && truthy(&a["readings"]) {
    out.push("No map reads were recorded for this comparison.".into());
  }
  let full = full_readings(a);
  let mut by_id: Vec<(String, Vec<String>)> = Vec::new();
  for r in reads {
    let mut label = read(r, full);
    if truthy(&r["code"]) {
      label += &format!(" · {}", location(&r["code"]));
    }
    let id = if truthy(&r["id"]) {
      plain(&r["id"])
    } else {
      "Rule".into()
    };
    match by_id.iter_mut().find(|one| one.0 == id) {
      Some((_, items)) => items.push(label),
      None => by_id.push((id, vec![label])),
    }
  }
  for (name, items) in by_id {
    let thing = list(a, "things")
      .iter()
      .rfind(|thing| thing["id"] == name.as_str() && thing.get("row").is_some());
    let place = thing.map_or(String::new(), |thing| {
      format!(" · {} row {}", plain(&thing["kind"]), plain(&thing["row"]))
    });
    out.push(name + &place);
    out.extend(items.into_iter().map(|item| format!("  {item}")));
  }
  if reads
    .iter()
    .any(|r| truthy(&r["constructed"]) && !is(r, &["position_count", "line_extend"]) && !truthy(&r["points"]))
  {
    out.push("The route of a constructed line is unknown from these reads.".into());
  }
  if reads.iter().filter(|r| is(r, &PLAN_DISTANCES)).count() > 1 && !truthy(&a["shown"]) {
    out.push("The trace leaves open which distances determined the answer.".into());
  }
  out
}

/// Name the operands even when both closest points are at the same place.
pub fn distance_label(r: &Value) -> String {
  let name = |field: &str| {
    if truthy(&r[field]) {
      plain(&r[field])
    } else {
      "the constructed line".into()
    }
  };
  let (start, end) = (name("id"), name("other"));
  let place = if truthy(&r["id"]) {
    format!("the place on {start}")
  } else {
    "the place".into()
  };
  match r["op"].as_str().unwrap_or_default() {
    "thing_distance" => format!("Shortest distance between drawings {start} and {end}"),
    "border_distance" => format!("Distance from {place} to the border of {end}"),
    "distance_to_thing" => format!("Distance from {place} to drawing {end}"),
    _ => "Plan distance".into(),
  }
}

fn read(r: &Value, full: bool) -> String {
  let op = r["op"].as_str().unwrap_or_default();
  let mut said = if r["known"] == false {
    "unknown".to_owned()
  } else {
    value(&r["value"], full)
  };
  if truthy(&r["unit"]) && said != "unknown" {
    said += &format!(" {}", plain(&r["unit"]));
  }
  let prop = r.get("property").map_or(String::new(), plain);
  let maybe = |name: &str| {
    if truthy(&r[name]) {
      point(&r[name])
    } else {
      String::new()
    }
  };
  let (at, to) = (maybe("at"), maybe("to"));
  let other = || plain(&r["other"]);
  let selected = truthy(&r["selected"]);
  match op {
    "selector" => {
      let all: Vec<_> = list(r, "values").iter().map(|v| value(v, false)).collect();
      let known = if !truthy(&r["known"]) {
        "unknown".into()
      } else if all.is_empty() {
        "null".into()
      } else {
        all.join(", ")
      };
      return format!("{prop} = {known} (selector)");
    }
    "parent" => return format!("{prop} = {said} (direct link)"),
    "incoming" => return format!("{prop} in source row order = {said}"),
    "links_to" => return format!("{prop} names {} = {said}", other()),
    "precedes" => return format!("comes before {} = {said}", other()),
    "link_count" | "written" => return format!("{prop} entries = {said}"),
    "link_at" => return format!("{prop}[{}] = {said}", plain(&r["index"])),
    "rule_input" => {
      let source = serde_json::json!({"name":prop,"source":r["source"]});
      return format!("input {prop} = {said} · {}", origin(&source));
    }
    "each" | "number_of" | "text_of" | "rule_also" => return format!("{prop} = {said}"),
    "near_place"
    | "near_thing"
    | "near_place_drawn"
    | "near_place_if_covered"
    | "near_thing_drawn"
    | "near_thing_if_covered" => {
      let tables: Vec<_> = list(r, "tables").iter().map(plain).collect();
      let center = if at.is_empty() {
        String::new()
      } else {
        format!(" of {at}")
      };
      let selected = if selected { "selected " } else { "" };
      let within = plain(&r["within_mm"]);
      return format!("{} within {within} mm{center} · {selected}{said}", tables.join(", "));
    }
    "crossings" | "own_crossings" => {
      let line = if truthy(&r["constructed"]) {
        "constructed line · "
      } else {
        ""
      };
      let label = if selected { "selected crossing" } else { "crossings" };
      let other = if truthy(&r["other_points"]) {
        "constructed line".into()
      } else {
        r.get("other").map_or("itself".into(), plain)
      };
      let all = points(&r["value"]);
      let all = if all.is_empty() { "none" } else { &all };
      return format!("{line}{label} with {other} · {all}");
    }
    "line_extend" => {
      return if truthy(&r["known"]) {
        format!("constructed line · vertex {said} at {at}")
      } else {
        format!("cannot add {at} to constructed line")
      };
    }
    "emit_begin" => return format!("check at {at}"),
    "along_change" => return format!("height change over {}", amount(&r["over_mm"], "mm", false)),
    "along_open" => {
      let right = value(&r["right"], false);
      return format!("{} profile along {said} and {right}", plain(&r["field"]));
    }
    "along_read" | "along_stat" => {
      let mut label = plain(&r["how"]);
      if let Some(offset) = r.get("offset_mm") {
        label += &format!(" {}", amount(offset, "mm", false));
      }
      if op == "along_stat" {
        label += &format!(" = {said}");
      }
      return label;
    }
    "turn_deg" => return format!("turn from {}° to {}° = {said}", plain(&r["before"]), plain(&r["after"])),
    "left_of" => return format!("offset of {} left of {at} to {to} = {said}", point(&r["point"])),
    "geometry_height" | "vertex_height" => return format!("height at {at} = {said}"),
    "knows_height" => return format!("height known at {at} = {said}"),
    _ => {}
  }
  if PLAN_DISTANCES.contains(&op) {
    let mut label = format!("{} = {said}", distance_label(r));
    if !at.is_empty() && !to.is_empty() {
      label += &if r["value"].as_f64() == Some(0.0) {
        format!(" · {at}")
      } else {
        format!(" · {at} to {to}")
      };
    }
    return label;
  }
  let mut label = match op {
    "line_length" | "geometry_length" => "length along the line".to_owned(),
    "reading_length" if truthy(&r["after"]) => "distance along".into(),
    "reading_length" if r["field"] == "change" => "height change".into(),
    "reading_length" if r["field"] == "above" => "height difference".into(),
    "reading_length" if r["field"] == "height" => "height".into(),
    _ => op.replace('_', " "),
  };
  if truthy(&r["constructed"]) {
    label = format!("constructed line · {label}");
  }
  if !at.is_empty() {
    label += &format!(" {at}");
  }
  if !to.is_empty() {
    label += &format!(" to {to}");
  }
  if r.get("value").is_some() {
    label += &format!(" = {said}");
  }
  label
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::read;

  #[test]
  fn a_window_and_its_signed_change_are_lengths() {
    let window = json!({"op":"along_change", "over_mm":5000, "known":true});
    let change = json!({"op":"reading_length", "field":"change", "value":-800, "unit":"mm"});
    assert_eq!(read(&window, false), "height change over 5000 mm");
    assert_eq!(read(&change, false), "height change = -800 mm");
  }
}
