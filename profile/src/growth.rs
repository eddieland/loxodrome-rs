//! How the cost of a thing grows with what it has to read.

use serde_json::{Value, json};

use crate::measure::Thing;
use crate::report::round;

/// From so little to so much a growth can be seen: three times double.
const WIDE: f64 = 8.0;
/// So many things make a group count, unless it is among the largest.
const ENOUGH: usize = 3;

/// The best of what could explain it, as "twice as many take so many times as
/// long", or nothing.
pub fn growth(all: &[Thing]) -> Value {
  type By = (&'static str, fn(&Thing) -> u64);
  let by: [By; 3] = [
    ("positions read", |one| one.asked.positions),
    ("things read", |one| u64::from(one.asked.things)),
    ("own positions", |one| one.size),
  ];
  let found = by.iter().filter_map(|(name, of)| {
    let points = all.iter().map(|one| (of(one) as f64, one.time.as_secs_f64() * 1e6));
    let (groups, twice, fits) = fit(points.collect())?;
    Some((
      fits,
      json!({ "with": name, "twice": round(twice), "fits": round(fits), "groups": groups }),
    ))
  });
  // The first one, unless another explains clearly more.
  let best = found.reduce(|one, other| if other.0 > one.0 + 0.02 { other } else { one });
  best.map_or(Value::Null, |one| one.1)
}

/// What twice as many take, if that is far more than twice as much and clearly
/// so. Each point is how many a thing has, and what it takes.
pub fn steep(points: Vec<(f64, f64)>) -> Option<f64> {
  let (_, twice, fits) = fit(points)?;
  is_steep(twice, fits).then_some(twice)
}

/// Whether a thing of twice the size takes far more than twice as much.
pub fn is_steep(twice: f64, fits: f64) -> bool {
  twice >= 3.0 && fits >= 0.8
}

/// Groups by doubling, how many times as long twice as many take where there
/// are many, and how well that fits, up to 1.
fn fit(mut points: Vec<(f64, f64)>) -> Option<(Vec<Value>, f64, f64)> {
  points.retain(|one| one.0 > 0.0);
  points.sort_by(|one, other| one.0.total_cmp(&other.0));
  let mut groups: Vec<(f64, f64, usize)> = Vec::new();
  let mut rest = points.as_slice();
  while let Some(&(first, _)) = rest.first() {
    // Always at 1, 2, 4 and so on.
    let end = 2_f64.powf(first.log2().floor() + 1.0);
    let (group, next) = rest.split_at(rest.partition_point(|one| one.0 < end));
    rest = next;
    let half = |of: fn(&(f64, f64)) -> f64| {
      let mut all: Vec<_> = group.iter().map(of).collect();
      all.sort_by(f64::total_cmp);
      all[all.len() / 2]
    };
    groups.push((half(|one| one.0), half(|one| one.1), group.len()));
  }
  let told = groups
    .iter()
    .map(|(many, us, count)| json!({ "many": many, "us": round(*us), "things": count }));
  let told = told.collect();
  // Where there is little to read, whatever is always done is most of it. So
  // only the largest groups count, and at least three.
  let last = groups.len().saturating_sub(3);
  let sound = |at: usize, group: &(f64, f64, usize)| group.2 >= ENOUGH || at >= last;
  let sound: Vec<_> = groups
    .iter()
    .enumerate()
    .filter(|(at, group)| sound(*at, group))
    .map(|(_, one)| *one)
    .collect();
  let large = &sound[sound.len().saturating_sub(4)..];
  if large.len() < 3 || large[large.len() - 1].0 < WIDE * sound[0].0 {
    return None;
  }
  let count = large.len() as f64;
  let logs: Vec<_> = large.iter().map(|one| (one.0.log2(), one.1.max(1e-3).log2())).collect();
  let mean = logs
    .iter()
    .fold((0.0, 0.0), |sum, one| (sum.0 + one.0 / count, sum.1 + one.1 / count));
  let sum = |of: &dyn Fn(f64, f64) -> f64| logs.iter().map(|one| of(one.0 - mean.0, one.1 - mean.1)).sum::<f64>();
  let (across, both, up) = (sum(&|x, _| x * x), sum(&|x, y| x * y), sum(&|_, y| y * y));
  if across <= 0.0 || up <= 0.0 {
    return None;
  }
  Some((told, (both / across).exp2(), both * both / (across * up)))
}

#[cfg(test)]
mod tests {
  use super::*;

  fn twice(cost: fn(f64) -> f64) -> f64 {
    let points = (1..400).map(|many| (f64::from(many), cost(f64::from(many))));
    fit(points.collect()).unwrap().1
  }

  #[test]
  fn it_sees_what_twice_as_many_take() {
    assert!((1.9..2.1).contains(&twice(|many| 0.5 * many)));
    assert!((3.6..4.1).contains(&twice(|many| 20.0 + 0.1 * many * many)));
    assert!(twice(|many| 30.0 + 0.001 * many) < 1.1);
  }

  #[test]
  fn too_little_says_nothing() {
    assert!(fit((10..14).map(|many| (f64::from(many), 1.0)).collect()).is_none());
    assert!(fit(vec![]).is_none());
  }
}
