//! A host's claim about where a table is complete. It covers shapes
//! intersecting the window, including crossings with both ends outside.

mod outline;

#[cfg(test)]
mod cost;
#[cfg(test)]
mod large;

use std::collections::BTreeMap;
use std::sync::Arc;

use serde::Deserialize;
use serde_json::Value;

use self::outline::Outline;
use super::{Column, Holds, Map, Thing};
use crate::frame::{Ecef, LocalFrame};
use crate::nearby;
use crate::rows::Ordinate;
use crate::space::Space;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Covers {
  #[serde(deserialize_with = "corners")]
  shell: Vec<[i64; 2]>,
  #[serde(default)]
  kinds: BTreeMap<String, Override>,
  #[serde(default)]
  incoming_m: BTreeMap<String, f64>,
}

#[derive(Deserialize)]
#[serde(untagged, deny_unknown_fields)]
enum Override {
  Outline {
    #[serde(deserialize_with = "corners")]
    shell: Vec<[i64; 2]>,
  },
  Scope(String),
}

fn corners<'de, D: serde::Deserializer<'de>>(reader: D) -> Result<Vec<[i64; 2]>, D::Error> {
  let points = Vec::<[Ordinate; 2]>::deserialize(reader)?;
  Ok(points.into_iter().map(|pair| pair.map(|n| n.0)).collect())
}

#[derive(Clone, Debug)]
pub(crate) struct Window {
  pub(super) claim: Value,
  tables: Vec<Option<Arc<Outline>>>,
  // Keyed by reverse property number. A search reach cannot bound a link.
  radius_um: BTreeMap<usize, f64>,
}

impl Window {
  pub(crate) fn read(map: &Map, value: &Value) -> Result<Self, String> {
    if !value.is_object() {
      return Err("give a shell in an object".into());
    }
    let schema = &map.schema;
    let covers = Covers::deserialize(value).map_err(|e| e.to_string())?;
    let common = Outline::read(map.space(), covers.shell)?;
    let mut tables = vec![Some(common); schema.tables().count()];
    for (name, area) in covers.kinds {
      tables[schema.kind(&name)? as usize] = match area {
        Override::Outline { shell } => Some(Outline::read(map.space(), shell)?),
        Override::Scope(scope) if scope == "world" => None,
        Override::Scope(_) => return Err(format!("{name} needs a shell or \"world\"")),
      };
    }
    let mut radius_um = BTreeMap::new();
    for (column, meters) in covers.incoming_m {
      if !(0.0..=Space::MAX_EXTENT_M).contains(&meters) {
        return Err(format!(
          "incoming_m.{column} must be between 0 and {} meters",
          Space::MAX_EXTENT_M
        ));
      }
      let mut found = false;
      for reverse in map.layout.iter().flat_map(|k| &k.properties) {
        if let Holds::Reverse(of) = reverse.holds
          && schema.properties[of].column() == column
        {
          radius_um.insert(reverse.number, meters * 1e6);
          found = true;
        }
      }
      if !found {
        return Err(format!(
          "incoming_m needs a forward link with a reverse list, got {column}"
        ));
      }
    }
    Ok(Self {
      claim: value.clone(),
      tables,
      radius_um,
    })
  }

  pub(crate) fn outside(
    &self,
    kinds: impl Iterator<Item = u8>,
    start: Ecef,
    frame: &LocalFrame,
    footprint: &nearby::Shape,
    radius_um: f64,
  ) -> Option<u8> {
    let mut last = None;
    for k in kinds {
      let Some(Some(area)) = self.tables.get(k as usize) else {
        continue;
      };
      if last.is_some_and(|prev| Arc::ptr_eq(area, prev)) {
        continue;
      }
      if !area.contains(start, frame, footprint, radius_um) {
        return Some(k);
      }
      last = Some(area);
    }
    None
  }

  /// Without a position the destination could belong to any windowed
  /// table allowed by this link, even when the source is far inside.
  pub(super) fn destination(&self, to: &[u8]) -> Option<u8> {
    to.iter().copied().find(|&k| self.tables[k as usize].is_some())
  }

  pub(super) fn incoming(&self, map: &Map, target: Thing, property: usize) -> Option<u8> {
    let (Column::Reverse { source_kinds, .. }, _) = map.column(target, property)? else {
      return None;
    };
    let sources = source_kinds.iter().copied();
    let first = sources.clone().find(|&k| self.tables[k as usize].is_some())?;
    let Some(&radius) = self.radius_um.get(&property) else {
      return Some(first);
    };
    let Some(&start) = map.ecef(target).first() else {
      return Some(first);
    };
    let plane = map.space().plane(map.vertex(target, 0));
    self.outside(sources, start, &plane, &nearby::shape(map, &plane, target), radius)
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;
  use crate::frame::ecef;
  use crate::grid::GridPosition;
  use crate::rows::edit;
  use crate::schema::Schema;
  use crate::session::{self, with};
  use crate::tests::{open, schema, signed};

  fn square() -> Value {
    json!([
      [-100000, -100000],
      [100000, -100000],
      [100000, 100000],
      [-100000, 100000]
    ])
  }

  fn load(rows: Value) -> i32 {
    let mut map = open();
    edit(&mut map, &rows.to_string()).unwrap();
    with(|s| s.hold_map(map))
  }

  fn start(id: &str) -> i32 {
    let first = with(|s| s.map().unwrap().ids.find(id).unwrap() as i32);
    session::begin(first, -1);
    with(|s| s.look(Some(10_000_000.0)));
    first
  }

  fn kinds() -> i32 {
    let list = session::list_new();
    session::list_add(list, 3.0); // left
    list
  }

  fn blocked(kind: &str) {
    assert_eq!(
      with(|s| s.call.blocked.clone()),
      Some(("outside_coverage", kind.to_owned()))
    );
  }

  #[test]
  fn a_closed_disk_can_touch_the_border() {
    let outline = Outline::read(Space::WGS84, serde_json::from_value(square()).unwrap()).unwrap();
    let start = ecef(0, 0);
    let plane = LocalFrame::at(GridPosition {
      lat_ndeg: 0,
      lon_ndeg: 0,
    });
    let corner = plane.project(ecef(-100000, -100000));
    let reaches = corner[0].abs().min(corner[1].abs()) as f64;
    let point = (vec![[0, 0]], false);
    assert!(outline.contains(start, &plane, &point, reaches));
    assert!(!outline.contains(start, &plane, &point, reaches + 1.0));
    assert!(outline.contains(ecef(-100000, -100000), &plane, &(vec![corner], false), 0.0));
  }

  #[test]
  fn a_dent_between_vertices_and_the_closing_edge_of_an_area() {
    let shell = json!([
      [-100000, -100000],
      [100000, -100000],
      [100000, 100000],
      [10000, 100000],
      [10000, 0],
      [-10000, 0],
      [-10000, 100000],
      [-100000, 100000]
    ]);
    let handle = load(json!({
      "crs":"OGC:CRS84","covers":{"shell":shell},"left":[],
      "line":[
        {"id":"cross","plan":[[-50000,50000,null],[50000,50000,null]]},
        {"id":"below","plan":[[-50000,-10000,null],[50000,-10000,null]]}
      ],
      "ring":[{"id":"around","plan":{"shell":[[-50000,50000],[-50000,-50000],[50000,-50000],[50000,50000]]}}]
    }));
    for id in ["cross", "around"] {
      let first = start(id);
      assert!(session::near_place(session::place_on(first, 0), kinds(), 1e6) >= 0);
      assert_eq!(session::near_thing(first, kinds(), 1e6), -1);
      blocked("left");
    }
    let first = start("below");
    assert!(session::near_thing(first, kinds(), 1e6) >= 0);
    assert_eq!(session::near_thing(first, kinds(), 2e6), -1);
    blocked("left");
    session::drop_map(handle);
  }

  #[test]
  fn both_poles_the_date_line_and_the_far_side() {
    let west = -179_999_900_000_i64;
    let east = -west;
    let seam = -180_000_000_000_i64;
    let mut cases = vec![(
      json!([
        [east, -100000],
        [west, -100000],
        [west, 100000],
        [east, 100000],
        [east, -100000]
      ]),
      [seam, 0],
      [west - 1000, 0],
      [0, 0],
    )];
    for pole in [-90_000_000_000_i64, 90_000_000_000] {
      let y = pole - pole.signum() * 100000;
      cases.push((
        json!([[0, y], [90_000_000_000_i64, y], [seam, y], [-90_000_000_000_i64, y]]),
        [0, pole],
        [0, y],
        [0, -pole],
      ));
    }
    for (shell, middle, edge, far) in cases {
      let handle = load(json!({"crs":"OGC:CRS84","covers":{"shell":shell},"left":[],
        "right":[{"id":"here","plan":middle},{"id":"edge","plan":edge},{"id":"there","plan":far}]}));
      for id in ["here", "edge", "there"] {
        let first = start(id);
        let result = session::near_place(session::place_on(first, 0), kinds(), 2e6);
        if id == "here" {
          assert_eq!(session::list_count(result), 0);
        } else {
          assert_eq!(result, -1);
          blocked("left");
        }
      }
      session::drop_map(handle);
    }
  }

  #[test]
  fn use_the_actual_link_target_and_requested_kind() {
    let mut layout = schema();
    layout["kinds"][2]["is"] = json!(["has_point"]);
    let mut map = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
    edit(
      &mut map,
      &json!({
        "crs":"OGC:CRS84","covers":{"shell":square(),"incoming_m":{"thing.likes":2}},
        "thing":[{"id":"inner","plan":[50000,0],"likes":["edge"]},{"id":"edge","plan":[99000,0],"likes":[]}],
        "left":[]
      })
      .to_string(),
    )
    .unwrap();
    let handle = with(|s| s.hold_map(map));
    let inner = start("inner");
    let edge = session::link_at(inner, 2, 0);
    assert_eq!(session::link_count(inner, 3), 0);
    assert_eq!(session::list_count(session::incoming(inner, 3)), 0);
    assert!(session::near_thing(inner, kinds(), 2e6) >= 0);
    assert_eq!(session::near_thing(edge, kinds(), 2e6), -1);
    blocked("left");
    start("inner");
    assert_eq!(session::near_place(session::place_on(edge, 0), kinds(), 2e6), -1);
    blocked("left");
    start("inner");
    assert_eq!(session::incoming(edge, 3), -1);
    blocked("thing");
    start("inner");
    assert_eq!(session::link_count(edge, 3), -1);
    blocked("thing");
    start("inner");
    assert_eq!(session::links_to(edge, 3, inner), -1);
    blocked("thing");
    start("inner");
    assert_eq!(session::link_at(edge, 3, 0), -1);
    blocked("thing");
    start("inner");
    assert_eq!(session::links_to(inner, 2, edge), 1);
    session::drop_map(handle);
  }

  // left and right inherit both.likes. Naming left on the reverse
  // resolves that shared column, even though thing also has a likes field.
  fn narrow_reverse(rows: Value) -> i32 {
    let mut layout = schema();
    layout["kinds"][2]["is"] = json!(["has_point"]);
    layout["kinds"][2]["properties"][3]["type"] = json!("left");
    let mut likes = layout["kinds"][2]["properties"][2].clone();
    likes["number"] = json!(6);
    layout["kinds"][3]["properties"][0] = likes;
    let mut map = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
    edit(&mut map, &rows.to_string()).unwrap();
    with(|s| s.hold_map(map))
  }

  #[test]
  fn a_narrow_reverse_needs_coverage_of_sibling_tables() {
    let mut rows = json!({
      "crs":"OGC:CRS84", "thing":[{"id":"P","plan":[99000,0]}],
      "left":[{"id":"N","plan":[98000,0],"likes":["P"]}],
      "right":[{"id":"S","plan":[105000,0],"likes":["P","P"]}]
    });
    let whole = narrow_reverse(rows.clone());
    let post = start("P");
    assert_eq!(session::link_count(post, 3), 2);
    session::drop_map(whole);

    rows["right"] = json!([]);
    rows["covers"] = json!({"shell":square(),"kinds":{"left":"world"},"incoming_m":{"both.likes":2}});
    let window = narrow_reverse(rows);
    let post = start("P");
    assert_eq!(session::link_count(post, 3), -1);
    blocked("right");
    start("P");
    assert_eq!(session::link_at(post, 3, 0), -1);
    blocked("right");
    session::drop_map(window);
  }

  #[test]
  fn incoming_uses_the_same_inherited_sources_even_for_an_empty_window() {
    let mut rows = json!({
      "crs":"OGC:CRS84", "thing":[{"id":"P","plan":[0,0]}],
      "left":[{"id":"N","plan":[0,0],"likes":["P"]}],
      "right":[{"id":"S","plan":[0,0],"likes":["P","P"]}],
      "covers":{"shell":square(),"kinds":{"left":"world"},"incoming_m":{"both.likes":2}}
    });
    let inside = narrow_reverse(rows.clone());
    let post = start("P");
    assert_eq!(session::link_count(post, 3), 2);
    let list = session::incoming(post, 3);
    assert_eq!(session::list_count(list), 3);
    let ids = [0, 1, 2].map(|i| {
      let t = session::list_at(list, i) as Thing;
      with(|s| s.map().unwrap().id(t).to_owned())
    });
    assert_eq!(ids, ["N", "S", "S"]);
    session::drop_map(inside);

    rows["left"] = json!([]);
    rows["right"] = json!([]);
    rows["covers"] = json!({"shell":square(),"kinds":{"left":"world"}});
    let unbounded = narrow_reverse(rows);
    let post = start("P");
    assert_eq!(session::incoming(post, 3), -1);
    blocked("right");
    session::drop_map(unbounded);
  }

  #[test]
  fn every_possible_destination_must_be_complete_to_report_a_missing_target() {
    let mut layout = schema();
    layout["kinds"][2]["properties"][2]["type"] = json!("both");
    // Move the reverse list from thing to both, keeping property numbers in
    // order.
    let mut reverse = layout["kinds"][2]["properties"][3].clone();
    reverse["number"] = json!(6);
    layout["kinds"][2]["properties"][3] = layout["kinds"][3]["properties"][0].take();
    layout["kinds"][2]["properties"][3]["number"] = json!(3);
    layout["kinds"][3]["properties"][0] = reverse;
    let mut map = Map::new(Schema::read(&signed(layout).to_string()).unwrap()).unwrap();
    assert!(edit(&mut map, r#"{"crs":"OGC:CRS84","right":null}"#).is_err());
    let rows = json!({
      "crs":"OGC:CRS84", "covers":{"shell":square(),"kinds":{"left":"world"}},
      "thing":[{"id":"F","likes":["away"]}], "left":[], "right":[]
    });
    edit(&mut map, &rows.to_string()).unwrap();
    assert!(map.validation("").unwrap().findings.is_empty());
    let source = map.ids.find("F").unwrap();
    let other = map.ids.find("away").unwrap();
    assert_eq!(
      map.link_failure(source, 2, other),
      ("outside_coverage", "right".into(), None)
    );
    let whole = json!({"crs":"OGC:CRS84", "covers":{"shell":square(),"kinds":{"left":"world","right":"world"}}});
    edit(&mut map, &whole.to_string()).unwrap();
    assert_eq!(map.validation("").unwrap().findings[0]["rule"], "schema.missing_target");
    assert_eq!(map.links(source, 2), Some([other].as_slice()));
    // Even an explicit world claim does not supply a table. Missing
    // evidence takes precedence over a window on another possible kind.
    for claim in [whole["covers"].clone(), json!({"shell":square()}), Value::Null] {
      edit(
        &mut map,
        &json!({"crs":"OGC:CRS84","covers":claim,"right":null}).to_string(),
      )
      .unwrap();
      assert!(map.validation("").unwrap().findings.is_empty());
      assert_eq!(
        map.link_failure(source, 2, other),
        ("missing_table", "right".into(), None)
      );
      edit(
        &mut map,
        &json!({"crs":"OGC:CRS84","right":[{"id":"away","plan":[0,0]}]}).to_string(),
      )
      .unwrap();
      assert_eq!(map.blocked_link(source, 2), None);
    }
    assert!(edit(&mut map, r#"{"crs":"OGC:CRS84","right":null,"covers":{}}"#).is_err());
    assert_eq!(map.links(other, 6), Some([source].as_slice()));
    edit(&mut map, r#"{"crs":"OGC:CRS84","thing":null}"#).unwrap();
    let (reverse, about) = map.blocked_link(other, 6).unwrap();
    assert_eq!((reverse, about.as_str()), ("missing_table", "thing"));
    edit(
      &mut map,
      r#"{"crs":"OGC:CRS84","thing":[{"id":"F","likes":["away"]}],"right":null}"#,
    )
    .unwrap();
    assert_eq!(map.link_failure(source, 2, other), (reverse, "right".into(), None));
    assert_eq!(map.kind(other), crate::map::NOT_HERE);
    edit(&mut map, r#"{"crs":"OGC:CRS84","right":[]}"#).unwrap();
    assert_eq!(map.validation("").unwrap().findings[0]["rule"], "schema.missing_target");
    let wrong = json!({"crs":"OGC:CRS84", "covers":{"shell":square()},"thing":[{"id":"away"}]});
    edit(&mut map, &wrong.to_string()).unwrap();
    assert_eq!(
      map.validation("").unwrap().findings[0]["rule"],
      "schema.wrong_link_kind"
    );
    assert_eq!(map.kind(source), crate::map::NOT_HERE);
  }

  #[test]
  fn invalid_coverage_refuses_the_entire_edit() {
    let mut map = open();
    for bad in [
      json!({}),
      json!([square()]),
      json!({"shell":[[1,2],[3,4]]}),
      json!({"shell":[[0,0],[1,0],[2,0]]}),
      json!({"shell":[[0,0],[1,1],[0,1],[1,0]]}),
      json!({"shell":[[0,0],[1,0],[1,0],[0,1]]}),
      json!({"shell":[[0,0],[1,0],[1,91_000_000_000_i64]]}),
      json!({"shell":[[0,0],[1,0],[1,0.1]]}),
      json!({"shell":[[0,0],[1,0],[1,1,1]]}),
      json!({"shell":square(),"holes":[]}),
      json!({"shell":square(),"kinds":{"left":{"shell":[]}}}),
      json!({"shell":square(),"kinds":{"both":"world"}}),
      json!({"shell":square(),"kinds":{"unknown":"world"}}),
      json!({"shell":square(),"incoming_m":{"thing.liked_by":1}}),
      json!({"shell":square(),"incoming_m":{"thing.likes":-1}}),
    ] {
      let data = json!({"crs":"OGC:CRS84","covers":bad,"left":[{"id":"x","plan":[0,0]}]});
      let error = edit(&mut map, &data.to_string()).unwrap_err();
      assert!(error.starts_with("covers:"), "{error}");
      assert_eq!(map.ids.count(), 0);
    }
  }
}
