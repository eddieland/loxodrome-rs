//! Small arrangements for operations that random independent cells rarely
//! reach. Decide populations before assigning ids, so every other generated
//! link still points into the final map.

use super::{Edge, Generator, Property, Role, Space, Value, json};

pub(super) enum Scenario<'a> {
  Ordinary,
  Crossings {
    kind: u8,
    height: f64,
    step: f64,
    unknown: bool,
  },
  Walk {
    kind: u8,
    next: &'a Property,
    depth: usize,
    cycle: bool,
    unknown: bool,
  },
  Incoming {
    kind: u8,
    reverse: &'a Property,
    count: usize,
  },
  Spacing {
    kind: u8,
    distance: f64,
    unlinked: bool,
    close: Option<f64>,
  },
}

impl Generator {
  pub(super) fn scenario(&self, i: usize, edge: &Edge) -> Scenario<'_> {
    if i >= self.edges.len() * 3 || edge.role == Role::Literal {
      return Scenario::Ordinary;
    }
    let count = edge.count + [0.0, -1.0, 1.0][i % 3];
    let distance = (count * edge.factor / 1e6).clamp(0.0, 10_000.0);
    for &kind in &self.judged {
      if self.words.contains("crossings")
        && self.words.contains("emit")
        && self.schema.of(kind).any(|p| p.holds.starts_with("line"))
        && (edge.role != Role::Reach || i == 0)
      {
        let limit = self
          .edges
          .iter()
          .find(|e| e.role == Role::Primary && e.quantity == "Length");
        // First try two *different* failing clearances, alongside a partner
        // whose survey is missing. Then sample each configured boundary.
        let step = limit.map_or(0.001, |e| e.factor / 1e6);
        let height = if edge.role == Role::Reach {
          limit.map_or(0.0, |e| (e.count - 1.0) * step)
        } else if edge.quantity == "Length" {
          distance
        } else {
          0.0
        };
        return Scenario::Crossings {
          kind,
          height,
          step,
          unknown: i == 0 || edge.quantity.is_empty(),
        };
      }
      if edge.quantity == "Length" && self.schema.of(kind).any(|p| p.holds == "point") {
        let unlinked = self.shared.contains(&edge.name) && self.words.contains("links_to");
        if self.words.contains("precedes") || unlinked {
          let close = if i == 0 && edge.role == Role::Reach {
            self
              .edges
              .iter()
              .find(|e| e.role == Role::Primary && e.quantity == "Length")
              .map(|e| ((e.count - 1.0) * e.factor / 1e6).clamp(0.0, distance))
          } else {
            None
          };
          return Scenario::Spacing {
            kind,
            distance,
            unlinked,
            close,
          };
        }
      }
      if self.strict
        && edge.quantity.is_empty()
        && let Some(reverse) = self
          .schema
          .of(kind)
          .find(|p| p.reverse_of.is_some() && self.links.contains(&p.number))
      {
        return Scenario::Incoming {
          kind,
          reverse,
          count: count.clamp(0.0, 12.0) as usize,
        };
      }
    }
    if edge.quantity.is_empty() && self.edges.iter().any(|e| e.role == Role::Horizon) {
      for &kind in &self.kinds {
        if let Some(next) = self
          .schema
          .of(kind)
          .find(|p| p.link == "one" && p.to.contains(&kind) && self.links.contains(&p.number))
        {
          let primary = self
            .edges
            .iter()
            .find(|e| e.role == Role::Primary)
            .map_or(0.0, |e| e.count);
          let unknown = edge.role == Role::Horizon && i % 3 != 0;
          let depth = if unknown {
            primary + (i % 3 - 1) as f64
          } else if edge.role == Role::Horizon {
            edge.count + 1.0
          } else {
            count
          };
          return Scenario::Walk {
            kind,
            next,
            // A cycle can cross a long horizon on a small map.
            depth: depth.clamp(1.0, 12.0) as usize,
            cycle: depth > 12.0,
            unknown,
          };
        }
      }
    }
    Scenario::Ordinary
  }
}

impl Scenario<'_> {
  pub(super) fn population(&self, k: u8) -> Option<usize> {
    match *self {
      Self::Crossings { kind, unknown, .. } if kind == k => Some(if unknown { 3 } else { 2 }),
      Self::Spacing { kind, close, .. } if kind == k => Some(2 + usize::from(close.is_some())),
      Self::Walk { kind, depth, .. } if kind == k => Some(depth),
      Self::Walk { .. } => Some(2),
      Self::Incoming { kind, .. } if kind == k => Some(2),
      Self::Incoming { reverse, count, .. } if reverse.to.contains(&k) => Some(count.max(1)),
      _ => None,
    }
  }

  pub(super) fn arrange(&self, g: &Generator, data: &mut Value) {
    let table = |k| g.schema.table(k);
    match *self {
      Self::Ordinary => (),
      Self::Crossings {
        kind,
        height,
        step,
        unknown,
      } => {
        let main = &mut data[table(kind)];
        for p in g.schema.of(kind) {
          if p.holds == "bool" && !g.selectors.contains(&p.name) {
            for (i, row) in rows(main).enumerate() {
              row[&p.name] = json!(i == 0);
            }
          }
          if p.holds.starts_with("line") {
            let last = if unknown { 2 } else { 1 };
            let surveyed = height > 0.0 || !unknown;
            main[0][&p.name] = line(
              g,
              p,
              &[(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)],
              surveyed.then_some(height),
              0.0,
            );
            if unknown {
              main[1][&p.name] = line(g, p, &[(2, -1), (2, 0), (2, 1)], None, 0.0);
            }
            main[last][&p.name] = line(g, p, &BEND, Some(0.0), step);
          }
        }
        for &k in g.kinds.difference(&g.judged) {
          for p in g.schema.of(k).filter(|p| p.holds.starts_with("line")) {
            if let Some(row) = data[table(k)].get_mut(0) {
              row[&p.name] = line(g, p, &BEND, Some(0.0), 0.0);
            }
          }
        }
      }
      Self::Walk {
        kind,
        next,
        depth,
        cycle,
        unknown,
      } => {
        let chain = &mut data[table(kind)];
        let first = chain[0]["id"].clone();
        for j in 0..depth {
          chain[j][&next.name] = if j + 1 < depth {
            chain[j + 1]["id"].clone()
          } else if next.optional && !cycle {
            Value::Null
          } else {
            first.clone()
          };
        }
        for &k in &g.kinds {
          for p in g
            .schema
            .of(k)
            .filter(|p| p.reverse_of.is_none() && p.number != next.number && g.links.contains(&p.number))
          {
            let Some(&target) = p.to.iter().find(|&&t| t == kind || g.judged.contains(&t)) else {
              continue;
            };
            let id = data[table(target)][0]["id"].clone();
            for (j, row) in rows(&mut data[table(k)]).enumerate() {
              if unknown && target == kind && j == 1 && !p.required {
                row.as_object_mut().expect("row").remove(&p.name);
              } else {
                row[&p.name] = link(p, &id);
              }
            }
          }
        }
      }
      Self::Incoming { kind, reverse, count } => {
        let source = reverse.reverse_of.as_ref().expect("reverse");
        let ids = [0, 1].map(|j| data[table(kind)][j]["id"].clone());
        let mut n = 0;
        for &k in &reverse.to {
          for row in rows(&mut data[table(k)]) {
            let which = usize::from(n >= count);
            for p in g.schema.of(k) {
              if &p.name == source {
                row[source] = link(p, &ids[which]);
              } else if p.optional && p.choices.is_some() {
                row[&p.name] = Value::Null;
              }
            }
            n += 1;
          }
        }
      }
      Self::Spacing {
        kind,
        distance,
        unlinked,
        close,
      } => {
        let anchor = &mut data[table(kind)];
        for p in g.schema.of(kind).filter(|p| p.holds == "point") {
          if let Some(d) = close {
            anchor[2][&p.name] = point(g.space, 0.0, distance);
            anchor[0][&p.name] = point(g.space, 0.0, d);
          } else {
            anchor[0][&p.name] = point(g.space, 0.0, distance);
          }
          anchor[1][&p.name] = point(g.space, if unlinked { distance + 10.0 } else { 0.0 }, 0.0);
        }
        if unlinked {
          let other = anchor[1]["id"].clone();
          for &k in g.kinds.difference(&g.judged) {
            for row in rows(&mut data[table(k)]) {
              for p in g.schema.of(k) {
                if p.holds.starts_with("line") {
                  row[&p.name] = line(g, p, &[(-1, 0), (1, 0)], Some(0.0), 0.0);
                } else if p.to.contains(&kind) && p.reverse_of.is_none() {
                  row[&p.name] = link(p, &other);
                }
              }
            }
          }
        }
      }
    }
  }
}

fn rows(table: &mut Value) -> impl Iterator<Item = &mut Value> {
  table.as_array_mut().into_iter().flatten()
}

fn link(p: &Property, id: &Value) -> Value {
  if p.link == "several" { json!([id]) } else { id.clone() }
}

const BEND: [(i32, i32); 6] = [(1, -1), (1, 0), (1, 1), (3, 1), (3, 0), (3, -1)];

fn point(space: Space, x: f64, y: f64) -> Value {
  let pos = space.offset(0.0, 0.0, 0.0, [x, y]).expect("small drawing");
  json!([pos.lon_ndeg, pos.lat_ndeg])
}

fn line(g: &Generator, p: &Property, path: &[(i32, i32)], height: Option<f64>, rise: f64) -> Value {
  path
    .iter()
    .map(|&(x, y)| {
      let mut pos = point(g.space, f64::from(x), f64::from(y));
      if p.datum.is_some() {
        let factor = g.schema.quantities["Length"][p.unit.as_deref().expect("survey unit")];
        let z = if height.is_none() && p.holds == "line_maybe_z" {
          Value::Null
        } else {
          let h = height.unwrap_or_default() + if x == 3 { rise } else { 0.0 };
          json!((h.clamp(-2e6, 2e6) * 1e6 / factor).round() as i64)
        };
        pos.as_array_mut().expect("point").push(z);
      }
      pos
    })
    .collect()
}
