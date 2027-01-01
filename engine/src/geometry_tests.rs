//! Tests of what the engine measures on lines, areas and places, through the
//! words that a rule calls.

mod distance;

use serde_json::json;

use crate::judge::{BEYOND_REACH, TOO_SHORT};
use crate::map::Map;
use crate::rows::edit;
use crate::session::{
  begin, border_nearest, crossings, direction_deg, kind, left_of, length_before, line_add, line_direction_deg,
  line_extend, line_has_extent, line_length, line_new, list_add, list_at, list_count, list_new, name, near_place,
  near_thing, own_crossings, place_along, place_at, place_distance, place_height, place_lon_ndeg, place_on,
  place_thing, position_count, turn_deg, vertex_turn_deg, why, with,
};
use crate::tests::{draw, open};

const M: f64 = 1e6;
/// A position on the map is as fine as 0.1 mm.
const GRID_M: f64 = 2e-4;

/// Judge this drawing, the first one first, with numbers from 0 on.
fn drawn(all: &[(&str, &[[f64; 2]])]) {
  let mut map = open();
  for (at, (kind, positions)) in all.iter().enumerate() {
    draw(&mut map, kind, &format!("{at}"), positions);
  }
  judge(map);
}

fn judge(map: Map) {
  with(|session| session.hold_map(map));
  begin(0, -1);
}

fn at(east: f64, north: f64) -> i32 {
  place_at(10.0, 20.0, 0.0, east, north)
}

#[track_caller]
fn is_near(one: f64, other: f64, by: f64) {
  assert!((one - other).abs() <= by, "{one} and {other}");
}

#[track_caller]
fn is_at(place: i32, east: f64, north: f64) {
  is_near(place_distance(place, at(east, north)) / M, 0.0, GRID_M);
}

/// The places of a list.
fn all(list: i32) -> Vec<i32> {
  (0..list_count(list)).map(|at| list_at(list, at) as i32).collect()
}

/// What the last word said about why it does not know.
fn reason() -> Option<(i32, i32)> {
  let said = why();
  with(|session| session.reason(said)).map(|why| (why.reason, why.subject))
}

#[test]
fn a_place_lies_so_far_along_a_line() {
  drawn(&[("line", &[[0.0, 0.0], [30.0, 0.0], [30.0, 40.0]])]);
  is_at(place_along(0, 0.0), 0.0, 0.0);
  is_at(place_along(0, 10.0 * M), 10.0, 0.0);
  is_at(place_along(0, 50.0 * M), 30.0, 20.0);
  // The length itself is the end, however it was added up.
  let end = place_along(0, line_length(0));
  assert_eq!(place_distance(end, place_on(0, -1)), 0.0);
  assert_eq!([place_along(0, line_length(0) + 2.0), place_along(0, -2.0)], [-2, -2]);
  assert_eq!(why(), -1);
  assert_eq!([place_along(0, f64::NAN), place_along(0, f64::INFINITY)], [-1, -1]);
}

#[test]
fn a_missing_bearing_cannot_hide_a_reversal() {
  let mut map = open();
  let y = 89_900_000_000_i64;
  let rows = json!({"crs":"OGC:CRS84","line": [
    {"id":"full","plan":[[0,y-10000,0],[0,y,0],[2,y,0],[-2,y,0],[2,y,0]]},
    {"id":"tail","plan":[[2,y,0],[-2,y,0],[-2,y,1],[2,y,0]]},
    {"id":"tiny","plan":[[0,y,0],[2,y,0]]}
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  assert!(vertex_turn_deg(0, place_on(0, 1)).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 0)));
  assert_eq!(vertex_turn_deg(0, place_on(0, 3)), 180.);
  assert_eq!(vertex_turn_deg(1, place_on(1, 1)), 180.);
  for i in [0, 2, 3] {
    assert_eq!(vertex_turn_deg(1, place_on(1, i)), f64::INFINITY);
  }
  assert!(vertex_turn_deg(2, place_on(2, 0)).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 2)));
}

#[test]
fn an_exact_length_finds_the_end_of_a_submicrometer_edge() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line": [{
    "id": "near-pole",
    "plan":[[0,89_999_898_000_i64,0],[0,89_999_900_000_i64,100],[1,89_999_900_000_i64,200]]
  }]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  let before = length_before(0, place_on(0, 1));
  let full = line_length(0);
  assert!(full > before && full - before < 1.0);
  assert_eq!(place_height(place_along(0, before)), 100_000.0);
  assert_eq!(place_height(place_along(0, full)), 200_000.0);
}

#[test]
fn short_edges_after_many_long_ones_still_reach_the_drawn_end() {
  let mut map = open();
  let mut at = vec![[0, 0]];
  at.extend((0..422).map(|i| [0, if i % 2 == 0 { 179_000_000 } else { -179_000_000 }]));
  at.extend((0..560).map(|i| [0, 46 * (i % 2)]));
  edit(&mut map, &json!({"crs":"OGC:CRS84","line": [{"id": "a", "plan":at.iter().map(|[y,x]|json!([x,y,null])).collect::<Vec<_>>()}]}).to_string()).unwrap();
  judge(map);
  let length = line_length(0);
  assert_eq!(length, length_before(0, place_on(0, -1)));
  for at in [800, 981, 982] {
    let bend = place_on(0, at);
    let found = place_along(0, length_before(0, bend));
    assert_eq!(place_distance(found, bend), 0.0);
  }
  assert_eq!(place_along(0, length + 2.0), -2);
}

#[test]
fn the_true_end_of_many_edges_is_the_last_vertex() {
  let mut map = open();
  let plan: Vec<_> = (0..=10_000).map(|i| json!([i % 2 * 130_000_000, 0, null])).collect();
  edit(
    &mut map,
    &json!({"crs":"OGC:CRS84","line":[{"id":"a","plan":plan}]}).to_string(),
  )
  .unwrap();
  judge(map);
  // All edges have this length. Their plain sum loses 27 micrometres.
  let end = 10_000. * length_before(0, place_on(0, 1));
  assert!(end - line_length(0) > 27.);
  for after in [line_length(0), end, end + 0.9] {
    assert_eq!(length_before(0, place_along(0, after)), line_length(0));
  }
  assert_eq!(place_along(0, end + 1.1), -2);
}

#[test]
fn it_goes_there_and_back() {
  let zigzag: Vec<[f64; 2]> = (0..50)
    .map(|at| [f64::from(at) * 7.3, f64::from(at % 3) * 2.1])
    .collect();
  drawn(&[("line", &zigzag)]);
  for step in 0..200 {
    let after = line_length(0) * f64::from(step) / 199.0;
    is_near(length_before(0, place_along(0, after)), after, 0.01);
  }
}

#[test]
fn two_positions_on_each_other_are_no_way() {
  let mut map = open();
  let at = [[0, 0], [0, 90_000], [0, 90_000], [0, 180_000]];
  edit(
    &mut map,
    &json!({"crs":"OGC:CRS84","line": [{"id": "0", "plan":at.iter().map(|[y,x]|json!([x,y,null])).collect::<Vec<_>>()}, {"id": "1", "plan": [[0, 0,null], [0, 0,null]]}]}).to_string(),
  )
  .unwrap();
  judge(map);
  is_near(length_before(0, place_along(0, 15.0 * M)), 15.0 * M, 0.01);
  for position in 0..4 {
    is_near(line_direction_deg(0, place_on(0, position)), 90.0, 1e-9);
  }
  assert!(line_direction_deg(1, place_on(1, 0)).is_nan());
  assert_eq!(reason(), None);
  assert_eq!(place_on(1, 0), -1);
}

#[test]
fn a_place_beside_a_line_counts_as_the_nearest_of_it() {
  drawn(&[("line", &[[0.0, 0.0], [30.0, 0.0], [30.0, 40.0]])]);
  is_near(length_before(0, at(12.0, -5.0)) / M, 12.0, GRID_M);
  is_near(line_direction_deg(0, at(12.0, -5.0)), 90.0, 1e-3);
  // Beyond the end it is the end.
  is_near(length_before(0, at(30.0, 90.0)) / M, 70.0, GRID_M);
  assert!(length_before(0, place_at(50.0, 20.0, 0.0, 0.0, 0.0)).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 0)));
}

#[test]
fn a_direction_counts_clockwise_from_north() {
  drawn(&[("line", &[[0.0, 0.0], [0.0, 30.0], [40.0, 30.0]])]);
  let middle = at(0.0, 0.0);
  let ways = [
    (0.0, 9.0),
    (9.0, 9.0),
    (9.0, 0.0),
    (0.0, -9.0),
    (-9.0, 0.0),
    (-9.0, 9.0),
  ];
  for ((east, north), degrees) in ways.into_iter().zip([0.0, 45.0, 90.0, 180.0, 270.0, 315.0]) {
    is_near(turn_deg(degrees, direction_deg(middle, at(east, north))), 0.0, 2e-3);
  }
  assert_eq!(direction_deg(middle, middle), f64::INFINITY);
  assert_eq!(why(), -1);
  assert!(direction_deg(middle, place_at(11.0, 20.0, 0.0, 0.0, 0.0)).is_nan());
  assert!(reason().is_some());
  // At a bend it is that of what comes, and at the end that of what came.
  for (position, degrees) in [(0, 0.0), (1, 90.0), (2, 90.0)] {
    is_near(
      turn_deg(degrees, line_direction_deg(0, place_on(0, position))),
      0.0,
      1e-3,
    );
  }
  assert_eq!(
    [(350.0, 10.0), (10.0, 350.0), (0.0, 180.0), (180.0, 0.0), (90.0, 90.0)].map(|(one, other)| turn_deg(one, other)),
    [20.0, -20.0, 180.0, 180.0, 0.0]
  );
}

#[test]
fn a_place_lies_to_the_left_or_to_the_right() {
  drawn(&[("line", &[[0.0, 0.0], [30.0, 0.0]])]);
  let [begin, end] = [at(0.0, 0.0), at(30.0, 0.0)];
  is_near(left_of(begin, end, at(10.0, 4.0)) / M, 4.0, GRID_M);
  is_near(left_of(end, begin, at(10.0, 4.0)) / M, -4.0, GRID_M);
  // The line goes on beyond both.
  is_near(left_of(begin, end, at(90.0, -4.0)) / M, -4.0, 1e-3);
  assert_eq!(left_of(begin, begin, end), f64::INFINITY);
  assert!(left_of(begin, end, place_at(50.0, 20.0, 0.0, 0.0, 0.0)).is_nan());
}

#[test]
fn a_border_goes_from_the_last_position_to_the_first() {
  let mut map = open();
  let at_m = [[0.0, 0.0], [20.0, 0.0], [20.0, 20.0], [0.0, 20.0]];
  let at: Vec<[i64; 2]> = at_m
    .iter()
    .map(|at| crate::measure::drawn_at(10.0, 20.0, 0.0, *at).unwrap().position)
    .map(|at| [at.lon_ndeg, at.lat_ndeg])
    .collect();
  let ring = json!({"crs":"OGC:CRS84","ring": [{"id": "0", "plan":{"shell": at}}]});
  edit(&mut map, &ring.to_string()).unwrap();
  judge(map);
  let near = border_nearest(0, place_at(10.0, 20.0, 0.0, 3.0, 5.0));
  is_at(near, 0.0, 5.0);
  assert!(place_height(near).is_nan());
  is_at(border_nearest(0, place_at(10.0, 20.0, 0.0, -3.0, -5.0)), 0.0, 0.0);
}

#[test]
fn crossings_come_in_the_order_of_the_first_line() {
  drawn(&[
    ("line", &[[0.0, 0.0], [50.0, 0.0], [100.0, 0.0]]),
    ("line", &[[80.0, -9.0], [80.0, 9.0], [20.0, 9.0], [20.0, -9.0]]),
    ("ring", &[[60.0, -5.0], [70.0, -5.0], [70.0, 5.0], [60.0, 5.0]]),
    ("left", &[[20.0, 0.0]]),
  ]);
  let found = all(crossings(0, 1));
  assert_eq!(found.len(), 2);
  is_at(found[0], 20.0, 0.0);
  is_at(found[1], 80.0, 0.0);
  // They lie on the first line, so its lengths are there.
  is_near(length_before(0, found[1]) / M, 80.0, GRID_M);
  assert_eq!(all(crossings(0, 2)).len(), 2);
  assert_eq!(all(crossings(2, 0)).len(), 2);
  assert_eq!(all(crossings(0, 3)).len(), 0);
  assert_eq!(all(own_crossings(0)).len(), 0);
}

#[test]
fn who_shares_an_end_touches_there() {
  drawn(&[
    ("line", &[[0.0, 0.0], [50.0, 7.0]]),
    ("line", &[[50.0, 7.0], [90.0, -4.0]]),
  ]);
  let [touches] = all(crossings(0, 1))[..] else {
    panic!("they touch once");
  };
  assert_eq!(place_distance(touches, place_on(0, -1)), 0.0);
  assert_eq!(place_distance(touches, place_on(1, 0)), 0.0);
}

#[test]
fn an_upright_line_has_no_plan_to_cross() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[
    {"id":"a","plan":[[0,0,100],[0,0,200]]},
    {"id":"b","plan":[[0,0,null],[100000,0,null]]}
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  assert_eq!(map.things(0).count(), 1);
  assert_eq!(map.validation("").unwrap().findings[0]["rule"], "schema.geometry");
}

#[test]
fn a_line_through_the_same_position_twice_crosses_there_once() {
  let eight = [
    [0.0, 0.0],
    [10.0, 10.0],
    [20.0, 0.0],
    [10.0, -10.0],
    [0.0, 0.0],
    [-10.0, 10.0],
    [-10.0, -10.0],
  ];
  drawn(&[("line", &eight), ("ring", &eight)]);
  for thing in [0, 1] {
    let found = all(own_crossings(thing));
    assert_eq!(found.len(), 1);
    is_at(found[0], 0.0, 0.0);
  }
}

#[test]
fn own_crossings_with_one_rounded_fraction_keep_the_walking_order() {
  // Two arms cut the first edge so near each other that both fractions
  // are the same float. The later arm cuts it first.
  let mut map = open();
  let plan = [
    [0, 0],
    [150_000_003, 0],
    [75_000_090, 116_216_142],
    [75_000_091, -116_216_142],
    [75_000_090, 116_216_141],
  ]
  .map(|[x, y]| json!([x, y, null]));
  edit(
    &mut map,
    &json!({"crs":"OGC:CRS84","line":[{"id":"a","plan":plan}]}).to_string(),
  )
  .unwrap();
  judge(map);
  let east: Vec<_> = all(own_crossings(0)).into_iter().map(place_lon_ndeg).collect();
  // The last contact lies on a later edge.
  assert_eq!(east, [75_000_001., 75_000_002., 75_000_091.]);
}

#[test]
fn a_return_and_a_later_touch_mark_the_same_turn_once() {
  // At 60 degrees the return ends one longitude step (56 um)
  // beside the first leg. The last leg touches the turn again.
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[{"id":"a","plan":[
    [0,60_000_000_000_i64,0],[0,60_000_100_000_i64,1],[0,60_000_100_000_i64,2],
    [1,60_000_080_000_i64,3],[10_000,60_000_080_000_i64,4],[10_000,60_000_100_000_i64,5],
    [0,60_000_100_000_i64,6]
  ]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  let [turn] = all(own_crossings(0))[..] else {
    panic!("one turn");
  };
  assert_eq!(place_distance(turn, place_on(0, 1)), 0.0);
  assert_eq!(place_height(turn), 1000.0);
}

/// Each position is where the line comes to it, whatever was added up before.
#[test]
fn a_bend_far_along_a_line_is_that_bend() {
  let bends: Vec<[f64; 2]> = (0..1500).map(|at| [f64::from(at), f64::from(at % 2) * 1.7]).collect();
  drawn(&[("line", &bends)]);
  for at in 0..bends.len() as i32 {
    let bend = place_on(0, at);
    let found = place_along(0, length_before(0, bend));
    assert_eq!(place_distance(found, bend), 0.0);
    assert_eq!(line_direction_deg(0, found), line_direction_deg(0, bend), "{at}");
  }
  let start = place_along(0, -0.7);
  assert_eq!(place_distance(start, place_on(0, 0)), 0.0);
}

#[test]
fn a_position_that_is_there_twice_is_one_place() {
  drawn(&[
    ("ring", &[[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0], [0.0, 0.0]]),
    ("line", &[[-3.0, -1.0], [0.0, 0.0]]),
    ("line", &[[2.0, 1.0], [0.0, 3.0], [0.0, 3.0], [2.0, 3.0]]),
    ("line", &[[0.0, 3.0], [3.0, 2.0]]),
    // It really comes there again.
    ("line", &[[0.0, 3.0], [5.0, 3.0], [5.0, 9.0], [0.0, 3.0]]),
  ]);
  for (one, other, wanted) in [(0, 1, 1), (1, 0, 1), (2, 3, 1), (4, 3, 2)] {
    assert_eq!(list_count(crossings(one, other)), wanted, "{one} and {other}");
  }
  let place = list_at(crossings(0, 1), 0) as i32;
  assert_eq!(length_before(0, place), 0.0);
}

#[test]
fn what_is_not_there_has_no_crossings_that_one_could_know() {
  drawn(&[("line", &[[0.0, 0.0], [4.0, 0.0]])]);
  for unknown in [|| crossings(0, 7), || crossings(7, 0), || own_crossings(7)] {
    assert_eq!((unknown(), reason()), (-1, Some((TOO_SHORT, 7))));
  }
  let (here, far) = (place_on(0, 0), place_at(40.0, 20.0, 0.0, 0.0, 0.0));
  assert_eq!((left_of(here, here, far), why()), (f64::INFINITY, -1));
}

/// A list of kinds: 0 are lines, 1 are rings.
fn kinds(all: &[i32]) -> i32 {
  let list = list_new();
  all.iter().for_each(|&kind| assert!(list_add(list, kind.into()) > 0));
  list
}

fn may_look(meters: f64) {
  with(|session| session.look(Some(meters * M)));
}

#[test]
fn the_nearest_things_come_first() {
  drawn(&[
    ("line", &[[0.0, 0.0], [10.0, 0.0]]),
    ("line", &[[0.0, 3.0], [10.0, 3.0]]),
    ("ring", &[[-5.0, -5.0], [5.0, -5.0], [0.0, 5.0]]),
    ("line", &[[0.0, -2.0], [10.0, -2.0]]),
    ("line", &[[20.0, 0.0], [30.0, 0.0]]),
    ("line", &[[-2.9, 0.0], [-2.9, -9.0]]),
  ]);
  may_look(20.0);
  assert_eq!(all(near_thing(0, kinds(&[0]), 2.5 * M)), [3]);
  // Exactly so far is near enough, but for the grid of the map.
  assert_eq!(all(near_thing(0, kinds(&[0]), 3.001 * M)), [3, 5, 1]);
  assert_eq!(all(near_thing(0, kinds(&[1, 0]), 2.5 * M)), [2, 3]);
  assert_eq!(all(near_thing(0, kinds(&[]), 9.0 * M)), [0; 0]);
  // A place also finds what it lies on.
  assert_eq!(all(near_place(place_on(0, 0), kinds(&[0, 1]), 1.0 * M)), [0, 2]);
  assert_eq!(all(near_place(at(14.9, 0.0), kinds(&[0]), 5.2 * M)), [0, 4]);
}

#[test]
fn an_unrelated_edit_cannot_clear_an_anonymous_nearby_candidate() {
  let mut map = open();
  draw(&mut map, "right", "0", &[[0.0, 0.0]]);
  edit(&mut map, r#"{"crs":"OGC:CRS84","left":[{"plan":[0,91000000000]}]}"#).unwrap();
  edit(
    &mut map,
    r#"{"crs":"OGC:CRS84","left":[{"id":"unrelated","plan":[0,0]}]}"#,
  )
  .unwrap();
  judge(map);
  may_look(2.0);
  assert_eq!(near_thing(0, kinds(&[3]), M), -1);
  assert_eq!(reason().map(|(why, _)| why), Some(crate::judge::MISSING_THING_CODE));
}

#[test]
fn a_place_finds_what_it_is_on_also_between_two_positions() {
  drawn(&[
    ("line", &[[-3.0, -3.0], [3.0, 3.1]]),
    ("line", &[[900.0, 0.0], [900.0, 1.0]]),
  ]);
  may_look(20.0);
  for part in 1..40 {
    let place = place_along(0, f64::from(part) * 0.2045 * M);
    assert_eq!(all(near_place(place, kinds(&[0]), 0.0)), [0], "{part}");
    assert_eq!(all(near_place(place, kinds(&[1]), 0.0)), [0; 0]);
  }
}

#[test]
fn a_distance_below_0_finds_nothing_and_a_part_of_a_micrometer_is_not_too_far() {
  drawn(&[
    ("line", &[[0.0, 0.0], [10.0, 0.0]]),
    ("line", &[[5.0, -1.0], [5.0, 1.0]]),
  ]);
  may_look(0.333_333);
  assert_eq!(all(near_thing(0, kinds(&[0]), -1.0)), [0; 0]);
  assert_eq!(all(near_thing(0, kinds(&[0]), M / 3.0)), [1]);
}

#[test]
fn whoever_looks_too_far_is_stopped() {
  drawn(&[("line", &[[0.0, 0.0], [10.0, 0.0]])]);
  assert_eq!((near_thing(0, kinds(&[0]), 0.0), why()), (-1, -1));
  assert!(with(|session| session.wrong_look()).is_some());
  begin(0, -1);
  assert_eq!(with(|session| session.wrong_look()), None);
  may_look(2.0);
  assert_eq!(all(near_thing(0, kinds(&[0]), 2.0 * M)), [0; 0]);
  assert_eq!(with(|session| session.wrong_look()), None);
  let old = place_on(0, 0);
  begin(0, -1);
  may_look(2.0);
  assert_eq!(near_place(old, kinds(&[0]), M), -1);
  let why = crate::session::near_error().unwrap();
  assert!(
    why.contains("1000 mm") && why.contains("outside this judgement") && why.contains("2000 mm"),
    "{why}"
  );
  assert_eq!(near_place(place_on(0, 0), kinds(&[0]), f64::NAN), -1);
  assert!(with(|session| session.wrong_look()).is_some());
}

/// Whoever judges a part of a map brings `reach` around what is judged, and not
/// around what that leads to.
#[test]
fn how_far_a_rule_looks_counts_from_what_is_judged() {
  drawn(&[
    ("line", &[[0.0, 0.0], [10.0, 0.0]]),
    ("line", &[[5.0, 3.0], [5.0, 40.0]]),
    ("thing", &[]),
  ]);
  may_look(43.1);
  assert_eq!(all(near_place(place_on(0, 1), kinds(&[0]), 6.0 * M)), [0, 1]);
  // It begins 3 m away and ends 40 m away, so 3.1 m are left around all of it.
  assert_eq!(all(near_thing(1, kinds(&[0]), 3.05 * M)), [0]);
  assert_eq!(
    (near_thing(1, kinds(&[0]), 3.2 * M), reason()),
    (-1, Some((BEYOND_REACH, 1)))
  );
  may_look(6.1);
  assert_eq!(all(near_place(place_on(1, 0), kinds(&[0]), 3.05 * M)), [1, 0]);
  assert_eq!(
    (near_place(place_on(1, 1), kinds(&[0]), 0.0), reason()),
    (-1, Some((BEYOND_REACH, 1)))
  );
  assert_eq!(with(|session| session.wrong_look()), None);
  // What has no place itself looks from where its links lead.
  begin(2, -1);
  may_look(5.0);
  assert_eq!(all(near_place(place_on(1, 0), kinds(&[0]), 5.0 * M)), [1, 0]);
}

#[test]
fn reach_covers_the_whole_linked_area_even_where_a_hole_touches_its_border() {
  let square = [[0, 0], [0, 100_000], [100_000, 100_000], [100_000, 0]];
  let mut outline = square.to_vec();
  outline.extend([[0, 0], [100_000, 50_000], [50_000, 100_000]]);
  for full in [true, false] {
    let mut map = open();
    let rings =
      json!({"crs":"OGC:CRS84","ring": [{"id": "A", "plan":{"shell":outline}}, {"id": "B", "plan":{"shell":square}}]});
    edit(&mut map, &rings.to_string()).unwrap();
    let points = if full {
      json!([{"id": "P", "plan":[50_000, 50_000]}])
    } else {
      json!([])
    };
    edit(&mut map, &json!({"crs":"OGC:CRS84","left": points}).to_string()).unwrap();
    judge(map);
    may_look(1.0);
    // The middle of the hole can be left out even with a meter to spare.
    assert_eq!((near_thing(1, kinds(&[3]), M), reason()), (-1, Some((BEYOND_REACH, 1))));
    begin(1, -1);
    may_look(1.0);
    assert_eq!(list_count(near_thing(0, kinds(&[3]), M)), 0);
  }
}

/// A place on another thing lies on the grid of the map, and so a hair beside
/// what is judged, also where the two meet.
#[test]
fn where_two_things_meet_all_of_the_reach_is_left() {
  drawn(&[
    ("line", &[[0.0, 0.0], [97.3, 31.7]]),
    ("line", &[[11.1, 29.9], [53.7, -8.3]]),
  ]);
  may_look(9.0);
  for (one, other) in [(0, 1), (1, 0)] {
    let place = list_at(crossings(one, other), 0) as i32;
    assert_eq!(all(near_place(place, kinds(&[0]), 9.0 * M)).len(), 2);
  }
}

/// The plane at a place also shows what lies on the other side of the Earth.
#[test]
fn nothing_on_the_other_side_of_the_earth_is_near() {
  let mut map = open();
  draw(&mut map, "line", "0", &[[0.0, 0.0], [10.0, 0.0]]);
  let far = json!({"crs":"OGC:CRS84","line": [{"id": "1", "plan":[[-160_000_000_000_i64,-10_000_000_000_i64,null],[-160_000_000_000_i64,-10_000_010_000_i64,null]]}]});
  edit(&mut map, &far.to_string()).unwrap();
  judge(map);
  may_look(300.0);
  assert_eq!(
    (near_thing(1, kinds(&[0]), 10.0 * M), reason()),
    (-1, Some((BEYOND_REACH, 1)))
  );
}

/// The tree passes over nothing, also around the pole, across the antimeridian
/// and beside edges of many kilometers.
#[test]
fn a_tree_of_boxes_loses_nothing() {
  let mut state = 7_u64;
  let mut next = |below: f64| {
    state = state.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
    (state >> 33) as f64 / f64::from(1_u32 << 31) * below
  };
  for (lat, lon) in [(0.0, 180.0), (88.9, 10.0), (-45.0, -70.0)] {
    let mut map = open();
    for number in 0..300 {
      let (east, north) = (next(9_000.0), next(9_000.0));
      let long = if number % 10 == 0 { 9_000.0 } else { 40.0 };
      let kind = if number % 3 == 0 { "ring" } else { "line" };
      let corners = [[0.0, 0.0], [next(long), 0.0], [0.0, 1.0 + next(long)]];
      let at = corners.map(|[x, y]| {
        let place = crate::measure::drawn_at(lat, lon, 0.0, [east + x, north + y]).unwrap();
        [place.position.lat_ndeg, place.position.lon_ndeg]
      });
      edit(
        &mut map,
        &json!({"crs":"OGC:CRS84",kind: [{"id": number.to_string(), "plan":if kind=="ring"{json!({"shell":at.map(|[y,x]|[x,y])})}else{json!(at.map(|[y,x]|json!([x,y,null]))) }}]}).to_string(),
      )
      .unwrap();
    }
    judge(map);
    let mut count = 0;
    for thing in 0..60 {
      begin(thing, -1);
      may_look(20_000.0);
      let within = next(300.0) * M;
      let mut found = all(near_thing(thing, kinds(&[0, 1]), within));
      count += found.len();
      found.sort_unstable();
      let wanted: Vec<i32> = (0..300)
        .filter(|&other| {
          other != thing
            && with(|session| {
              let map = session.map().unwrap();
              let from = crate::measure::Place::drawn(map, thing as u32, 0).unwrap();
              let frame = crate::frame::LocalFrame::at(from.position);
              let shapes = [thing, other].map(|one| crate::nearby::shape(map, &frame, one as u32));
              crate::nearby::apart_um(&shapes[0], &shapes[1], within).is_some()
            })
        })
        .collect();
      assert_eq!(found, wanted);
    }
    assert!(count > 100, "{count}");
  }
}

#[test]
fn a_line_that_was_made_is_a_line_for_each_word() {
  drawn(&[
    ("line", &[[4.0, 0.0], [0.0, 0.0]]),
    ("line", &[[4.0, 0.0], [4.0, 3.0]]),
    ("line", &[[2.0, 3.0], [2.0, -3.0]]),
  ]);
  begin(2, -1);
  let made = line_new();
  let places = [
    place_on(0, 1),
    place_on(0, 0),
    place_on(1, 0),
    place_on(1, 1),
    place_on(2, 1),
  ];
  let counts: Vec<i32> = places.iter().map(|&place| line_add(made, place)).collect();
  assert_eq!(counts, [1, 2, 3, 4, 5]);
  let there = position_count(made);
  assert_eq!((there, kind(made)), (5, -1));
  let own = own_crossings(made);
  assert_eq!(list_count(own), 1);
  let crossing = list_at(own, 0) as i32;
  is_at(crossing, 3.0, 0.0);
  // Whoever asks for the thing of a place gets one that is on the map.
  assert_eq!(
    [crossing, place_on(made, 3), place_on(made, 4)].map(place_thing),
    [0, 1, 2]
  );
  is_near(length_before(made, place_on(made, 3)) / M, 7.0, GRID_M);
  // It crosses the first part and touches the end.
  assert_eq!(list_count(crossings(2, made)), 2);
  // It is not among what was read or is named, since it has no id.
  name(made);
  with(|session| {
    assert_eq!(session.named(), [2]);
    assert_eq!(session.touched(), [0, 1, 2]);
  });
  // Only such a line gets longer, and only with a place.
  assert_eq!(
    [
      line_add(0, places[0]),
      line_add(made, -1),
      line_add(made + 1, places[0])
    ],
    [-1; 3]
  );
  begin(2, -1);
  assert_eq!((position_count(made), line_add(made, place_on(0, 0))), (0, -1));
  assert_ne!(line_new(), made);
}

#[test]
fn a_made_line_that_is_too_short_names_something_with_an_id() {
  drawn(&[("line", &[[0.0, 0.0], [4.0, 0.0]]), ("line", &[[1.0, 0.0], [4.0, 0.0]])]);
  let id = |thing: i32| with(|session| session.map().unwrap().id(thing as u32).to_owned());
  begin(1, -1);
  let made = line_new();
  assert_eq!((own_crossings(made), reason()), (-1, Some((TOO_SHORT, made))));
  assert_eq!(id(made), "");
  let place = place_on(0, 0);
  line_add(made, place);
  assert!(line_direction_deg(made, place).is_nan());
  assert_eq!((reason(), id(made).as_str()), (Some((TOO_SHORT, made)), "0"));
}

#[test]
fn a_made_line_has_the_heights_of_its_places() {
  let mut map = open();
  edit(
    &mut map,
    &json!({"crs":"OGC:CRS84", "line": [
      { "id": "high", "plan":[[0,0,1000],[0,10000,3000]] },
      { "id": "flat", "plan":[[0,20000,null],[0,30000,null]] },
    ]})
    .to_string(),
  )
  .unwrap();
  judge(map);
  let made = line_new();
  let middle = place_along(0, line_length(0) / 2.0);
  assert_eq!([line_add(made, middle), line_add(made, place_on(0, 1))], [1, 2]);
  is_near(place_height(place_on(made, 0)) / M, 2.0, 1e-3);
  is_near(place_height(place_along(made, line_length(made) / 2.0)) / M, 2.5, 1e-3);
  line_add(made, place_on(1, 0));
  line_add(made, place_on(0, 0));
  let heights: Vec<f64> = (0..4).map(|at| place_height(place_on(made, at)) / M).collect();
  is_near(heights[0], 2.0, 1e-3);
  is_near(heights[1], 3.0, 1e-3);
  assert!(heights[2].is_nan());
  is_near(heights[3], 1.0, 1e-3);
  // The one without a height is named, and not the first of the line.
  assert_eq!(place_thing(place_on(made, 2)), 1);
}

#[test]
fn a_made_line_is_no_larger_than_a_thing_on_the_map() {
  drawn(&[
    ("line", &[[-15_000.0, 0.0], [0.0, 0.0]]),
    ("line", &[[0.0, 0.0], [15_000.0, 0.0]]),
  ]);
  begin(0, -1);
  let made = line_new();
  let far = [place_on(0, 0), place_on(1, 0), place_on(1, 1)].map(|place| line_add(made, place));
  assert_eq!((far, reason()), ([1, 2, -1], Some((TOO_SHORT, 1))));
  assert_eq!(position_count(made), 2);
}

#[test]
fn a_long_repeated_prefix_is_not_the_whole_line() {
  drawn(&[("line", &[[0., 0.], [1., 0.]])]);
  begin(0, -1);
  let line = line_new();
  let start = place_on(0, 0);
  assert_eq!(line_has_extent(line), -1);
  assert_eq!(line_extend(line, start, start), 1);
  assert_eq!(line_has_extent(line), -1);
  for count in 2..=9999 {
    assert_eq!(line_extend(line, start, start), count);
  }
  assert_eq!(line_has_extent(line), 0);
  let end = place_on(0, 1);
  assert_eq!(line_extend(line, end, end), 10000);
  assert_eq!(line_has_extent(line), 1);
  begin(0, -1);
  assert_eq!(line_has_extent(line), -1);
}

#[test]
fn a_batch_checks_every_place_and_only_new_lines_request_evidence() {
  drawn(&[
    ("line", &[[-15_000.0, 0.0], [0.0, 0.0]]),
    ("line", &[[0.0, 0.0], [15_000.0, 0.0]]),
  ]);
  begin(0, -1);
  let first = place_on(0, 0);
  let next = place_on(0, 1);
  let far = place_on(1, 1);
  let last = place_on(1, 0);
  let (old, new) = (line_new(), line_new());
  assert_eq!(line_add(old, first), 1);
  assert_eq!(line_extend(new, first, next), 2);
  with(|s| {
    let lines = &s.map().unwrap().made;
    assert!(lines.extended(old as u32).is_none());
    assert!(lines.extended(new as u32).is_some());
  });
  assert_eq!(line_extend(new, far, last), -1);
  assert_eq!(reason(), Some((TOO_SHORT, 1)));
  let scratch = line_new();
  assert_eq!(line_extend(scratch, first, last), -1);
  assert_eq!(line_extend(scratch, -1, -1), -1);
  assert_eq!(reason(), None); // An expired handle must not inherit the gap.
  assert_eq!(line_extend(scratch, next, first), -1);
  assert_eq!(line_extend(scratch, first, first + 256), -1);
}

#[test]
fn nobody_looks_around_a_made_line() {
  // An edit between two pieces is near nothing that was read.
  drawn(&[
    ("line", &[[1.0, 0.0], [5.0, 0.0]]),
    ("line", &[[45.0, 0.0], [50.0, 0.0]]),
  ]);
  begin(0, -1);
  may_look(1.0);
  let made = line_new();
  for place in [place_on(0, 0), place_on(0, 1), place_on(1, 0)] {
    line_add(made, place);
  }
  let all = kinds(&[0]);
  let wrong = || with(|session| session.wrong_look());
  assert_eq!((near_thing(0, all, M).is_negative(), wrong()), (false, None));
  assert_eq!(near_thing(made, all, M), -1);
  assert!(wrong().is_some_and(|wrong| wrong.contains("not on the map")));
  begin(0, -1);
  may_look(1.0);
  let made = line_new();
  line_add(made, place_on(0, 0));
  assert_eq!(near_place(place_on(made, 0), kinds(&[0]), M), -1);
  assert!(wrong().is_some());
}

#[test]
fn an_old_number_of_a_made_line_finds_nothing_on_another_map() {
  let lines: &[(&str, &[[f64; 2]])] = &[("line", &[[0.0, 0.0], [4.0, 0.0]])];
  drawn(lines);
  let first = crate::session::selected();
  begin(0, -1);
  let old = line_new();
  line_add(old, place_on(0, 0));
  drawn(lines);
  begin(0, -1);
  let new = line_new();
  line_add(new, place_on(0, 1));
  assert_ne!(old, new);
  assert_eq!([old, new].map(position_count), [0, 1]);
  crate::session::select(first);
  assert_eq!([old, new].map(position_count), [0, 0]);
}

#[test]
fn distinct_crossings_can_have_the_same_pin() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,0],[10,0,1000]]},
    {"id":"B","plan":[[4,-1,null],[5,3,null],[4,-2,null]]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  let hits = all(crossings(0, 1));
  assert_eq!(hits.len(), 2);
  assert_eq!(place_distance(hits[0], hits[1]), 0.);
  assert!(place_height(hits[0]) < place_height(hits[1]));
}

#[test]
fn a_linked_vertex_is_not_a_rounded_pin() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","left":[
    {"id":"A","plan":[0,0]},{"id":"B","plan":[1,0]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  may_look(1.);
  let wanted = kinds(&[kind(0)]);
  assert_eq!((near_thing(1, wanted, M), reason()), (-1, Some((BEYOND_REACH, 1))));
  assert_eq!(
    (near_place(place_on(1, 0), wanted, M), reason()),
    (-1, Some((BEYOND_REACH, 1)))
  );
  assert_eq!(list_count(near_thing(1, wanted, M - 111.)), 1);
}

#[test]
fn an_interpolated_half_millimetre_stays_on_the_tie() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,73],[18,0,1743]]},
    {"id":"B","plan":[[10,-1,0],[10,1,0]]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  // 73 + 1670 * 1113 / 2004 = 1000.5 mm. The park's lower
  // band edge at 1000 mm must break here.
  let point = all(crossings(0, 1))[0];
  assert_eq!(place_height(point), 1_000_500.);
}

/// A cold checkout needs only Python's standard library and the engine.
/// Keep the oracle out of the ordinary Rust test dependency graph.
#[test]
#[ignore = "run make hunt-grid to supply the reference cases"]
fn check_reference_drawings() {
  #[derive(serde::Deserialize)]
  struct Case {
    rows: serde_json::Value,
    hits: i32,
    own: bool,
    distance: f64,
    area: Option<f64>,
    holds: bool,
  }

  let cases = std::fs::read_to_string("../target/hunt/grid.jsonl").unwrap();
  assert!(cases.lines().count() >= 90);
  for row in cases.lines() {
    let case: Case = serde_json::from_str(row).unwrap();
    let mut map = open();
    edit(&mut map, &case.rows.to_string()).unwrap();
    let [a, b, ring] = ["A", "B", "R"].map(|id| map.ids.find(id).map(|t| t as i32));
    let (a, b) = (a.unwrap(), b.unwrap());
    judge(map);
    begin(a, -1);
    assert_eq!(list_count(crossings(a, b)), case.hits, "{row}");
    let contacts = list_count(own_crossings(a));
    assert!(contacts >= 0 && (contacts > 0) == case.own, "{row}");
    let distance = crate::session::thing_distance(a, b);
    assert!((distance - case.distance).abs() < 1e-7, "{row} got {distance}");
    if let Some(expected) = case.area {
      let ring = ring.unwrap();
      let size = crate::session::area_size(ring);
      assert!((size - expected).abs() < 1e-12, "{row} got {size}");
      assert_eq!(
        crate::session::area_holds(ring, place_on(b, 0)),
        i32::from(case.holds),
        "{row}"
      );
    }
  }
}

#[test]
fn a_half_grid_crossing_uses_the_same_height_after_a_move_east() {
  use crate::session::{line_nearest, place_lon_ndeg};
  for (west, east, pin, height) in [
    (9_i64, 10_i64, 10_i64, 600_000.),
    (-1_000_000_000, -999_999_999, -1_000_000_000, 400_000.),
    (179_999_999_999, -180_000_000_000, -180_000_000_000, 600_000.),
    (-180_000_000_000, -179_999_999_999, -180_000_000_000, 400_000.),
  ] {
    for (start, end) in [(west, east), (east, west)] {
      let mut map = open();
      let rows = json!({"crs":"OGC:CRS84","line":[
        {"id":"A","plan":[[start,0,2000],[end,0,2000]]},
        {"id":"B","plan":[[west,-1,0],[east,1,1000]]}]});
      edit(&mut map, &rows.to_string()).unwrap();
      judge(map);
      // The exact midpoint rounds away from zero before normalizing.
      let hit = all(crossings(0, 1))[0];
      assert_eq!(place_lon_ndeg(hit), pin as f64);
      assert_eq!(place_height(line_nearest(1, hit)), height);
    }
  }
}
