//! A ramp has a forbidden range of rises, or a minimum rise.
//! Check the measurement and every completion a half-line can distinguish.
use serde_json::json;

use crate::judge::{drop_rule, judge_at, judge_begin, judge_measured, judge_passes, judge_said, open_rule};
use crate::map::Map;
use crate::schema::Schema;
use crate::session::{drop_map, rule_also, rule_bound, with};
use crate::tests::{schema, signed};

#[test]
fn complete_rises_on_both_sides_of_exact_limits() {
  let mut layout = schema();
  layout["kinds"][6]["properties"][0]["unit"] = json!("um");
  let layout = signed(layout);
  let schema = Schema::read(&layout.to_string()).unwrap();
  let mm = |count: i64| json!({"count": count, "unit": "mm", "of": "Length"});
  let mut seed = 7103_u32;
  let mut pick = |n: u32| {
    seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
    (seed >> 8) % n
  };
  for edge in [-9_000_000_000_000_i64, -1, 0, 9_000_000_000_000] {
    for (band, strict) in [(true, false), (false, true), (false, false)] {
      let mut section = json!({
        "format":3, "words_of_core":3, "schema":layout["digest"], "words":{},
        "properties":[], "kinds":[], "texts":[], "labels":[], "files":[], "examples":[],
        "rule":{"id":"line.rise","version":1,"kind":"line","text":"Check the rise.",
          "limit":{"name":"rise_mm","value":mm(edge),"stricter":if band {1} else {-1},
            "exact":true,"break_at":strict,"why":"Ramp"},
          "numbers":[{"name":"min_lip_mm","of":"Length","value":1,"stricter":-1,"exact":true,"why":"Room"}]}
      });
      if band {
        section["rule"]["limit"]["upper"] = json!("top_mm");
        section["rule"]["ends"] = json!([{"name":"top_mm","of":"Length","value":edge+1,"stricter":-1,"why":"Ramp"}]);
      }
      let rule = open_rule(&layout.to_string(), &section.to_string(), "", "").unwrap();
      judge_passes(rule, 1);
      let low = (edge * 1000) as f64;
      let high = low + 1000.;
      for i in 0..96 {
        let mut map = Map::new(schema.clone()).unwrap();
        let lip = 999 + pick(4);
        let x = pick(3001) as i32 - 1000;
        let rows = json!({"crs":"OGC:CRS84","line":[{"id":format!("r{i}"),"plan":[[0,0,lip],[20000,0,x]]}]});
        crate::rows::edit(&mut map, &rows.to_string()).unwrap();
        let ramp = map.geometry(0, 7).unwrap();
        let measured_lip = ramp.height_um(0).unwrap() as f64;
        let offset = ramp.height_um(1).unwrap() as f64;
        let handle = with(|s| s.hold_map(map));
        let rise = match pick(7) {
          0 => low.next_down(),
          1 => low,
          2 => low.next_up(),
          3 => high.next_down(),
          4 => high,
          5 => high.next_up(),
          _ => low + offset,
        };
        let direction = pick(3) as i32 - 1;
        let expected = verdict(rise, direction, low, band, strict, lip);
        assert_eq!(judge_begin(rule, 0), 1);
        assert_eq!(judge_at(rule, 0, 0), -1);
        if direction != 0 {
          assert_eq!(rule_bound(direction, 9, 0), 0);
        }
        assert_eq!(rule_also(0, measured_lip), 0);
        judge_measured(rule, rise, -1);
        let said = judge_said(rule).unwrap();
        for key in ["passed", "findings", "gaps"] {
          assert_eq!(
            said[key].as_array().unwrap().len(),
            usize::from(key == expected),
            "{edge} mm band={band} strict={strict} {rise:?} µm {lip} µm {direction}: {said}"
          );
        }
        drop_map(handle);
      }
      drop_rule(rule);
    }
  }
}

// One representative in every interval, both edges, and the observed
// endpoint suffice even for a strict minimum.
fn verdict(rise: f64, direction: i32, low: f64, band: bool, strict: bool, lip: u32) -> &'static str {
  let high = low + 1000.;
  let mut passes = false;
  let mut fails = false;
  for possible in [rise, low - 1., low, low + 500., high, high + 1.] {
    let allowed = match direction {
      -1 => possible <= rise,
      1 => possible >= rise,
      _ => possible == rise,
    };
    if allowed {
      let bad_rise = if band {
        low < possible && possible < high
      } else {
        possible < low || (strict && possible == low)
      };
      if bad_rise || lip < 1000 {
        fails = true;
      } else {
        passes = true;
      }
    }
  }
  match (passes, fails) {
    (true, false) => "passed",
    (false, true) => "findings",
    (true, true) => "gaps",
    _ => unreachable!(),
  }
}
