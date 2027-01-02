//! Translate transient Wasm handles while this call owns them. A callback
//! belongs only to its emission, even if the same partner occurs twice.
use std::cell::RefCell;
use std::collections::{BTreeSet, HashMap};

use serde_json::{Value, json};

use super::super::{Settings, Target, Unit, id, position, text, with};
use super::origin::Sources;
use crate::made::Line;
use crate::{pin, session};

// A second call can give a fresh handle for the same profile. Number
// the steps that made it, so repeated evidence still compares equal.
#[derive(Hash, Eq, PartialEq)]
enum Step {
  Open(i32, Vec<i32>, Vec<i32>),
  Slice(usize, i32, u64, u64),
  Change(usize, u64),
}

#[derive(Clone, Copy)]
struct Profile {
  field: &'static str,
  key: usize,
}

#[derive(Default)]
pub(super) struct Reads {
  pub selectors: RefCell<Vec<Value>>,
  pub formed: Value,
  events: Vec<Value>,
  lists: HashMap<i32, usize>,
  visited: HashMap<usize, BTreeSet<usize>>,
  lengths: HashMap<i32, usize>,
  vertices: HashMap<i32, i32>,
  locations: HashMap<i32, Value>,
  steps: HashMap<Step, usize>,
  profiles: HashMap<i32, Profile>,
  readings: HashMap<i32, Profile>,
  tickets: HashMap<i32, (i32, usize)>,
  start: Option<usize>,
  emissions: Vec<(Option<usize>, usize, Value)>,
  targets: Vec<session::Destination>,
}

fn place(handle: i32) -> Value {
  let Some(mut point) = position(handle) else {
    return Value::Null;
  };
  // A join need not lie on either original drawing.
  if with(|s| Some(s.map()?.made.extended(s.peek_place(handle)?.thing).is_some())).unwrap_or(false) {
    point["constructed"] = true.into();
    return point;
  }
  let owner = session::place_thing(handle);
  if owner >= 0 {
    point["id"] = id(owner).into();
  }
  point
}

fn names(list: i32) -> Value {
  with(|s| s.peek_list(list))
    .into_iter()
    .map(|v| json!(id(v as i32)))
    .collect()
}

fn number(v: f64) -> Value {
  if v.fract() == 0. && v.abs() < crate::rows::TOO_LARGE {
    json!(v as i64)
  } else {
    json!(v)
  }
}

fn drawing(thing: i32) -> Value {
  if thing >= crate::made::FIRST as i32 {
    json!({"constructed":true})
  } else {
    json!({"id":id(thing)})
  }
}

// The pins along a line that the rule made.
fn route(s: &session::Session, line: &Line) -> Option<Value> {
  Some(pin::write_all(s.map()?.space(), &line.positions))
}

impl Reads {
  fn profile(&mut self, handle: i32, field: &'static str, step: Step) -> usize {
    let next = self.steps.len();
    let key = *self.steps.entry(step).or_insert(next);
    if handle >= 0 {
      self.profiles.insert(handle, Profile { field, key });
    }
    key
  }

  pub(super) fn word(
    &mut self,
    op: &str,
    a: &[f64],
    v: f64,
    source: Value,
    (settings, unit): (&Settings, &Unit),
    sources: &Sources,
  ) {
    let arg = |n| a.get(n).copied().unwrap_or_default() as i32;
    let (x, y, z) = (arg(0), arg(1), arg(2));
    let got = v as i32;
    let flag = || (got >= 0).then_some(got != 0);
    // The evidence remains a search on a thing, including for pairs.
    let op = if op == "near_pair" { "near_thing" } else { op };
    let mut row = match op {
      "emit_begin" => {
        self.start = Some(self.events.len());
        if y < 0 {
          return;
        }
        json!({"id":id(x),"at":place(y)})
      }
      "emit" | "emit_gap" => {
        if let Some(target) = with(|s| s.call.emitted.last().map(|e| e.target.clone())) {
          self.targets.push(target);
          self.emissions.push((self.start.take(), self.events.len(), source));
        }
        return;
      }
      "list_at" => {
        if let Some(&index) = self.lists.get(&x)
          && v.is_finite()
        {
          self.visited.entry(index).or_default().insert(y as usize);
        }
        return;
      }
      "geometry_of" => {
        self.tickets.insert(got, (x, y as usize));
        return;
      }
      "number_of" | "text_of" | "link_count" | "incoming" | "written" | "link_at" | "links_to" => {
        let Some(mut data) = with(|s| {
          let schema = &s.map()?.schema;
          let p = schema.properties.get(y as usize)?;
          let mut r = json!({"id":id_in(s,x),"property":p.name,"known":true});
          match op {
            "number_of" => {
              r["known"] = (!v.is_nan()).into();
              r["value"] = if !v.is_finite() {
                Value::Null
              } else if p.holds == "bool" {
                json!(v != 0.)
              } else if let Some(unit) = &p.unit
                && let Some(f) = schema.quantities.get(&p.holds).and_then(|units| units.get(unit))
              {
                r["unit"] = unit.clone().into();
                number(v / f)
              } else {
                number(v)
              };
            }
            "text_of" => r["known"] = (got != -1).into(),
            _ => r["known"] = (got >= 0).into(),
          }
          Some(r)
        }) else {
          return;
        };
        match op {
          "text_of" => data["value"] = json!((got >= 0).then(|| text(got))),
          "incoming" => data["value"] = json!((got >= 0).then(|| names(got))),
          "link_at" => {
            data["index"] = z.into();
            data["value"] = json!((got >= 0).then(|| id(got)));
          }
          "links_to" => {
            data["other"] = id(z).into();
            data["value"] = json!(flag());
          }
          "written" | "link_count" => data["value"] = json!((got >= 0).then_some(got)),
          _ => {}
        }
        data
      }
      "rule_input" => {
        let Some(n) = settings.slots().get(x as usize) else {
          return;
        };
        json!({"property":n.name,"value":number(v/n.unit.factor),"unit":n.unit.name,"source":sources.at(&n.name,None)})
      }
      "rule_also" => {
        let Some(n) = settings.slots().get(x as usize) else {
          return;
        };
        json!({"property":n.name,"value":number(a[1]/n.unit.factor),"unit":n.unit.name})
      }
      "precedes" => json!({"id":id(x),"other":id(y),"value":flag()}),
      "place_on" | "geometry_vertex" | "reading_place" => {
        let point = place(got);
        json!({"id":point["id"],"at":point,"index":y})
      }
      "kind" => {
        json!({"id":id(x),"value":with(|s|s.map().filter(|_|got>=0).map(|m|m.schema.table(got as u8).to_owned()))})
      }
      "turn_deg" => json!({"before":a[0],"after":a[1],"value":number(v),"unit":"deg"}),
      "line_add" => {
        // Keep numbering correct for a later extension. A legacy append
        // did not produce a read of its own.
        if got >= 0 {
          self.vertices.insert(x, got);
        }
        return;
      }
      "line_extend" => {
        // A batch can stop part way through. Only the first rejected
        // vertex failed, and later places were never read.
        let count = self.vertices.entry(x).or_default();
        let after = if got >= 0 {
          got
        } else {
          with(|s| s.map()?.made.get(x as u32).map(|l| l.positions.len() as i32)).unwrap_or(*count)
        };
        let last = if z >= y && z.abs_diff(y) < 256 { z } else { y };
        for handle in y..=last {
          let known = *count < after;
          if known {
            *count += 1;
          }
          let mut vertex =
            json!({"op":op,"constructed":true,"at":place(handle),"known":known,"value":known.then_some(*count)});
          if !source.is_null() {
            vertex["code"] = source.clone();
          }
          self.events.push(vertex);
          if !known {
            break;
          }
        }
        return;
      }
      "position_count" => {
        let mut r = drawing(x);
        r["value"] = got.into();
        r
      }
      "distance_to_thing" | "thing_distance" | "border_distance" => {
        let (first, target) = if op == "border_distance" { (y, x) } else { (x, y) };
        let whole = op == "thing_distance";
        let mut at = if whole { drawing(first) } else { place(first) };
        let mut to = drawing(target);
        let mut read =
          json!({"id":at["id"],"other":to["id"],"value":number(v/1000.),"unit":"mm","known":v.is_finite()});
        if v.is_finite()
          && let Some((space, (a, b, drawn))) =
            with(|s| Some((s.map()?.space(), super::distance::segment(s, first, target, whole, v)?)))
        {
          for (point, position) in [(&mut at, a), (&mut to, b)] {
            pin::put(space, point, position);
          }
          read["at"] = at;
          read["to"] = to;
          let step = if unit.of == "Length" { unit.factor } else { 1000. };
          if crate::rows::whole(v / step) != crate::rows::whole(drawn / step) {
            read["drawn_mm"] = number(drawn / 1000.);
          }
        }
        read
      }
      "place_distance" | "direction_deg" | "left_of" => {
        let (from, to) = (place(x), place(y));
        let mut read = json!({"id":from["id"],"other":to["id"],"at":from,"to":to});
        if op == "direction_deg" {
          read["value"] = number(v);
          read["unit"] = "deg".into();
        } else {
          read["value"] = number(v / 1000.);
          read["unit"] = "mm".into();
        }
        if op == "left_of" {
          read["point"] = place(z);
        }
        read
      }
      "line_nearest" | "border_nearest" | "nearest_pin" => {
        let mut r = drawing(x);
        r["at"] = place(got);
        r["to"] = place(y);
        r
      }
      "place_along" | "length_before" | "line_direction_deg" | "vertex_turn_deg" => {
        let mut r = drawing(x);
        r["at"] = place(if op == "place_along" { got } else { y });
        let (value, unit) = match op {
          "place_along" => (a[1] / 1000., "mm"),
          "length_before" => (v / 1000., "mm"),
          _ => (v, "deg"),
        };
        r["value"] = number(value);
        r["unit"] = unit.into();
        r
      }
      "vertex_height" => {
        let at = place(x);
        json!({"id":at["id"],"at":at,"value":number(v/1000.),"known":v.is_finite(),"unit":"mm"})
      }
      "geometry_height" | "knows_height" | "geometry_length" | "geometry_size" | "geometry_holds" | "line_length"
      | "area_holds" | "area_size" => {
        let (owner, prop) = self.tickets.get(&x).copied().unwrap_or((x, usize::MAX));
        let mut r = drawing(owner);
        if let Some(p) = with(|s| s.map()?.schema.properties.get(prop).map(|p| p.name.clone())) {
          r["property"] = p.into();
        }
        if a.len() > 1 {
          r["at"] = place(y);
        }
        if matches!(op, "geometry_holds" | "area_holds" | "knows_height") {
          r["value"] = json!(flag());
        } else {
          let area = matches!(op, "area_size" | "geometry_size");
          r["known"] = v.is_finite().into();
          r["value"] = number(if area { v } else { v / 1000. });
          r["unit"] = if area { "m²" } else { "mm" }.into();
        }
        r
      }
      "near_place"
      | "near_thing"
      | "near_place_drawn"
      | "near_place_if_covered"
      | "near_thing_drawn"
      | "near_thing_if_covered" => {
        let tables = with(|s| {
          s.peek_list(y)
            .iter()
            .map(|k| json!(s.map().unwrap().schema.table(*k as u8)))
            .collect::<Vec<_>>()
        });
        let mut r = json!({"within_mm":number(a[2]/1000.),"tables":tables,"known":got>=0});
        if matches!(op, "near_place" | "near_place_drawn" | "near_place_if_covered") {
          r["at"] = place(x);
          r["id"] = r["at"]["id"].clone();
        } else {
          r["id"] = id(x).into();
        }
        if got >= 0 {
          r["value"] = names(got);
        }
        r
      }
      "own_crossings" if let Some(route) = with(|s| route(s, s.map()?.made.get(x as u32)?)) => {
        // A made line can grow again. Keep this walk, and don't attribute
        // a crossing on a join to the drawing at the start of the edge.
        let points = with(|s| s.peek_list(got))
          .into_iter()
          .map(|p| position(p as i32))
          .collect::<Vec<_>>();
        json!({"constructed":true,"points":route,"known":got>=0,"value":points})
      }
      "crossings" | "own_crossings" => {
        let points = with(|s| s.peek_list(got))
          .into_iter()
          .map(|p| place(p as i32))
          .collect::<Vec<_>>();
        let mut r = if with(|s| s.map().and_then(|m| m.made.extended(x as u32)).is_some()) {
          drawing(x)
        } else {
          json!({"id":id(x)})
        };
        r["known"] = (got >= 0).into();
        r["value"] = points.into();
        if op == "crossings" {
          if let Some(route) = with(|s| route(s, s.map()?.made.extended(y as u32)?)) {
            r["other_points"] = route;
          } else {
            r["other"] = id(y).into();
          }
        }
        r
      }
      "along_open" => {
        let field = ["paired", "above", "height", "nearest"].get(x as usize).copied();
        if let Some(field) = field.filter(|_| got >= 0) {
          let lines = |list| with(|s| s.peek_list(list)).into_iter().map(|n| n as i32).collect();
          self.profile(got, field, Step::Open(x, lines(y), lines(z)));
        }
        json!({"value":names(y),"right":names(z),"field":field})
      }
      "along_change" => {
        let mut r = json!({"over_mm":number(a[1]/1000.),"known":got>=0});
        if let Some(&parent) = self.profiles.get(&x) {
          r["profile"] = self
            .profile(got, "change", Step::Change(parent.key, a[1].to_bits()))
            .into();
        }
        r
      }
      "along_slice" | "along_walk" => {
        if let Some(&profile) = self.profiles.get(&x).filter(|_| got >= 0) {
          if op == "along_slice" {
            self.profile(
              got,
              profile.field,
              Step::Slice(profile.key, y, a[2].to_bits(), a[3].to_bits()),
            );
          } else {
            for reading in with(|s| s.peek_list(got)) {
              self.readings.insert(reading as i32, profile);
            }
          }
        }
        return;
      }
      "along_read" => {
        if let Some(&profile) = self.profiles.get(&x).filter(|_| got >= 0) {
          self.readings.insert(got, profile);
        }
        let how = ["minimum", "maximum", "at offset"].get(y as usize).copied();
        let mut r = json!({"how":how,"known":got>=0});
        if y == 2 {
          r["offset_mm"] = number(a[2] / 1000.);
        }
        r
      }
      "reading_length" => {
        let mut r = json!({"value":number(v/1000.),"unit":"mm","after":y!=0});
        if let Some(profile) = self.readings.get(&x) {
          r["field"] = profile.field.into();
        }
        if y == 0 {
          self.lengths.insert(x, self.events.len());
          if let Some(sites) = self.locations.get(&x) {
            for k in ["at", "to"] {
              if let Some(site) = sites.get(k) {
                r[k] = site.clone();
              }
            }
          }
        }
        r
      }
      "along_stat" => {
        let how = ["mean", "maximum rate", "share below", "rate at", "length"]
          .get(y as usize)
          .copied();
        if y == 0 || y == 4 {
          json!({"how":how,"value":number(v/1000.),"unit":"mm"})
        } else {
          let mut r = json!({"how":how,"value":number(v)});
          if y >= 2 {
            r["offset_mm"] = number(a[2] / 1000.);
          }
          r
        }
      }
      _ => return,
    };
    if matches!(
      op,
      "near_thing"
        | "near_place"
        | "near_place_drawn"
        | "near_place_if_covered"
        | "near_thing_drawn"
        | "near_thing_if_covered"
        | "crossings"
        | "own_crossings"
    ) && got >= 0
    {
      self.lists.insert(got, self.events.len());
    }
    if matches!(
      op,
      "place_along" | "crossings" | "line_length" | "line_nearest" | "nearest_pin"
    ) && let Some(route) = with(|s| route(s, s.map()?.made.extended(x as u32)?))
    {
      row["points"] = route;
    }
    let profile = match op {
      "along_open" => self.profiles.get(&got),
      "along_read" | "along_stat" => self.profiles.get(&x),
      "reading_length" | "reading_place" => self.readings.get(&x),
      _ => None,
    };
    if let Some(profile) = profile {
      row["profile"] = profile.key.into();
    }
    if op == "reading_place" {
      let side = if y == 0 { "at" } else { "to" };
      self.locations.entry(x).or_default()[side] = row["at"].clone();
      if let Some(&index) = self.lengths.get(&x) {
        self.events[index][side] = row["at"].clone();
      }
    }
    row["op"] = op.into();
    if !source.is_null() {
      row["code"] = source;
    }
    self.events.push(row);
  }

  pub(super) fn attach(&self, note: &mut Value, emitted: Option<Target<'_>>) {
    let mut rows = self.selectors.borrow().clone();
    let mut code = self.formed.clone();
    let mut end = self.events.len();
    let mut start = 0;
    let mut scoped = false;
    if let Some((target, _)) = emitted {
      let i = self
        .targets
        .iter()
        .position(|t| t.other == target.other && t.station == target.station)
        .unwrap_or(usize::MAX);
      if let Some((begin, stop, at)) = self.emissions.get(i) {
        end = *stop;
        scoped = begin.is_some();
        start = begin.unwrap_or_else(|| i.checked_sub(1).map_or(0, |j| self.emissions[j].1));
        code = at.clone();
      }
    }
    let relevant = |v: &Value| v.is_null() || note["subjects"].as_array().is_some_and(|ids| ids.contains(v));
    for (i, event) in self.events[..end].iter().enumerate() {
      let mut event = event.clone();
      // Returning at the first neighbour doesn't read the rest of the
      // list. A count alone, on the other hand, involves all of them.
      if let Some(accessed) = self.visited.get(&i)
        && let Some(values) = event["value"].as_array_mut()
        && accessed.len() < values.len()
      {
        *values = accessed.iter().filter_map(|&at| values.get(at).cloned()).collect();
        event["selected"] = true.into();
      }
      if emitted.is_some() {
        if (i < start || !scoped) && (!relevant(&event["id"]) || !relevant(&event["other"])) {
          continue;
        }
        if event["op"] == "crossings"
          && let Some(begin) = self.events.get(start)
          && begin["op"] == "emit_begin"
          && !begin["at"].is_null()
          && let Some(points) = event["value"].as_array_mut()
          && points.contains(&begin["at"])
        {
          points.retain(|p| p == &begin["at"]);
          event["selected"] = true.into();
        }
        let search = event["within_mm"].is_number();
        if i < start
          && self
            .emissions
            .iter()
            .any(|(b, e, _)| b.is_some_and(|b| i >= b && i < *e))
        {
          continue;
        }
        if search
          && (i < start || !scoped)
          && let Some(neighbors) = event["value"].as_array_mut()
        {
          neighbors.retain(relevant);
          event["selected"] = true.into();
        }
      }
      rows.push(event);
    }
    // Decide after selecting the evidence for this key. A change may
    // follow ordinary reads, or belong only to a different emission.
    if !rows.iter().any(|row| row["op"] == "along_change") {
      for row in &mut rows {
        if let Some(fields) = row.as_object_mut() {
          // Removing by swapping would change the order of the old fields.
          fields.retain(|name, _| name != "profile");
        }
      }
    }
    note["reads"] = rows.into();
    note["code"] = code;
  }
}

fn id_in(s: &session::Session, t: i32) -> &str {
  s.map().map_or("", |m| m.id(t as u32))
}
