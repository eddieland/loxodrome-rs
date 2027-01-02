//! The flat plane against whole numbers. Nothing here opens a map, because
//! none may be flat yet.

use num_rational::Ratio;

use super::*;
use crate::frame::{PlanePoint, chord_m, nearest_on_segment, plane_distance_um};
use crate::meet::meet_itself_within;
use crate::nearby::{apart_um, candidate};

/// 1 µm, 1 mm, 1 inch, 1 m, a count whose squares overflow 128 bits, and the
/// coarsest that a schema may have.
const RESOLUTIONS: [u64; 6] = [1, 1_000, 25_400, 1_000_000, 250_000_000, 20_000_000_000];
const EDGE: i64 = 500_000_000_000;
/// The origin, far from it, two corners and the middle of a side.
const HOMES: [[i64; 2]; 5] = [
  [0, 0],
  [123_456_789_012, -400_000_000_001],
  [EDGE, EDGE],
  [-EDGE, EDGE],
  [0, -EDGE],
];
const MICRO: Space = Space::Flat { resolution_um: 1 };

fn at([x, y]: [i64; 2]) -> GridPosition {
  GridPosition {
    lat_ndeg: y,
    lon_ndeg: x,
  }
}

fn xy(at: GridPosition) -> [i64; 2] {
  [at.lon_ndeg, at.lat_ndeg]
}

/// Whole numbers from −most to most, the same ones each time.
fn numbers(mut state: u64) -> impl FnMut(i64) -> i64 {
  move |most| {
    state ^= state << 13;
    state ^= state >> 7;
    state ^= state << 17;
    (state % (2 * most as u64 + 1)) as i64 - most
  }
}

/// From a home towards the inside of the map, so that nothing leaves it.
fn inside(home: [i64; 2], [x, y]: [i64; 2]) -> [i64; 2] {
  let way = |home: i64, by: i64| if home > 0 { home - by.abs() } else { home + by.abs() };
  [way(home[0], x), way(home[1], y)]
}

fn square(a: PlanePoint, b: PlanePoint) -> i128 {
  let [x, y] = [0, 1].map(|i| i128::from(a[i]) - i128::from(b[i]));
  x * x + y * y
}

#[test]
fn the_last_micrometre_fits_in_five_bytes_and_the_next_one_is_refused() {
  for resolution_um in RESOLUTIONS {
    let space = Space::Flat { resolution_um };
    for x in [-EDGE, -1, 0, 1, EDGE] {
      for y in [-EDGE, 0, EDGE] {
        assert_eq!(space.check(at([x, y])), Ok(()));
        // A map keeps the low five bytes and fills in the sign.
        assert_eq!([x, y].map(|um| um << 24 >> 24), [x, y]);
      }
    }
    for far in [EDGE + 1, -EDGE - 1, 1 << 39, -(1 << 39) - 1, i64::MAX, i64::MIN] {
      let says = |x, y| space.check(at([x, y])).unwrap_err();
      let expected = |axis| format!("{axis} from -500 km to 500 km, in counts of {resolution_um} um");
      assert_eq!(says(far, 0), expected("x"));
      assert_eq!(says(0, far), expected("y"));
      assert_eq!(says(far, far), expected("x"));
    }
  }
  // What the limit is there for: one more bit and the sign is lost.
  let wraps = 1_i64 << 39;
  assert_eq!(wraps << 24 >> 24, -wraps);
}

#[test]
fn places_planes_and_distances_agree_with_whole_numbers() {
  let mut next = numbers(1);
  let corners = [[-EDGE, -EDGE], [EDGE, EDGE], [EDGE, -EDGE], [0, 0], [1, -1]];
  let mut pairs: Vec<_> = corners.iter().flat_map(|&a| corners.map(|b| [a, b])).collect();
  for home in HOMES {
    for reach in [3, 40_000_000, 20_000_000_000, EDGE] {
      for _ in 0..200 {
        pairs.push([[next(EDGE), next(EDGE)], inside(home, [next(reach), next(reach)])]);
        pairs.push([home, inside(home, [next(reach), next(reach)])]);
      }
    }
  }
  for [a, b] in pairs {
    let [from, to] = [a, b].map(|one| MICRO.place(at(one)));
    assert_eq!(from[2], 0.0);
    let apart = [b[0] - a[0], b[1] - a[1]];
    assert_eq!(MICRO.plane(at(a)).project(to), apart);
    assert_eq!(MICRO.chart(at(a)).project(to), Some(apart));
    // Within a nanometre of the exact root, also across the whole map.
    let nm = (chord_m(from, to) * 1e9).round() as i128;
    let exact = square(a, b) * 1_000_000;
    assert!(
      (nm - 1).max(0).pow(2) <= exact && exact <= (nm + 1).pow(2),
      "{a:?} {b:?}"
    );
  }
}

/// The limit of a drawing and of a shell, along an axis, aslant and across.
#[test]
fn a_limit_holds_to_the_micrometre_wherever_the_origin_is() {
  let mut next = numbers(6);
  let mut above = 0;
  for (limit_m, by) in [
    (Space::MAX_EXTENT_M, [20_000_000_000, 0]),
    (Space::MAX_EXTENT_M, [12_000_000_000, 16_000_000_000]),
    (2.0 * Space::MAX_EXTENT_M, [0, -40_000_000_000]),
    (Space::MAX_CORNER_M, [360_000_000_000, -480_000_000_000]),
  ] {
    // Where the distance in metres comes out a little above 20 km.
    let mut origins = vec![[262_143_999_996, 0], [0, 0]];
    origins.extend((0..300).map(|_| [next(EDGE), next(EDGE)]));
    for [x, y] in origins {
      // Move the drawing until both ends are on the map.
      let start = [0, 1].map(|i| [x, y][i].clamp(-EDGE - by[i].min(0), EDGE - by[i].max(0)));
      let [a, b] = [start, [start[0] + by[0], start[1] + by[1]]].map(|one| MICRO.place(at(one)));
      assert!(!MICRO.is_beyond(a, b, limit_m) && !MICRO.is_beyond(b, a, limit_m));
      above += usize::from(chord_m(a, b) > limit_m);
      // One micrometre more on either axis is too far.
      for axis in 0..2 {
        let mut far = start;
        far[axis] -= if by[axis] < 0 { -1 } else { 1 };
        assert!(MICRO.is_beyond(MICRO.place(at(far)), b, limit_m));
      }
    }
  }
  assert!(above > 20, "a plain distance would do, it is above only {above} times");
}

#[test]
fn a_search_keeps_what_lies_at_the_very_limit() {
  // Whole distances along 3, 4, 5, so the limit itself is exact.
  for home in HOMES {
    for five in [5, 5_000, 127_000, 20_000_000_000_i64] {
      let shed = inside(home, [five / 5 * 3, five / 5 * 4]);
      let [a, b] = [home, shed].map(|one| [MICRO.place(at(one))]);
      assert_eq!(square(home, shed), i128::from(five).pow(2));
      assert!(candidate(&a, &b, five as f64 / 1e6), "{home:?} {five}");
    }
  }
}

#[test]
fn a_segment_is_divided_exactly_and_rounds_once() {
  let mut next = numbers(2);
  let (mut most, mut halves) = (0.0_f64, 0);
  for home in HOMES {
    for reach in [1, 50, 25_400, 20_000_000_000, 2 * EDGE] {
      for _ in 0..300 {
        let [a, b] = [0, 1].map(|_| {
          let by = [next(reach), next(reach)];
          if reach > EDGE {
            by.map(|um| um / 2)
          } else {
            inside(home, by)
          }
        });
        // Small fractions tie often. The others are as large as twice an
        // area that spans the whole map.
        for largest in [6, 1 << 40, 4_000_000_000_000_000_000] {
          let scale = if largest > 1 << 40 { 1_000_000 } else { 1 };
          let whole = i128::from(next(largest).abs() + 1) * scale;
          let part = i128::from(next(largest).abs()) * scale % (whole + 1);
          let found = MICRO.along(at(a), at(b), part, whole);
          assert_eq!(MICRO.check(found), Ok(()));
          // The other way round it is the same place.
          assert_eq!(MICRO.along(at(b), at(a), whole - part, whole), found);
          let mut off = [0.0; 2];
          for axis in 0..2 {
            // Twice the error as a fraction with this denominator.
            let way = i128::from(b[axis] - a[axis]) * part;
            let error = 2 * (i128::from(xy(found)[axis] - a[axis]) * whole - way);
            // A half goes up, so only the upper limit can be reached.
            assert!(-whole < error && error <= whole, "{a:?} {b:?} {part}/{whole}");
            halves += usize::from(error == whole);
            off[axis] = error as f64 / whole as f64 / 2.0;
          }
          most = most.max(off[0].hypot(off[1]));
        }
        assert_eq!(MICRO.along(at(a), at(b), 0, 7), at(a));
        assert_eq!(MICRO.along(at(a), at(b), 7, 7), at(b));
      }
    }
  }
  assert!(halves > 100, "{halves}");
  assert!((0.7..0.7072).contains(&most), "{most}");
  // It agrees with a library for fractions, and a moved origin moves it along.
  let (gate, bench) = ([-7, 4], [18, -3]);
  for part in 0..=10 {
    let exact = [0, 1].map(|i| {
      let way = Ratio::new(i128::from(bench[i] - gate[i]) * part, 10);
      (Ratio::from(i128::from(gate[i])) + way + Ratio::new(1, 2))
        .floor()
        .to_integer() as i64
    });
    assert_eq!(xy(MICRO.along(at(gate), at(bench), part, 10)), exact);
    for [x, y] in [[1, 1], [-1_001, 999], [EDGE - 18, 4 - EDGE]] {
      let [from, to] = [gate, bench].map(|[u, v]| at([u + x, v + y]));
      let moved = [exact[0] + x, exact[1] + y];
      assert_eq!(xy(MICRO.along(from, to, part, 10)), moved);
    }
  }
}

#[test]
fn an_offset_turns_left_rounds_once_and_stops_at_the_edge() {
  let draw = |y, x, turned, by| MICRO.offset(y, x, turned, by).map(xy);
  assert_eq!(draw(0.0, 0.0, 0.0, [1.5, 0.25]), Some([1_500_000, 250_000]));
  for home in [
    [0, 0],
    [123_456_789_012, -400_000_000_001],
    [-479_999_999_999, 480_000_000_000],
  ] {
    let [x, y] = home.map(|um| um as f64 / 1e6);
    // Quarter turns are exact, in metres, inches and single micrometres.
    for by in [
      [20_000_000_000, 0],
      [12_000_000_000, 16_000_000_000],
      [25_400, -3 * 25_400],
      [1, -2],
    ] {
      let mut turned = by;
      for quarter in 0..8 {
        let found = draw(y, x, 90.0 * f64::from(quarter), by.map(|um| um as f64 / 1e6));
        assert_eq!(found, Some([home[0] + turned[0], home[1] + turned[1]]));
        turned = [-turned[1], turned[0]];
      }
    }
    // Any other turn keeps the length, but for one rounding.
    for degrees in 0..360 {
      let found = draw(y, x, f64::from(degrees), [30.0, 40.0]).unwrap();
      let off = plane_distance_um(found, home) - 50e6;
      assert!(off.abs() < 0.708, "{degrees}: {off}");
    }
  }
  assert_eq!(draw(0.0, 0.0, 0.0, [12_000.0, 16_000.1]), None);
  assert_eq!(draw(0.0, 0.0, 0.0, [0.0, 20_000.0_f64.next_up()]), None);
  let edge = 500_000.0_f64;
  for sign in [-1.0, 1.0] {
    assert_eq!(draw(sign * edge, 0.0, 0.0, [0.0; 2]), Some([0, sign as i64 * EDGE]));
    // Neither the origin nor the place may leave the map.
    for (y, x) in [(0.0, sign * edge), (sign * edge, 0.0)] {
      let out = [x / edge * 1e-6, y / edge * 1e-6];
      assert_eq!(draw(y, x, 0.0, out), None);
      assert!(draw(y, x, 180.0, out).is_some());
      assert_eq!(draw(y * 1.000_001, x * 1.000_001, 0.0, [0.0; 2]), None);
    }
  }
  assert_eq!(draw(f64::NAN, 0.0, 0.0, [0.0; 2]), None);
  assert_eq!(draw(0.0, 0.0, 0.0, [f64::NAN, 0.0]), None);
}

#[test]
fn metres_stand_for_degrees_with_x_first() {
  assert_eq!(MICRO.degrees(at([-1_500_000, EDGE])), [-1.5, 500_000.0]);
}

#[test]
fn equal_offsets_tie_wherever_two_walks_end() {
  let mut next = numbers(3);
  for home in HOMES {
    for _ in 0..200 {
      let [u, v] = [next(1_000_000).abs(), next(1_000_000).abs()];
      let apart = MICRO.end_chord_m(at([0, 0]), at([u, v]));
      for by in [[u, v], [v, u]] {
        let [a, b] = [home, inside(home, by)].map(at);
        assert_eq!(MICRO.end_chord_m(a, b), apart);
        assert_eq!(MICRO.end_chord_m(b, a), apart);
      }
      assert!((apart - chord_m([0.0; 3], MICRO.place(at([u, v])))).abs() < 1e-12);
    }
  }
}

/// A change here changes answers once flat maps open. `retrace_um` is the least
/// whole number that is enough. `pin_tie_um` is twice that, so it can be 1 µm
/// more than the least: 71,846 at 1 inch, where 71,845 would do.
#[test]
fn the_tolerances_cover_two_and_four_moves_with_little_to_spare() {
  let all = RESOLUTIONS.map(|resolution_um| {
    let space = Space::Flat { resolution_um };
    let (retrace, side) = (space.retrace_um(), i128::from(resolution_um) + 1);
    // The square root of two, compared without a root.
    assert!((retrace - 1).pow(2) < 2 * side * side && 2 * side * side < retrace * retrace);
    assert_eq!(space.pin_tie_um(), 2.0 * retrace as f64);
    // Four moves, compared without a root.
    let tie = space.pin_tie_um() as i128;
    assert!((tie - 2).pow(2) < 8 * side * side && 8 * side * side < tie * tie);
    assert_eq!(space.grid_um(), 2.0);
    retrace
  });
  assert_eq!(all, [3, 1_416, 35_923, 1_414_215, 353_553_393, 28_284_271_249]);
}

/// Drawn on a diagonal through the middles of the squares between counts. So
/// each vertex can round to either side, as far as rounding goes.
#[test]
fn a_straight_return_is_found_with_every_vertex_rounded_as_far_as_it_goes() {
  for resolution_um in &RESOLUTIONS[..5] {
    let space = Space::Flat {
      resolution_um: *resolution_um,
    };
    let step = *resolution_um as i64;
    let far = if step > 1_000_000 { 50 } else { 10_000 };
    for home in HOMES {
      // Right of the way, left of it. All stand for the middle of a square.
      let right = |i: i64| {
        inside(
          [home[0] / step * step, home[1] / step * step],
          [(i + 1) * step, i * step],
        )
      };
      let left = |i: i64| {
        inside(
          [home[0] / step * step, home[1] / step * step],
          [i * step, (i + 1) * step],
        )
      };
      let line = [right(0), right(far), left(far / 2)];
      let [a, b, c] = line;
      let plane = space.plane(at(a));
      let drawn = line.map(|one| plane.project(space.place(at(one))));
      // As far as the tolerance was derived for, and no less.
      let (off, ..) = nearest_on_segment(c, &[a, b]);
      let drift = std::f64::consts::SQRT_2 * step as f64;
      assert!((off / drift - 1.0).abs() < 1e-9, "{off} of {drift}");
      let turns = |points: &[PlanePoint], allowed| !meet_itself_within(points, false, allowed).is_empty();
      let [p, q, r] = drawn;
      for points in [[p, q, r], [r, q, p]] {
        assert!(turns(&points, space.retrace_um()), "{step} {points:?}");
        // Half a count on each axis alone, without the other side, misses it.
        assert!(!turns(&points, space.retrace_um() / 2), "{step} {points:?}");
      }
    }
  }
}

/// True lines in 64ths of a count, drawn twice, each time rounded to counts.
/// The path then goes through places on both drawings, which round to 1 µm.
#[test]
fn a_path_through_places_on_two_drawings_of_one_line_returns_too() {
  const PART: i64 = 64;
  let mut next = numbers(4);
  let mut most: [f64; 5] = [0.0; 5];
  for (number, &resolution_um) in RESOLUTIONS[..5].iter().enumerate() {
    let (space, step) = (Space::Flat { resolution_um }, resolution_um as i64);
    // Count in whole steps, to the nearest. All ties go one way.
    let snap = |parts: i64| (parts + PART / 2).div_euclid(PART) * step;
    let long = (14_000_000_000 / step).min(1_000_000);
    for home in [[0, 0], [EDGE, EDGE], [-EDGE, EDGE]] {
      for _ in 0..400 {
        // Equal parts of one true segment are exact in 64ths.
        let way = [0, 1].map(|_| next(long * PART / 20));
        if way.iter().map(|n| n.abs()).sum::<i64>() < PART {
          continue;
        }
        let begin = [0, 1].map(|_| next(PART));
        let mark = |i: i64| {
          let parts = [0, 1].map(|axis| begin[axis] + way[axis] * i);
          let middle = home.map(|um| (um - um.signum() * 20_000_000_000) / step * step);
          at([0, 1].map(|axis| middle[axis] + snap(parts[axis])))
        };
        let (one, other) = ([mark(-10), mark(10)], [mark(-9), mark(9)]);
        let place = |[a, b]: [GridPosition; 2]| {
          let part = i128::from(next(10_000).abs());
          space.along(a, b, part, 10_000)
        };
        let mut place = place;
        let path = [one[0], one[1], place(other)];
        let all = [
          path,
          [place(one), other[1], other[0]],
          [place(one), place(one), place(other)],
        ];
        for line in all {
          assert!(line.iter().all(|&p| space.check(p).is_ok()));
          let plane = space.plane(line[0]);
          let [a, b, c] = line.map(|p| plane.project(space.place(p)));
          let [to, back] = [[b[0] - a[0], b[1] - a[1]], [c[0] - b[0], c[1] - b[1]]];
          let along = -(i128::from(to[0]) * i128::from(back[0]) + i128::from(to[1]) * i128::from(back[1]));
          let longer = square(a, b).max(square(b, c));
          let shared = along as f64 / (longer as f64).sqrt();
          let allowed = space.retrace_um();
          // Without a shared run of that length it is a bend, not a return.
          if shared <= allowed as f64 * 1.01 {
            continue;
          }
          let off = if square(a, b) > square(b, c) {
            nearest_on_segment(c, &[a, b]).0
          } else {
            nearest_on_segment(a, &[b, c]).0
          };
          most[number] = most[number].max(off / allowed as f64);
          let found = meet_itself_within(&[a, b, c], false, allowed);
          assert_eq!(found, [(0, 1, 1)], "{resolution_um} {line:?}");
        }
      }
    }
  }
  // The sweep came well past a single displacement at every resolution.
  assert!(most.iter().all(|&share| (0.45..=1.0).contains(&share)), "{most:?}");
}

/// Why the allowance counts the second rounding. Both drawings stand for the
/// line from (½, 0) to (154½, 272), and the path turns back on it.
#[test]
fn at_one_micrometre_a_return_through_places_needs_more_than_two() {
  let mower = [[1, 0], [155, 272]].map(at);
  let path = [[27, 48], [108, 190]].map(at);
  let places = [(mower, 8), (mower, 42), (path, 7)].map(|([a, b], part)| xy(MICRO.along(a, b, part, 60)));
  assert_eq!(places, [[22, 36], [109, 190], [36, 65]]);
  let (off, ..) = nearest_on_segment(places[2], &places[..2]);
  assert!((2.07..2.08).contains(&off), "{off}");
  assert_eq!(meet_itself_within(&places, false, 2), []);
  assert_eq!(meet_itself_within(&places, false, MICRO.retrace_um()), [(0, 1, 1)]);
}

/// What the allowance does not cover, as its comment says: places on a line
/// that was itself made of places on a drawing.
#[test]
fn a_third_rounding_is_more_than_the_allowance_covers() {
  let path = [[-115, -117], [43, 42], [-19, -16]];
  let (off, ..) = nearest_on_segment(path[2], &path[..2]);
  assert!((3.09..3.10).contains(&off), "{off}");
  assert_eq!(MICRO.retrace_um(), 3);
  assert_eq!(meet_itself_within(&path, false, 3), []);
  assert_eq!(meet_itself_within(&path, false, 4), [(0, 1, 1)]);
}

#[test]
fn two_equal_distances_stay_within_the_band_of_a_pin() {
  for resolution_um in &RESOLUTIONS[..5] {
    let space = Space::Flat {
      resolution_um: *resolution_um,
    };
    let step = *resolution_um as i64;
    for [x, y] in HOMES.map(|home| home.map(|um| um / step * step - um.signum() * 80 * step)) {
      let grid = |u: i64, v: i64| [x + u * step, y + v * step];
      // The mower stands in the middle of a square, halfway between two walls
      // on diagonals through such middles. It rounds towards the first wall,
      // and both walls round the other way.
      let mower = grid(1, 1);
      let walls = [11, -11].map(|k| [grid(k - 20, k + 20), grid(k + 20, k - 20)]);
      let plane = space.plane(at(mower));
      let seen = |one: PlanePoint| plane.project(space.place(at(one)));
      let [a, b] = walls.map(|wall| nearest_on_segment(seen(mower), &wall.map(seen)).0);
      let apart = (a - b).abs();
      let moved = std::f64::consts::SQRT_2 * 2.0 * step as f64;
      assert!((apart / moved - 1.0).abs() < 1e-6, "{a} {b} {moved}");
      assert!(apart <= space.pin_tie_um());
      // Two vertices instead of four would not do.
      assert!(apart > std::f64::consts::SQRT_2 * 1.9 * step as f64);
    }
  }
}

/// The note to E1 in docs/flat-maps.md: on the curve a place on an edge of
/// 20 km can stand 25 mm beside its projection. Here only rounding is left.
#[test]
fn a_place_on_a_long_edge_lies_beside_it_by_one_rounding_at_any_resolution() {
  let mut next = numbers(5);
  let mut most: f64 = 0.0;
  for resolution_um in RESOLUTIONS {
    let (space, step) = (Space::Flat { resolution_um }, resolution_um as i64);
    for home in HOMES.map(|home| home.map(|um| um / step * step)) {
      for _ in 0..200 {
        let counts = 20_000_000_000 / step;
        let [a, b] = [0, 1].map(|_| inside(home, [next(counts) * step, next(counts) * step]));
        if a == b {
          continue;
        }
        let whole = i128::from(next(1 << 40).abs() + 2);
        let part = i128::from(next(1 << 40).abs()) % whole;
        let place = space.along(at(a), at(b), part, whole);
        // From a plane far away, where the curve of the Earth would show.
        let plane = space.plane(at(inside(home, [20_000_000_000, 0])));
        let [p, q, r] = [at(a), at(b), place].map(|one| plane.project(space.place(one)));
        let cross = crate::meet::side(p, q, r);
        // At most √½, squared and without a root.
        assert!(2 * cross * cross <= square(p, q), "{a:?} {b:?} {part}/{whole}");
        let (off, ..) = nearest_on_segment(r, &[p, q]);
        most = most.max(off);
        assert!(2.0 * off < space.grid_um());
      }
    }
  }
  assert!((0.65..0.7072).contains(&most), "{most}");
}

#[test]
fn a_long_edge_of_a_shell_is_straight_in_the_plane_too() {
  let corners = [[-EDGE, -EDGE], [EDGE, -EDGE], [-EDGE, 99_999_999_999]];
  let plane = MICRO.plane(at([-400_000_000_000, 7]));
  let chart = MICRO.chart(at(corners[0]));
  for (a, b) in [(0, 1), (1, 2), (2, 0)] {
    let [from, to] = [corners[a], corners[b]].map(|one| MICRO.place(at(one)));
    let middle = MICRO.middle(from, to);
    for seen in [
      [from, to, middle].map(|one| plane.project(one)),
      [from, to, middle].map(|one| chart.project(one).unwrap()),
    ] {
      let [p, q, r] = seen;
      assert!(nearest_on_segment(r, &[p, q]).0 <= 0.708);
      assert!([0, 1].iter().all(|&i| (p[i] + q[i] - 2 * r[i]).abs() <= 1));
    }
    assert_eq!(MICRO.bow_um(1_000_000_000_000, chord_m(from, to)), 0.0);
  }
  assert_eq!(
    [0.0, 0.25, 1_000.0, 1_000.5].map(|um| MICRO.chart_um(um)),
    [0, 1, 1_000, 1_001]
  );
}

/// The park of one survey, measured from five origins.
#[test]
fn a_drawing_gives_one_answer_wherever_the_origin_is() {
  let shed = [[0, 0], [4_000_000, 0], [4_000_000, 3_000_000], [0, 3_000_000]];
  let path = [[9_000_000, -2_000_001], [7_000_003, 1_000_000], [12_000_000, 9_000_000]];
  let answers = HOMES.map(|[x, y]| {
    // Away from the nearest edge, without mirroring the drawing.
    let origin = [x, y].map(|um| um - um.signum() * 20_000_000);
    let move_to = |[u, v]: [i64; 2]| MICRO.place(at([origin[0] + u, origin[1] + v]));
    let plane = MICRO.plane(at([origin[0] + 5, origin[1] - 11]));
    let [shed, path] = [shed.map(move_to).to_vec(), path.map(move_to).to_vec()].map(|all| plane.project_all(&all));
    (apart_um(&(shed.clone(), true), &(path.clone(), false), 1e9), shed, path)
  });
  assert!(answers.iter().all(|one| *one == answers[0]));
  assert_eq!(answers[0].0, Some(3_000_003.0));
}
