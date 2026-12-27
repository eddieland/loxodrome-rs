//! Measurements of the park. The schema declares them, and rules in every
//! language call them.

use loxodrome_rules::{AnyLine, Known, Length, Line, NoVerdict, Place, Point, Reason, meters};

use crate::kinds::{Chute, Post, PostAgeGroup, Slide, direction_deg, own_crossings};

pub mod kinds {
  //! Printed from `schema.toml`: a type for each kind.
  include!(concat!(env!("OUT_DIR"), "/kinds.rs"));
}

kinds::make!(
  drops,
  steepest,
  sand,
  total,
  for_toddlers,
  leaning,
  how_many,
  rope,
  closest,
  strip_crossings
);

pub fn drops(line: Chute) -> Known<Vec<Length>> {
  let heights: Vec<Length> = line
    .places()
    .map(|p| line.geometry().height_at(p))
    .collect::<Known<_>>()?;
  Ok(heights.windows(2).map(|two| two[0] - two[1]).collect())
}

pub fn steepest(chute: Chute) -> Known<Option<Place>> {
  let mut most = meters(0.0);
  let mut found = None;
  for (drop, place) in drops(chute)?.into_iter().zip(chute.places()) {
    if drop > most {
      (most, found) = (drop, Some(place));
    }
  }
  Ok(found)
}

pub fn sand(chute: Chute) -> Known<Option<Length>> {
  chute.into()?.depth()
}

pub fn total(lengths: Vec<Length>, times: i64, is_twice: bool, along: AnyLine, share: f64) -> Known<Length> {
  assert!(times >= 0, "{times} is less than none");
  let all = lengths.into_iter().fold(meters(0.0), |one, other| one + other);
  let times = if is_twice { 2 * times } else { times };
  Ok(all * times as f64 + along.length() * share)
}

pub fn for_toddlers(posts: Vec<Post>) -> Known<bool> {
  let all: Vec<_> = posts.into_iter().map(Post::age_group).collect::<Known<_>>()?;
  Ok(all.into_iter().all(|one| one == Some(PostAgeGroup::Toddlers)))
}

pub fn leaning(slide: Slide, beside: Place) -> Known<Vec<Post>> {
  let mut posts: Vec<_> = slide.posts()?.into_iter().collect();
  posts.sort_by(|one, other| {
    let far = |post: &Post| post.place().distance_to(beside).count("m");
    far(one).total_cmp(&far(other))
  });
  Ok(posts)
}

pub fn how_many(posts: Vec<Post>) -> Known<i64> {
  Ok(posts.len() as i64)
}

pub fn rope(lines: Vec<AnyLine>, from_spot: Place) -> Known<AnyLine> {
  // min_by keeps the first tie. Put the longer frame first, then compare
  // its drawn route clockwise from north and outwards from the post.
  let mut routes = Vec::new();
  for line in lines {
    let mut route = Vec::new();
    for p in line.places() {
      route.push((direction_deg(from_spot, p)?, from_spot.distance_to(p)));
    }
    routes.push((-line.length().count("m"), route, line));
  }
  routes.sort_by(|a, b| {
    (a.0, &a.1)
      .partial_cmp(&(b.0, &b.1))
      .expect("finite distances and bearings")
  });
  let mut lines: Vec<_> = routes.into_iter().map(|(_, _, line)| line).collect();
  let mut places = vec![from_spot];
  while !lines.is_empty() {
    let here = places[places.len() - 1];
    let ends = lines
      .iter()
      .enumerate()
      .flat_map(|(at, line)| [(at, line.start()), (at, line.end())]);
    let ends = ends
      .enumerate()
      .map(|(number, (at, end))| (here.distance_to(end).count("m"), number, at));
    let (_, number, at) = ends
      .min_by(|one, other| one.0.total_cmp(&other.0))
      .expect("each line has two ends");
    let line: Vec<_> = lines.remove(at).places().collect();
    let is_turned = number % 2 == 1;
    places.extend(if is_turned {
      line.into_iter().rev().collect()
    } else {
      line
    });
  }
  AnyLine::through(places)
}

pub fn closest(posts: Vec<Post>, places: Vec<Place>) -> Known<Post> {
  let far = |post: &Post| {
    let each = places.iter().map(|place| post.place().distance_to(*place).count("m"));
    each.fold(f64::INFINITY, f64::min)
  };
  let found = posts.into_iter().min_by(|one, other| far(one).total_cmp(&far(other)));
  Ok(found.expect("there is one post at least"))
}

/// Where the closed outline meets itself, once per place in walking order.
///
/// # Errors
/// A side has no length or the outline extends beyond the local plane.
pub fn strip_crossings(left: AnyLine, right: AnyLine) -> Known<Vec<Place>> {
  // Even different longitudes can project to a single point near a pole.
  for side in [left, right] {
    let start = side.start();
    if side.places().skip(1).all(|p| start.distance_to(p) == meters(0.)) {
      return Err(NoVerdict::on(Reason::TooShort, side));
    }
  }
  let back: Vec<_> = right.places().collect();
  let walk = left.places().chain(back.into_iter().rev()).chain([left.start()]);
  own_crossings(AnyLine::through(walk)?)
}
