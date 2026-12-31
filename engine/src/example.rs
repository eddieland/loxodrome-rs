//! Examples of a rule: small maps in meters, and what the rule says there.
//!
//! Each is drawn at several places on the Earth, so that a rule that measures
//! in degrees does not pass. The host opens one after the other, judges it like
//! any map, and hands back what was said.

use std::collections::BTreeMap;

use loxodrome_digest::codes::{Code, Diagnostic};
use serde::Deserialize;
use serde_json::{Map as Object, Value, json};

use crate::judge::on;
use crate::map::Map;
use crate::measure::{Home, drawn_at};
use crate::rows::edit;
use crate::rule::quantity;
use crate::schema::Schema;
use crate::session::with;

/// Where examples are drawn: longitude, latitude, and by how much they are
/// turned to the left, all in degrees. Near the line where the date changes and
/// far from the equator, a rule that measures by itself in degrees gives itself
/// away.
const HOMES: [[f64; 3]; 4] = [
  [0.0, 0.0, 0.0],
  [100.0, 45.0, 90.0],
  [179.999_9, -17.0, 200.0],
  [-40.0, 70.0, 315.0],
];
/// So far may a place be from where the example says, in micrometers.
const NEAR_UM: f64 = 2_000.0;

// Follow the actual .nearest result, not every pin from a rule that used it.
// Place handles increase within a judgement. Only examples keep this list.
#[derive(Default)]
pub(crate) struct Pins {
  pub nearest: Vec<i32>,
  pub shown: BTreeMap<String, i32>,
}

/// A small map and its expected findings and gaps. An empty list can
/// mean a pass or a skipped comparison.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Example {
  name: String,
  things: Vec<Drawn>,
  expect: Vec<Expected>,
  /// It is never turned, for a rule that compares with north.
  #[serde(default)]
  north_up: bool,
}

/// A thing, with positions in meters east and north. What `values` do not name
/// is not known.
#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct Drawn {
  kind: String,
  id: String,

  #[serde(default)]
  values: BTreeMap<String, Value>,
}

/// A finding or a gap. A link is `A/B`.
#[derive(Debug, Clone, Deserialize)]
#[serde(untagged, deny_unknown_fields)]
enum Expected {
  Finding {
    on: String,
    value: Option<Value>,
    reason: Option<String>,
    limit: Option<String>,
    tolerance: Option<Box<Value>>,
    // Require the field. Null asserts the absence of a pin, never a wildcard.
    #[serde(deserialize_with = "Deserialize::deserialize")]
    at: Option<[f64; 2]>,
    #[serde(default)]
    shown: BTreeMap<String, [f64; 2]>,
  },
  Gap {
    on: String,
    reason: String,
  },
}

impl Example {
  pub(crate) fn check_findings(&self, measured: Option<&crate::rule::Limit>) -> Result<(), String> {
    for expected in &self.expect {
      if let Expected::Finding {
        on,
        value,
        reason,
        limit,
        tolerance,
        ..
      } = expected
      {
        let Some(primary) = measured else {
          reason_alone(
            on,
            reason.as_deref(),
            value.is_some(),
            limit.is_some() || tolerance.is_some(),
          )?;
          continue;
        };
        if reason.is_some() || value.is_none() {
          let of = |key: &str| primary.value[key].as_str();
          let such = match (of("of"), of("unit")) {
            (Some("Length"), Some(unit @ ("mm" | "m"))) => format!("{unit}(3)"),
            (Some(quantity), Some(unit)) => format!("{quantity}(3, \"{unit}\")"),
            _ => "3".to_owned(),
          };
          return Err(format!(
            "{on}: the rule measures, so expect the reading in place of a reason, such as fails(\"{on}\", {such}) \
             for {}",
            primary.name
          ));
        }
      }
    }
    Ok(())
  }
}

/// A rule without a number is expected to give its reason and nothing else.
fn reason_alone(on: &str, reason: Option<&str>, value: bool, comparison: bool) -> Result<(), String> {
  match reason {
    _ if value => Err(format!(
      "{on}: the rule answers with a reason and measures nothing. Expect that reason in place of the number, \
       such as fails(\"{on}\", \"not signed\")"
    )),
    Some(reason) if loxodrome_digest::module::valid_reason(reason) && !comparison => Ok(()),
    Some(_) if comparison => Err(format!(
      "{on}: expect a reason alone for a decision. It has no limit to break and no reading to come close to, \
       so leave out .breaking(…) and .within(…)"
    )),
    _ => Err(format!(
      "{on}: expect a reason alone for a decision, as visible text on one line, up to 512 UTF-8 bytes"
    )),
  }
}

/// At the source boundary the original count is still available. Inspect
/// only surveyed vertices. Quantities in other fields keep their rounding.
pub(crate) fn check_heights(schema: &Schema, examples: &Value) -> Result<(), String> {
  for example in examples.as_array().into_iter().flatten() {
    for thing in example["things"].as_array().into_iter().flatten() {
      let Some(kind) = thing["kind"].as_str().and_then(|name| schema.kind(name).ok()) else {
        continue;
      };
      for p in schema.of(kind).filter(|p| p.geometry() && p.survey() != 0) {
        let (Some(unit), Some(vertices)) = (p.unit.as_deref(), thing["values"][&p.name].as_array()) else {
          continue;
        };
        for (i, vertex) in vertices.iter().enumerate() {
          let Some(z) = vertex.get(2) else { continue };
          let result = if z.is_object() {
            crate::rule::height(schema, z, unit)
          } else if let Some(count) = z.as_f64() {
            crate::rows::exact(count).ok_or_else(|| crate::rows::height_advice(unit))
          } else {
            continue;
          };
          result.map_err(|why| {
            let name = example["name"].as_str().unwrap_or("example");
            format!("{name}, {} vertex {i}: {why}", p.column())
          })?;
        }
      }
    }
  }
  Ok(())
}

/// Start a fresh check and count four drawings per example, including
/// one near the date line. Clears recorded boundary coverage.
///
/// # Errors
/// The rule is closed, the suite is empty or no example expects a finding.
pub fn example_count(rule: i32) -> Result<usize, String> {
  suite(rule).map_err(String::from)
}

/// Count the drawings for an ordinary check, keeping the refusal code.
///
/// # Errors
/// A closed rule, an empty suite or no expected finding.
pub fn suite(rule: i32) -> Result<usize, Diagnostic> {
  count(rule, true)
}

/// Start a fresh run. Fuzz can probe a work in progress before its author
#[doc = "has added a failing example. The normal host always requires one.\n"]
/// # Errors
/// Refuses an unknown rule or, if requested, an incomplete suite.
pub fn drawings(rule: i32, require_finding: bool) -> Result<usize, String> {
  count(rule, require_finding).map_err(String::from)
}

fn count(rule: i32, require_finding: bool) -> Result<usize, Diagnostic> {
  crate::judge::on_diagnostic(rule, |rule| {
    let all = &rule.section.examples;
    if require_finding && all.is_empty() {
      return Err(Code::EmptySuite.error(Code::EmptySuite.sentence()));
    }
    rule.edges.clear();
    let mut expected = all.iter().flat_map(|one| &one.expect);
    if require_finding && !expected.any(|one| matches!(one, Expected::Finding { .. })) {
      return Err(Code::NoFailure.error(Code::NoFailure.sentence()));
    }
    Ok(all.len() * HOMES.len())
  })
}

/// Select a drawing by zero-based index. Each example runs at four
/// origins. A north-up drawing suppresses rotation. Examples use the
#[doc = "built-in settings. Drop the map after [`example_differs`].\n\n# Errors"]
/// Closed rule, invalid index, impossible drawing or unexpected schema defect.
pub fn example_open(rule: i32, number: usize) -> Result<i32, String> {
  let map = on(rule, |rule| {
    let (example, home) = rule.example(number)?;
    let drawn = example
      .draw(&rule.schema, home)
      .map_err(|error| example.about(number, &error))?;
    let mut map = Map::new((*rule.schema).clone())?;
    edit(&mut map, &drawn.to_string()).map_err(|error| example.about(number, &error))?;
    // Examples may deliberately demonstrate a blocked read.
    for problem in map.validation("")?.findings {
      // A schema finding carries the raw id. Expectations use escaped
      // keys, including a second id for each. Compare the full key later.
      let first = problem["subjects"][0].as_str().map(crate::judge::key_part);
      // Missing targets affect only rules that follow those links.
      if problem["rule"] != "schema.missing_target"
        && !example.expect.iter().any(|e| {
          matches!(e, Expected::Gap { on, reason } if reason == "schema" && on.split('/').next() == first.as_deref())
        })
      {
        let mut why = format!("the example does not fit the schema: {}", problem["detail"]);
        // The finding itself is part of the kept map's digest.
        if problem["rule"] == "schema.height"
          && let (Some(kind), Some(name)) = (problem["kind"].as_str(), problem["property"].as_str())
        {
          why.push_str(". ");
          why.push_str(&crate::rows::advice(&rule.schema, kind, name));
        }
        return Err(example.about(number, &why));
      }
    }
    Ok(map)
  })?;
  let map = with(|session| session.hold_map(map));
  // Whatever a profile says, an example is judged by what the rule was built
  // with.
  on(rule, |rule| {
    rule.draws(map);
    Ok(map)
  })
}

/// Compare the current drawing at its zero-based index. A reported
/// pin may differ by up to 2,000 µm, inclusive. This tolerance applies
/// only to examples. See the [comparison](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/example.rs).
/// An expectation mismatch is text inside `Ok`.
/// What the example expects and the rule did not say, empty if all is well.
/// Call it once everything on the map is judged, in place of
#[doc = "[`judge_said`](crate::judge::judge_said).\n\n# Errors\nSays what the rule or its host did wrong."]
pub fn example_differs(rule: i32, number: usize) -> Result<String, String> {
  Ok(difference(rule, number)?.map_or_else(String::new, |error| error.message))
}

/// As [`example_differs`], retaining the reason for each mismatch.
///
/// # Errors
/// An invalid handle, drawing index or rule answer.
pub fn difference(rule: i32, number: usize) -> Result<Option<Diagnostic>, Diagnostic> {
  let said = crate::judge::example_answers(rule)?;
  on(rule, |rule| {
    let (example, home) = rule.example(number)?;
    let mut differs = example.differs(rule, home, &said).err();
    let declared = &rule.section.rule;
    if differs.is_none()
      && let Some(limit) = &declared.limit
      && (!declared.numbers.is_empty() || !declared.ends.is_empty() || limit.break_at)
      && number + 1 == rule.section.examples.len() * HOMES.len()
    {
      let names = declared
        .numbers
        .iter()
        .chain(&declared.ends)
        .filter(|n| n.stricter != 0)
        .map(|n| (&n.name, n.break_at));
      for (name, break_at) in std::iter::once((&limit.name, limit.break_at)).chain(names) {
        let [at, beyond] = rule.edges.get(name).copied().unwrap_or_default();
        if !at || !beyond {
          let exact = rule.holds().is_exact(&limit.name, name);
          let what = match (exact, break_at, at) {
            (true, _, true) => "a finding within one unit of",
            (true, _, false) => "a pass within one unit of",
            (false, true, true) => "a finding exactly at",
            (false, true, false) => "a pass one unit inside",
            (false, false, true) => "a finding one unit beyond",
            (false, false, false) => "a pass exactly at",
          };
          differs = Some(Code::Edge.error(format!("add an example with {what} {name}")));
          break;
        }
      }
    }
    Ok(differs.map(|error| error.code.error(example.about(number, &error.message))))
  })
  .map_err(|e| Code::ExampleRun.error(e))
}

impl crate::judge::Rule {
  /// An example and where it is drawn, by the number of the map.
  fn example(&self, number: usize) -> Result<(Example, [f64; 3]), String> {
    let example = self.section.examples.get(number / HOMES.len());
    let example = example.cloned().ok_or("there is no such example")?;
    let [lon, lat, turned] = HOMES[number % HOMES.len()];
    let turned = if example.north_up { 0.0 } else { turned };
    Ok((example, [lon, lat, turned]))
  }
}

impl Example {
  /// A text about it, with where it was drawn away from the equator.
  fn about(&self, number: usize, text: &str) -> String {
    let at = number % HOMES.len();
    let [lon, lat, turned] = HOMES[at];
    let place = if at == 0 {
      String::new()
    } else {
      let turned = if self.north_up { 0.0 } else { turned };
      format!(", drawn at {lon} longitude, {lat} latitude and turned by {turned} degrees")
    };
    format!("{}{place}: {text}", self.name)
  }

  /// The example as rows, each quantity in its smallest unit.
  fn draw(&self, schema: &Schema, [lon, lat, turned]: [f64; 3]) -> Result<Value, String> {
    // An example draws the entire population, including zero of a kind.
    let mut all = json!({ "crs":schema.crs,"units": {} });
    for table in schema.tables() {
      all[&table.name] = json!([]);
    }
    for one in &self.things {
      let kind = schema.kind(&one.kind)?;
      let mut row = Object::new();
      row.insert("id".to_owned(), json!(one.id));
      for (name, value) in &one.values {
        let of = |error: String| format!("{}.{name}: {error}", one.kind);
        if let Some(p) = schema.of(kind).find(|p| p.geometry() && p.name == *name) {
          let vertex = |(i, v): (usize, &Value)| -> Result<Value, String> {
            let mut point = v
              .as_array()
              .filter(|v| v.len() >= 2)
              .ok_or("expected east and north")?
              .clone();
            let xy = [point[0].as_f64().ok_or("east")?, point[1].as_f64().ok_or("north")?];
            let pos = drawn_at(lat, lon, turned, xy).ok_or("a position is no place")?.position;
            point[0] = pos.lon_ndeg.into();
            point[1] = pos.lat_ndeg.into();
            if let Some(z) = point.get_mut(2).filter(|v| v.is_object()) {
              let unit = p.unit.as_deref().ok_or("unexpected height")?;
              // Modules, including those in kept runs, have always rounded
              // quantities to whole micrometres before testing the survey unit.
              let (um, what) = quantity(schema, z)?.ok_or("expected a Length")?;
              if what != "Length" {
                return Err("expected a Length".into());
              }
              let h = um / schema.quantities["Length"][unit];
              if (h - h.round()).abs() > 1e-8 {
                return Err(format!("vertex {i}: {}", crate::rows::height_advice(unit)));
              }
              *z = json!(h.round() as i64);
            }
            Ok(Value::Array(point))
          };
          let path = |v: &Value| -> Result<Value, String> {
            v.as_array()
              .ok_or("expected vertices")?
              .iter()
              .enumerate()
              .map(vertex)
              .collect()
          };
          let grid = match p.holds.as_str() {
            _ if value.is_null() => Value::Null,
            "point" => vertex((0, value))?,
            "polygon" => json!({"shell":path(&value["shell"])?}),
            _ => path(value)?,
          };
          row.insert(name.clone(), grid);
          continue;
        }
        let there = schema.of(kind).find(|one| one.name == *name);
        let Some((base, quantity)) = quantity(schema, value).map_err(of)? else {
          let there = there.filter(|there| !value.is_null() && schema.quantities.contains_key(&there.holds));
          if let Some(there) = there {
            return Err(format!(
              "{} is a {}, so write it with a unit, not {value}",
              there.column(),
              there.holds
            ));
          }
          row.insert(name.clone(), value.clone());
          continue;
        };
        if let Some(there) = there.filter(|there| there.holds != quantity) {
          return Err(format!("{} is a {}, and this is {value}", there.column(), there.holds));
        }
        let smallest = schema.quantities[&quantity].iter().find(|(_, count)| **count == 1.0);
        all["units"][&one.kind][name] = json!(smallest.map(|(unit, _)| unit));
        row.insert(name.clone(), json!(base));
      }
      match &mut all[&one.kind] {
        Value::Array(rows) => rows.push(row.into()),
        none => *none = json!([row]),
      }
    }
    Ok(all)
  }

  // Only raw decimals changed from rejected to valid. A Length in a saved
  // module still goes through the original quantity conversion in draw().
  fn decimal_heights(&self, schema: &Schema, on: &str) -> Vec<String> {
    let mut heights = Vec::new();
    let subjects = on.split('#').next().unwrap_or(on);
    for thing in &self.things {
      let id = crate::judge::key_part(&thing.id);
      if !subjects.split(['/', '@']).any(|part| part == id) {
        continue;
      }
      let Ok(kind) = schema.kind(&thing.kind) else { continue };
      for p in schema.of(kind).filter(|p| p.geometry() && p.survey() != 0) {
        let (Some(unit), Some(vertices)) = (p.unit.as_deref(), thing.values.get(&p.name).and_then(Value::as_array))
        else {
          continue;
        };
        for vertex in vertices {
          if let Some(z) = vertex.get(2).filter(|v| v.is_f64())
            && let Some(n) = z.as_f64().and_then(crate::rows::exact)
            && crate::rows::scaled_height(p, n).is_some()
          {
            heights.push(format!("{z} {unit}"));
          }
        }
      }
    }
    heights
  }

  fn differs(&self, rule: &crate::judge::Rule, home: [f64; 3], said: &Value) -> Result<(), Diagnostic> {
    let list = |name: &str| said[name].as_array().cloned().unwrap_or_default();
    let (mut findings, mut gaps) = (list("findings"), list("gaps"));
    let absent = said["not_in_data"].as_object().is_some_and(|absent| !absent.is_empty());
    let mut told: Vec<String> = findings
      .iter()
      .map(|one| {
        if let Some(reason) = one["reason"].as_str() {
          format!("{} {reason}", text(&one["key"]))
        } else {
          format!("{} {} {}", text(&one["key"]), one["measured"], text(&one["unit"]))
        }
      })
      .map(|one| one.trim_end().to_owned())
      .collect();
    for one in &gaps {
      let (subject, reason, about) = (text(&one["key"]), text(&one["reason"]), text(&one["about"]));
      told.push(format!("{subject} no verdict, {reason} ({about})"));
    }
    for (column, count) in said["not_in_data"].as_object().into_iter().flatten() {
      told.push(format!("{count} things no verdict, {column} is not in the data"));
    }
    let told = if told.is_empty() {
      "everything passes".to_owned()
    } else {
      told.join("; ")
    };
    let prefix = crate::judge::key_part(&rule.section.rule.id);
    for expected in &self.expect {
      match expected {
        Expected::Gap { on, reason } => {
          let key = format!("{prefix}/{on}");
          let found = gaps
            .iter()
            .position(|one| one["key"] == key && one["reason"] == **reason);
          if found.is_none() && reason == "schema" {
            let heights = self.decimal_heights(&rule.schema, on);
            if !heights.is_empty() {
              return Err(Code::ExpectedGap.error(format!(
                "expected a schema gap on {on}. Whole decimal heights are now valid ({}). \
                 The rule reported “{told}”. Update the expected result and rebuild the rule.",
                heights.join(", ")
              )));
            }
          }
          gaps.swap_remove(
            found.ok_or_else(|| Code::ExpectedGap.error(format!("no {reason} on {on}. It says: {told}")))?,
          );
        }
        Expected::Finding {
          on,
          value,
          reason,
          at,
          shown,
          limit,
          tolerance,
        } => {
          let key = format!("{prefix}/{on}");
          let found = findings
            .iter()
            .position(|one| one["key"] == *key && one["reason"].as_str() == reason.as_deref());
          let found = findings.swap_remove(
            found.ok_or_else(|| Code::ExpectedFinding.error(format!("no finding on {on}. It says: {told}")))?,
          );
          if let Some(reason) = reason {
            reason_alone(
              on,
              Some(reason),
              value.is_some(),
              limit.is_some() || tolerance.is_some(),
            )
            .map_err(|e| Code::Expectation.error(e))?;
          } else {
            let value = value
              .as_ref()
              .ok_or_else(|| Code::Expectation.error("expect a value or a failure reason"))?;
            let name = text(&found["limit"]["name"]);
            if let Some(expected) = limit
              && expected != name
            {
              return Err(Code::Limit.error(format!("{on}: broke {name}, expected {expected}")));
            }
            let unit = rule
              .section
              .rule
              .numbers
              .iter()
              .find(|n| n.name == name)
              .map_or(&rule.unit, |n| &n.unit);
            let exact = found["limit"]["comparison"] == "exact";
            let expected = if exact {
              unit
                .expected_base(&rule.schema, value)
                .map_err(|e| Code::Expectation.error(e))?
            } else if found["limit"]["round_to"].as_f64().is_some_and(|s| s.fract() != 0.) {
              unit
                .expected_base(&rule.schema, value)
                .map_err(|e| Code::Expectation.error(e))?
                / unit.factor
            } else {
              unit
                .count(&rule.schema, value)
                .map_err(|e| Code::Expectation.error(e))?
            };
            let tolerance = match tolerance {
              Some(value) => {
                let distance = unit
                  .expected_base(&rule.schema, value)
                  .map_err(|e| Code::Expectation.error(e))?;
                if !exact || distance <= 0. {
                  return Err(
                    Code::Tolerance.error(format!("{on}: use a positive tolerance only for an exact quantity")),
                  );
                }
                distance
              }
              None => 0.,
            };
            let measured = if exact { &found["base"] } else { &found["measured"] };
            // A fractional base unit can make subtracting the readings
            // overshoot an inclusive endpoint. Form both endpoints once.
            let accepted = expected - tolerance..=expected + tolerance;
            if !measured.as_f64().is_some_and(|m| accepted.contains(&m)) {
              let count = if exact {
                crate::rule::named_count(expected, unit.factor)
              } else {
                expected
              };
              let unit = &unit.name;
              return Err(
                Code::Reading.error(format!("{on}: {} {unit} measured, {count} expected", found["measured"])),
              );
            }
          }
          if at.is_none() != (found["no_place"] == true) {
            return Err(Code::Pin.error(if at.is_none() {
              format!("{on}: expected no place, but the finding has a pin")
            } else {
              format!("{on}: expected a pin, but the finding has no place")
            }));
          }
          let places = shown.iter().map(|(name, at)| (name.as_str(), at));
          for (name, at) in at.iter().map(|p| ("", p)).chain(places) {
            let there = if name.is_empty() {
              &found["at"]
            } else {
              &found["shown"][name]
            };
            if there.is_null() {
              return Err(Code::Witness.error(format!(
                "{on}: the finding does not show {name}. The rule gives a place its name, \
                 as in check(…, {name}=place) or .show({name}=place)"
              )));
            }
            let apart = apart_um(home, *at, there).ok_or_else(|| Code::Pin.error("a position is no place"))?;
            if apart > NEAR_UM {
              let what = if name.is_empty() { "the finding" } else { name };
              let hint = if found["nearest"][name] == true {
                "\n  two places may be equally near, use nearest_pin"
              } else {
                ""
              };
              return Err(Code::Pin.error(format!(
                "{on}: {what} points {:.0} mm away from ({}, {}){hint}",
                apart / 1e3,
                at[0],
                at[1]
              )));
            }
          }
        }
      }
    }
    if !findings.is_empty() {
      return Err(Code::ExtraFinding.error(format!("a finding that is not expected. It says: {told}")));
    }
    if let Some(gap) = gaps.first() {
      let (key, reason, about) = (text(&gap["key"]), text(&gap["reason"]), text(&gap["about"]));
      return Err(Code::ExtraGap.error(format!(
        "unexpected gap on {key} ({reason}, {about}). If intended, expect this gap in the example."
      )));
    }
    if absent {
      return Err(Code::AbsentColumn.error(format!("no verdict where one is expected. It says: {told}")));
    }
    Ok(())
  }
}

fn text(value: &Value) -> &str {
  value.as_str().unwrap_or_default()
}

fn apart_um([lon, lat, turned]: [f64; 3], at: [f64; 2], there: &Value) -> Option<f64> {
  let one = drawn_at(lat, lon, turned, at)?;
  let degrees = |name: &str| Some(there[name].as_f64()? / 1e9);
  let other = drawn_at(degrees("lat_ndeg")?, degrees("lon_ndeg")?, 0.0, [0.0, 0.0])?;
  Some(Home::at(&one).distance_um(&one, &other))
}

#[cfg(test)]
mod tests {
  use super::{Example, HOMES, reason_alone};
  use crate::frame::nearest_on_segment;
  use crate::measure::{Home, drawn_at, nearest};
  use crate::tests::open;

  #[test]
  fn the_strict_nearest_kerb_end_changes_when_the_example_turns() {
    let ends = HOMES.map(|[lon, lat, turn]| {
      let draw = |xy| drawn_at(lat, lon, turn, xy).unwrap();
      let start = draw([5., 5.]);
      let home = Home::at(&start);
      let mut map = open();
      let kerb = map.make_line();
      for xy in [[0., 0.], [5., -5.], [10., 0.]] {
        map.lengthen(kerb, &draw(xy)).unwrap().unwrap();
      }
      let frame = home.plane_from(&start);
      let right = frame.project_all(map.ecef(kerb));
      let distances = [0, 1].map(|i| nearest_on_segment(frame.project(start.ecef), &right[i..]).0);
      let display = crate::measure::nearest_pin(&map, &home, kerb, &start).unwrap();
      assert!(home.distance_um(&display, &draw([0., 0.])) < 200.);
      let pin = nearest(&map, &home, kerb, &start).unwrap();
      let end = usize::from(distances[1] < distances[0]);
      assert!(home.distance_um(&pin, &draw([10. * end as f64, 0.])) < 200.);
      end
    });
    assert_eq!(ends, [0, 1, 0, 1]);
  }

  #[test]
  fn a_reason_stands_alone_and_the_refusal_names_what_is_wrong() {
    let long = "n".repeat(513);
    let said = |reason, value, comparison| reason_alone("P", reason, value, comparison);
    assert_eq!(said(Some("not signed"), false, false), Ok(()));
    for (reason, value, comparison, says) in [
      (None, true, false, "in place of the number"),
      (Some("not signed"), false, true, "leave out .breaking(…) and .within(…)"),
      (Some(" "), false, false, "visible text"),
      (Some(long.as_str()), false, false, "up to 512 UTF-8 bytes"),
      (None, false, false, "expect a reason alone"),
    ] {
      let error = said(reason, value, comparison).unwrap_err();
      assert!(error.starts_with("P: ") && error.contains(says), "{error}");
      assert!(value || !error.contains("in place of"), "{error}");
    }
  }

  #[test]
  fn an_example_reports_longitude_first_and_the_actual_turn() {
    let example = Example {
      name: "North up".into(),
      things: Vec::new(),
      expect: Vec::new(),
      north_up: true,
    };
    assert_eq!(
      example.about(2, "no finding"),
      "North up, drawn at 179.9999 longitude, -17 latitude and turned by 0 degrees: no finding"
    );
  }
}
