//! Compare the public words, including the spatial index and both ends of a
//! threshold.
use serde_json::json;

use super::{M, all, drawn, is_near, judge, kinds, may_look, reason};
use crate::judge::TOO_SHORT;
use crate::rows::edit;
use crate::session::{
  begin, border_distance, distance_to_thing, drop_map, kind, length_before, line_nearest, near_place, near_thing,
  place_along, place_distance, place_on, thing_distance, with,
};
use crate::tests::open;

#[test]
fn a_pin_is_not_a_measurement() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[{"id":"F","plan":[[0,0,null],[10000,4000,null]]}],
    "left":[{"id":"P","plan":[0,14592]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  let frame = map.ids.find("F").unwrap() as i32;
  let post = map.ids.find("P").unwrap() as i32;
  judge(map);
  begin(post, -1);
  may_look(2.);
  let p = place_on(post, 0);
  let d = distance_to_thing(p, frame);
  is_near(d, 1_499_478., 1.);
  assert_eq!(d, thing_distance(post, frame));
  let pin = line_nearest(frame, p);
  is_near(place_distance(p, pin), 1_499_540., 1.);
  assert_eq!(all(near_place(p, kinds(&[0]), 1_499_500.)), [frame]);
  assert_eq!(distance_to_thing(pin, frame), 0.);
  assert_eq!(all(near_place(pin, kinds(&[0]), 0.)), [frame]);
}

#[test]
fn a_display_tie_never_changes_search_order_membership_or_height() {
  use crate::session::{nearest_pin, place_height};

  let mut map = open();
  // A is about 0.22 mm farther than B. The first edge of C is
  // that far above its last edge too, with a different survey.
  let rows = json!({"crs":"OGC:CRS84","left":[{"id":"P","plan":[0,0]}],
  "line":[
    {"id":"A","plan":[[-10000,9002,null],[10000,9002,null]]},
    {"id":"C","plan":[[-10000,9002,1000],[10000,9002,1000],[10000,9000,0],[-10000,9000,0]]},
    {"id":"B","plan":[[-10000,9000,null],[10000,9000,null]]}
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  let [post, a, b, c] = ["P", "A", "B", "C"].map(|id| map.ids.find(id).unwrap() as i32);
  judge(map);
  begin(post, -1);
  may_look(2.);
  let p = place_on(post, 0);
  let d = distance_to_thing(p, c);
  assert_eq!(place_height(line_nearest(c, p)), 0.);
  let pin = nearest_pin(c, p);
  assert!(place_height(pin) > 0.);
  assert!(place_distance(p, pin) > d + 100.);
  assert_eq!(distance_to_thing(p, c), d);
  assert_eq!(all(near_place(p, kinds(&[0]), d)), [b, c]);
  assert_eq!(all(near_thing(post, kinds(&[0]), d + 320.)), [b, c, a]);
}

#[test]
fn a_first_edge_just_inside_the_tie_keeps_the_pin() {
  use crate::session::nearest_pin;

  // The last vertex is the closest. In exact numbers the first edge is less
  // than 320 um farther, and its rounded distance is one float beyond that.
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","left":[{"id":"P","plan":[0,0]}],"line":[{"id":"a","plan":[
    [30_000_026,-30_002_375,null],[30_000_083,60_001_945,null],[23_267,30_202_210,null]
  ]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  let [post, line] = ["P", "a"].map(|id| map.ids.find(id).unwrap() as i32);
  judge(map);
  begin(post, -1);
  let p = place_on(post, 0);
  assert_eq!(place_distance(line_nearest(line, p), place_on(line, 2)), 0.);
  let bend = length_before(line, place_on(line, 1));
  assert!(length_before(line, nearest_pin(line, p)) < bend);
}

#[test]
fn interiors_borders_and_crossings() {
  drawn(&[
    ("ring", &[[0., 0.], [5., 0.], [5., 5.], [0., 5.]]),
    ("line", &[[1., 2.], [4., 2.]]),
    ("line", &[[2., -1.], [2., 6.]]),
    ("thing", &[]),
  ]);
  assert_eq!(thing_distance(1, 2), 0.);
  with(|session| assert_eq!(session.touched(), [0, 1, 2]));
  let p = place_on(1, 0);
  assert_eq!(distance_to_thing(p, 0), 0.);
  is_near(border_distance(0, p), M, 150.);
  assert_eq!(border_distance(0, place_on(0, 0)), 0.);
  assert_eq!(thing_distance(0, 1), 0.);
  assert_eq!(thing_distance(1, 1), 0.);
  assert!(thing_distance(3, 0).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 3)));
  assert!(distance_to_thing(p, 3).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 3)));
}

#[test]
fn the_near_ends_can_be_close_when_the_starts_are_far_apart() {
  drawn(&[
    ("line", &[[-15_000., 0.], [0., 0.]]),
    ("line", &[[15_000., 0.], [1., 0.]]),
    ("left", &[[-10_000., 0.]]),
    ("left", &[[15_000., 0.]]),
  ]);
  may_look(20_000.);
  let lines = kinds(&[kind(0)]);
  let gap = thing_distance(0, 1);
  is_near(gap, M, 150.);
  assert_eq!(all(near_thing(0, lines, gap)), [1]);
  assert!(all(near_thing(0, lines, gap.next_down())).is_empty());
  begin(2, -1);
  may_look(20_000.);
  let post = place_on(2, 0);
  let gap = distance_to_thing(post, 1);
  assert_eq!(gap, thing_distance(2, 1));
  let lines = kinds(&[kind(0)]);
  assert_eq!(all(near_place(post, lines, gap)), [0, 1]);
  assert_eq!(all(near_place(post, lines, gap.next_down())), [0]);
  assert!(distance_to_thing(post, 3).is_nan());
  assert_eq!(reason(), Some((TOO_SHORT, 3)));
}

#[test]
fn a_hundred_thousand_pairs_in_random_parks() {
  // Each thread has an engine of its own.
  std::thread::scope(|threads| {
    for first in [0, 250, 500, 750] {
      threads.spawn(move || pairs_in_random_parks(first..first + 250));
    }
  });
}

fn pairs_in_random_parks(parks: std::ops::Range<usize>) {
  let mut state = 17_u64;
  let mut random = |n: i64| {
    state = state.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
    ((state >> 1) as i64) % n
  };
  // Each park draws 256 numbers, so that all of them follow one another.
  for _ in 0..parks.start * 256 {
    random(1);
  }
  for park in parks {
    let mut map = open();
    let mut rows = json!({"crs":"OGC:CRS84","left":[],"line":[],"ring":[]});
    for i in 0..11 {
      let mut position = || {
        let (x, y) = (random(60_000_000) - 30_000_000, random(60_000_000) - 30_000_000);
        match park % 4 {
          0 => [x, y],
          1 => [x - x.signum() * 180_000_000_000, y],
          pole if i == 0 => [0, if pole == 2 { 90_000_000_000 } else { -90_000_000_000 }],
          pole => [
            x * 6000,
            (90_000_000_000 - y.abs() - 1) * if pole == 2 { 1 } else { -1 },
          ],
        }
      };
      let (table, plan) = match i % 3 {
        0 => ("left", json!(position())),
        1 => (
          "line",
          json!([position(), position(), position()].map(|[x, y]| json!([x, y, null]))),
        ),
        _ => ("ring", json!({"shell":[position(),position(),position(),position()]})),
      };
      rows[table]
        .as_array_mut()
        .unwrap()
        .push(json!({"id":i.to_string(),"plan":plan}));
    }
    edit(&mut map, &rows.to_string()).unwrap();
    let handle = with(|s| s.hold_map(map));
    for from in 0..10 {
      begin(from, -1);
      may_look(20_000.);
      let p = if kind(from) == 0 {
        place_along(from, M)
      } else {
        place_on(from, 0)
      };
      for other in (0..11).filter(|&i| i != from) {
        let wanted = kinds(&[kind(other)]);
        for (origin, distance, search) in [
          (
            from,
            thing_distance(from, other),
            near_thing as fn(i32, i32, f64) -> i32,
          ),
          (p, distance_to_thing(p, other), near_place),
        ] {
          assert!(distance.is_finite(), "park {park}, {from} to {other}");
          for d in [distance.next_down(), distance, random(8000) as f64 * M] {
            let found = search(origin, wanted, d);
            assert!(found >= 0);
            assert_eq!(
              all(found).contains(&other),
              distance <= d,
              "park {park}, {from} to {other}, {distance} vs {d}"
            );
          }
        }
      }
    }
    drop_map(handle);
  }
}

#[test]
fn a_post_on_the_search_circle_is_found_in_both_directions() {
  let mut map = open();
  // In the plane at (0,0) the line is parallel to (3,4).
  // The post projects to (37960,52965), so its distance is
  // (3*52965 - 4*37960)/5 = 1411 µm.
  let rows = json!({"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,null],[742,996,null]]},
    {"id":"B","plan":[[742,996,null],[0,0,null]]}],
    "left":[{"id":"P","plan":[341,479]}]});
  edit(&mut map, &rows.to_string()).unwrap();
  let [a, b, p] = ["A", "B", "P"].map(|id| map.ids.find(id).unwrap() as i32);
  judge(map);
  begin(a, -1);
  may_look(1.);
  let point = place_on(p, 0);
  assert_eq!(all(near_thing(a, kinds(&[kind(p)]), 1411.)), [p]);
  assert_eq!(all(near_place(point, kinds(&[kind(a)]), 1411.)), [a, b]);
  for line in [a, b] {
    assert_eq!(distance_to_thing(point, line), 1411.);
    assert_eq!(thing_distance(line, p), 1411.);
  }
}

#[test]
fn a_touch_survives_a_change_of_longitude_at_a_half_step() {
  let y = 60_000_020_000_i64;
  for x in [0, 40_000, -179_000_000_000_i64] {
    let mut map = open();
    let rows = json!({"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[x,y+10000,0],[x-40000,y,0]]},
      {"id":"B","plan":[[x-30000,y,0],[x-50000,y,0]]}
    ]});
    edit(&mut map, &rows.to_string()).unwrap();
    judge(map);
    may_look(1.);
    // The northings at the three ends round to -1114122 µm.
    assert_eq!(all(crate::session::crossings(0, 1)).len(), 1);
    assert_eq!(thing_distance(0, 1), 0.);
    assert_eq!(all(near_thing(0, kinds(&[0]), 0.)), [1]);
  }
}

#[test]
fn interpolating_a_link_cannot_create_reach() {
  let mut map = open();
  let rows = json!({"crs":"OGC:CRS84","line":[
    {"id":"A","plan":[[0,0,0],[0,2,0]]},
    {"id":"B","plan":[[1,0,0],[1,2,0]]}
  ]});
  edit(&mut map, &rows.to_string()).unwrap();
  judge(map);
  may_look(1.);
  let middle = place_along(1, crate::session::line_length(1) / 2.);
  let wanted = kinds(&[0]);
  assert_eq!(near_place(middle, wanted, M), -1);
  assert_eq!(reason(), Some((crate::judge::BEYOND_REACH, 1)));
  assert_eq!(all(near_place(middle, wanted, M - 111.)), [1, 0]);
}

#[test]
fn the_meridian_of_a_polar_pin_comes_from_the_colatitudes() {
  for pole in [-90_000_000_000_i64, 90_000_000_000] {
    let mut map = open();
    let rows = json!({"crs":"OGC:CRS84","line":[
      {"id":"A","plan":[[0,pole-pole.signum(),0],[90_000_000_000_i64,pole-2*pole.signum(),0]]}
    ]});
    edit(&mut map, &rows.to_string()).unwrap();
    judge(map);
    let middle = place_along(0, crate::session::line_length(0) / 2.);
    // The two horizontal radii are in ratio 1:2. atan(2), to a nanodegree.
    assert_eq!(crate::session::place_lon_ndeg(middle), 63_434_948_823.);
  }
}
