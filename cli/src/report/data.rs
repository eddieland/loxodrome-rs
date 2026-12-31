//! Count the entire run before choosing rows and looking up their drawings.

use std::collections::{HashMap, HashSet};
use std::f64::consts::PI;
use std::path::Path;

use serde_json::{Map, Value, json};

use crate::explain::{list, parts};
use crate::spelling::truthy;

/// Most entries of one list in the page.
const KEEP: usize = 1500;
/// Most vertices of all drawings together.
const VERTICES: usize = 300_000;
/// Surroundings of the drawings that carry no name.
const CONTEXT: usize = 500;
const DRAWINGS: [&str; 5] = ["point", "line", "line_z", "line_maybe_z", "polygon"];
/// Findings of the schema about rows that the map still holds.
const LIVE: [&str; 4] = [
  "schema.height",
  "schema.required",
  "schema.invalid_unit",
  "schema.missing_target",
];

type Cell = (i64, i64, i64);

/// Collect portable evidence without copying private attributes or the code of
/// a rule. Only a kept run has `ordinals`, and only live rows.
pub fn snapshot(run: Value, layout: &Value, rows: &Value, rules: Value, ordinals: Option<&Value>) -> Value {
  let mut main = select(&run);
  let mut trial = select(&run["tried"]);
  let wanted = subjects(&main, &trial);
  let rejected = list(&main, "findings").iter().filter(|one| truthy(&one["rejected"]));
  let rejected: HashSet<_> = rejected.map(|one| (text(&one["kind"]), one["row"].as_u64())).collect();
  let mut drawings = Drawings {
    things: Map::new(),
    context: Vec::new(),
    omitted: 0,
    left: VERTICES,
    nearby: HashSet::new(),
  };
  for part in [&mut main, &mut trial] {
    drawings.routes(part, "findings");
  }
  for part in [&mut main, &mut trial] {
    drawings.routes(part, "gaps");
  }
  drawings.draw(layout, rows, &wanted, &rejected, ordinals);
  let kinds = list(layout, "kinds").iter();
  let about: Map<_, _> = kinds
    .clone()
    .map(|kind| (text(&kind["name"]), kind["about"].clone()))
    .collect();
  let fields = |kind| fields(layout, kind).map(|one| (text(&one["name"]), one["about"].clone()));
  let fields: Map<_, _> = kinds
    .map(|kind| (text(&kind["name"]), fields(kind).collect::<Map<_, _>>().into()))
    .collect();
  // A fatal problem can repeat the entire rejected input in "found".
  let problems = list(&run, "problems").iter();
  let problems: Vec<_> = problems
    .map(|one| json!({"key":one["key"],"fatal":one["fatal"],"text":one["text"]}))
    .collect();
  let mut run = run;
  if let (Value::Object(run), Value::Object(main)) = (&mut run, main) {
    run.extend(main);
  }
  run["tried"] = trial;
  run["problems"] = problems.into();
  json!({
    "run": run,
    "schema": {"name":layout["name"],"version":layout["version"],"digest":layout["digest"]},
    "about": about,
    "fields": fields,
    "rules": rules,
    "things": drawings.things,
    "context": drawings.context,
    "omittedDrawings": drawings.omitted,
    "bound": KEEP,
  })
}

fn text(value: &Value) -> String {
  value.as_str().unwrap_or_default().to_owned()
}

/// The ids that a selected entry names.
fn subjects(main: &Value, trial: &Value) -> HashSet<String> {
  let mut wanted = HashSet::new();
  for part in [main, trial] {
    for one in ["findings", "gaps", "skipped"].iter().flat_map(|name| list(part, name)) {
      wanted.extend(list(one, "subjects").iter().map(text));
    }
    for key in list(part, "passed") {
      if let Ok((_, ids)) = parts(key.as_str().unwrap_or_default()) {
        wanted.extend(ids);
      }
    }
  }
  wanted
}

/// Places in a list, by rule in the order of the first one.
#[derive(Default)]
struct Groups(Vec<Vec<usize>>, HashMap<String, usize>);

impl Groups {
  fn push(&mut self, rule: &str, at: usize) {
    let group = *self.1.entry(rule.to_owned()).or_insert_with(|| {
      self.0.push(Vec::new());
      self.0.len() - 1
    });
    self.0[group].push(at);
  }

  /// An even share for each rule. Short groups leave theirs to the others.
  fn share(mut self, mut budget: usize) -> Vec<usize> {
    self.0.sort_by_key(Vec::len);
    let count = self.0.len();
    let mut kept = Vec::new();
    for (n, group) in self.0.iter().enumerate() {
      let take = group.len().min(budget / (count - n));
      kept.extend(&group[..take]);
      budget -= take;
    }
    kept
  }
}

fn select(run: &Value) -> Value {
  let mut part = json!({"counts":{},"omitted":0,"not_in_data":run["not_in_data"]});
  let mut omitted = 0;
  for name in ["findings", "gaps", "stopped", "passed", "skipped"] {
    let Some(source) = run.get(name).and_then(Value::as_array) else {
      continue;
    };
    let mut counts = json!({});
    let (mut groups, mut kept) = (Groups::default(), Vec::new());
    for (n, item) in source.iter().enumerate() {
      let (rule, level) = if name == "passed" {
        let key = item.as_str().unwrap_or_default();
        (parts(key).map_or_else(|_| key.to_owned(), |parts| parts.0), "passed")
      } else {
        (text(&item["rule"]), item["severity"].as_str().unwrap_or(name))
      };
      let count = &mut counts[&rule][level];
      *count = (count.as_u64().unwrap_or_default() + 1).into();
      // Every error, stop and finding of the schema stays.
      if name == "stopped" || level == "error" || (name == "findings" && truthy(&item["row"])) {
        kept.push(n);
      } else {
        groups.push(&rule, n);
      }
    }
    let budget = KEEP.max(groups.0.len());
    kept.extend(groups.share(budget));
    kept.sort_unstable();
    let selected: Vec<_> = kept.into_iter().map(|n| portable(name, &source[n])).collect();
    if name == "passed"
      && let Some(readings) = run.get("pass_readings").and_then(Value::as_array)
    {
      // The keys can repeat. Keep only the matching occurrences.
      let mut remaining: HashMap<&str, usize> = HashMap::new();
      for key in selected.iter().filter_map(Value::as_str) {
        *remaining.entry(key).or_default() += 1;
      }
      let mut readings = readings.clone();
      readings.retain(|row| {
        let left = row["key"]
          .as_str()
          .and_then(|key| remaining.get_mut(key))
          .filter(|left| **left > 0);
        left.map(|left| *left -= 1).is_some()
      });
      part["pass_readings"] = readings.into();
    }
    omitted += source.len() - selected.len();
    part[name] = selected.into();
    part["counts"][name] = counts;
  }
  part["omitted"] = omitted.into();
  part
}

fn portable(list: &str, item: &Value) -> Value {
  let mut item = item.clone();
  if list == "findings" && truthy(&item["row"]) {
    item["limit"] = Value::Null;
    item["rejected"] = (!LIVE.contains(&item["rule"].as_str().unwrap_or_default())).into();
  } else if list == "stopped"
    && let Some(file) = item["file"].as_str().filter(|file| !file.is_empty())
  {
    let why = item["why"].as_str().unwrap_or_default();
    let why = why.strip_prefix(&format!("{file}: ")).unwrap_or(why);
    let name = Path::new(file).file_name().unwrap_or_default().to_string_lossy();
    return json!({"rule":item["rule"],"file":name,"why":why});
  }
  item
}

/// Own and inherited columns in the order of the schema.
fn fields<'a>(layout: &'a Value, kind: &'a Value) -> impl Iterator<Item = &'a Value> {
  let owners = list(layout, "kinds").iter();
  let owners = owners.filter(|owner| owner["name"] == kind["name"] || list(kind, "is").contains(&owner["name"]));
  owners.flat_map(|owner| list(owner, "properties"))
}

/// A small neighbourhood in three dimensions works across the date line and at
/// a pole.
fn cell(lon: &Value, lat: &Value) -> Cell {
  let radians = |value: &Value| value.as_f64().unwrap_or_default() / 1e9 * (PI / 180.0);
  let (lon, lat) = (radians(lon), radians(lat));
  let r = 63710.0 * lat.cos();
  let whole = |value: f64| value.round_ties_even() as i64;
  (whole(r * lon.cos()), whole(r * lon.sin()), whole(63710.0 * lat.sin()))
}

struct Drawings {
  things: Map<String, Value>,
  context: Vec<Value>,
  omitted: usize,
  left: usize,
  nearby: HashSet<Cell>,
}

impl Drawings {
  /// Keep complete paths within the allowance.
  fn routes(&mut self, part: &mut Value, name: &str) {
    for row in part[name].as_array_mut().into_iter().flatten() {
      let route = list(row, "constructed");
      if route.is_empty() {
        continue;
      }
      if route.len() > self.left {
        self.omitted += 1;
        if let Value::Object(row) = row {
          row.shift_remove("constructed");
        }
      } else {
        self.left -= route.len();
        self
          .nearby
          .extend(route.iter().map(|p| cell(&p["lon_ndeg"], &p["lat_ndeg"])));
      }
    }
  }

  fn draw(
    &mut self,
    layout: &Value,
    rows: &Value,
    wanted: &HashSet<String>,
    rejected: &HashSet<(String, Option<u64>)>,
    ordinals: Option<&Value>,
  ) {
    for subjects in [true, false] {
      for kind in list(layout, "kinds") {
        let name = text(&kind["name"]);
        let mut columns = fields(layout, kind);
        let column = columns.find(|one| !truthy(&one["link"]) && one["type"].as_str().is_some_and(is_drawing));
        for (n, row) in (1u64..).zip(list(rows, &name)) {
          let Some(id) = row["id"].as_str().filter(|_| row.is_object()) else {
            continue;
          };
          if wanted.contains(id) != subjects || (ordinals.is_none() && rejected.contains(&(name.clone(), Some(n)))) {
            continue;
          }
          if subjects {
            let ordinal = ordinals.and_then(|all| all.get(id)).cloned().unwrap_or(n.into());
            self.things.insert(id.to_owned(), json!({"kind":name,"row":ordinal}));
          }
          let Some(column) = column else { continue };
          let raw = &row[column["name"].as_str().unwrap_or_default()];
          if truthy(raw) {
            self.shape(&column["type"], raw, subjects.then_some(id));
          }
          if self.context.len() >= CONTEXT {
            return;
          }
        }
      }
    }
  }

  /// The plan of one row. Without an id it is only drawn close to the others.
  fn shape(&mut self, shape: &Value, raw: &Value, id: Option<&str>) {
    let points = match shape.as_str() {
      Some("point") => std::slice::from_ref(raw),
      Some("polygon") => list(raw, "shell"),
      _ => raw.as_array().map_or(&[][..], Vec::as_slice),
    };
    if points.len() > self.left {
      self.omitted += usize::from(id.is_some());
      return;
    }
    let plan = points.iter().map(|point| json!([point[0], point[1]]));
    let plan: Vec<_> = plan.collect();
    let mut cells = plan.iter().map(|point| cell(&point[0], &point[1]));
    if let Some(id) = id {
      self.nearby.extend(cells);
      if let Some(thing) = self.things.get_mut(id) {
        thing["shape"] = shape.clone();
        thing["points"] = plan.into();
      }
    } else if cells.any(|cell| self.nearby.contains(&cell)) {
      self.context.push(json!({"shape":shape,"points":plan}));
    } else {
      return;
    }
    self.left -= points.len();
  }
}

fn is_drawing(name: &str) -> bool {
  DRAWINGS.contains(&name)
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::{Groups, KEEP, select};

  #[test]
  fn short_groups_leave_their_share_to_the_others() {
    let mut groups = Groups::default();
    for (n, rule) in ["a", "b", "a", "a", "a"].into_iter().enumerate() {
      groups.push(rule, n);
    }
    assert_eq!(groups.share(4), [1, 0, 2, 3]);
  }

  #[test]
  fn every_error_and_the_whole_count_stay() {
    let finding = |n: usize| json!({"rule":"a.b","severity":if n.is_multiple_of(2) { "error" } else { "warning" }});
    let findings: Vec<_> = (0..4 * KEEP).map(finding).collect();
    let part = select(&json!({"findings":findings,"not_in_data":[]}));
    assert_eq!(part["findings"].as_array().unwrap().len(), 3 * KEEP);
    assert_eq!(part["omitted"], KEEP);
    assert_eq!(
      part["counts"]["findings"],
      json!({"a.b":{"error":2 * KEEP,"warning":2 * KEEP}})
    );
  }
}
