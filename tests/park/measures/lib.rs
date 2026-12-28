#![doc = include_str!("docs/overview.md")]
#![deny(missing_docs, rustdoc::broken_intra_doc_links)]
#![deny(rustdoc::private_intra_doc_links, rustdoc::invalid_codeblock_attributes)]
use loxodrome_rules::{AnyLine, Known, Length, Line, NoVerdict, Place, Point, Reason, meters};

use crate::kinds::{Chute, Post, PostAgeGroup, Slide, direction_deg, own_crossings};
#[allow(missing_docs, reason = "The schema compiler generates these types in OUT_DIR.")]
pub mod kinds {
  //! Park row handles expire at the end of the judgement.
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
#[doc = include_str!("docs/drops.md")]
pub fn drops(line: Chute) -> Known<Vec<Length>> {
  let heights: Vec<Length> = line
    .places()
    .map(|p| line.geometry().height_at(p))
    .collect::<Known<_>>()?;
  Ok(heights.windows(2).map(|two| two[0] - two[1]).collect())
}
#[doc = include_str!("docs/steepest.md")]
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
#[doc = include_str!("docs/sand.md")]
pub fn sand(chute: Chute) -> Known<Option<Length>> {
  chute.into()?.depth()
}
#[doc = include_str!("docs/total.md")]
pub fn total(lengths: Vec<Length>, times: i64, is_twice: bool, along: AnyLine, share: f64) -> Known<Length> {
  assert!(times >= 0, "{times} is less than none");
  let all = lengths.into_iter().fold(meters(0.0), |one, other| one + other);
  let times = if is_twice { 2 * times } else { times };
  Ok(all * times as f64 + along.length() * share)
}
#[doc = include_str!("docs/for_toddlers.md")]
pub fn for_toddlers(posts: Vec<Post>) -> Known<bool> {
  let all: Vec<_> = posts.into_iter().map(Post::age_group).collect::<Known<_>>()?;
  Ok(all.into_iter().all(|one| one == Some(PostAgeGroup::Toddlers)))
}
#[doc = include_str!("docs/leaning.md")]
pub fn leaning(slide: Slide, beside: Place) -> Known<Vec<Post>> {
  let mut posts: Vec<_> = slide.posts()?.into_iter().collect();
  posts.sort_by(|one, other| {
    let far = |post: &Post| post.place().distance_to(beside).count("m");
    far(one).total_cmp(&far(other))
  });
  Ok(posts)
}
#[doc = include_str!("docs/how_many.md")]
pub fn how_many(posts: Vec<Post>) -> Known<i64> {
  Ok(posts.len() as i64)
}
#[doc = include_str!("docs/rope.md")]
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
#[doc = include_str!("docs/closest.md")]
pub fn closest(posts: Vec<Post>, places: Vec<Place>) -> Known<Post> {
  let far = |post: &Post| {
    let each = places.iter().map(|place| post.place().distance_to(*place).count("m"));
    each.fold(f64::INFINITY, f64::min)
  };
  let found = posts.into_iter().min_by(|one, other| far(one).total_cmp(&far(other)));
  Ok(found.expect("there is one post at least"))
}

/// Walk the left side forward and the right side backward. Join the ends
/// and close at the left start. Return each self-intersection once in
/// walking order. Closure alone does not count.
///
/// # Errors
/// `TooShort` if all vertices of either side measure zero from its
/// start, even at different longitudes near a pole. [`AnyLine::through`](../loxodrome_rules/struct.AnyLine.html#method.through)
/// also rejects points over 20 km by chord from the left start.
///
/// # Panics
/// The host must own both lines for this judgement. Native reads panic.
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
