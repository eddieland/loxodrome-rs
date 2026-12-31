//! Which searches of a run ask what another one asked, and which start from
//! the thing that another one starts from.

use std::collections::{BTreeMap, HashMap};

/// Where a search starts.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Spot {
  /// The thing, or the one that the place is on, and −1 for a free place.
  pub thing: i32,
  /// Longitude and latitude on the grid, unless it is around a whole thing.
  pub place: Option<(i64, i64)>,
}

impl Spot {
  /// All places on one thing are one origin, and so is the thing itself. A
  /// free place is one of its own.
  const fn origin(self) -> Self {
    match self.thing {
      0.. => Self { place: None, ..self },
      _ => self,
    }
  }
}

/// Two searches with the same key find the same things, up to the smaller of
/// the two distances.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Key {
  pub word: usize,
  pub spot: Spot,
  /// A bit for each kind.
  pub kinds: u64,
}

/// One search of a run.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Asked {
  /// None if it failed.
  pub key: Option<Key>,
  /// None if there was no such thing or place.
  pub spot: Option<Spot>,
  /// The first thing of the judgement.
  pub judged: i32,
  pub within: f64,
  pub found: u32,
}

/// So many searches of a set are compared with each other.
pub const MOST: usize = 1 << 22;

/// Searches that ask the same, but for the distance.
struct Class {
  farthest: f64,
  /// How often each rule asks, by its place in the set.
  rules: Vec<(u16, u32)>,
}

/// All searches of a set, sorted by what they ask and by their origin.
#[derive(Default)]
pub struct Repeats {
  pub calls: u64,
  /// An earlier search of the same rule asked the same.
  pub within_rule: u64,
  /// Only one of another rule did.
  pub between_rules: u64,
  /// Of both, those with another search for the same judged thing. The rest
  /// would need an answer to be kept from one thing to the next.
  pub same_thing: u64,
  /// Searches that are not alone at their origin, and how many origins those
  /// have.
  pub together: u64,
  pub origins: u64,
  classes: Vec<Class>,
  /// For each rule and search the class, and whether it looks the farthest.
  of: Vec<Vec<Option<(u32, bool)>>>,
  /// For each rule and search the origin, if it is not alone there.
  from: Vec<Vec<Option<u32>>>,
}

impl Repeats {
  /// Bring the searches of all rules, in the order of the set.
  pub fn new(rules: &[Vec<Asked>]) -> Self {
    let mut out = Self::default();
    let mut classes: HashMap<Key, u32> = HashMap::new();
    let mut same: HashMap<(Key, i32), u32> = HashMap::new();
    let mut origins: HashMap<Spot, u64> = HashMap::new();
    for (rule, searches) in rules.iter().enumerate() {
      out.calls += searches.len() as u64;
      for one in searches {
        if let Some(spot) = one.spot {
          *origins.entry(spot.origin()).or_default() += 1;
        }
        let Some(key) = one.key else { continue };
        *same.entry((key, one.judged)).or_default() += 1;
        let at = *classes.entry(key).or_insert_with(|| {
          out.classes.push(Class {
            farthest: f64::NEG_INFINITY,
            rules: Vec::new(),
          });
          out.classes.len() as u32 - 1
        });
        let class = &mut out.classes[at as usize];
        class.farthest = class.farthest.max(one.within);
        // The rules come one after the other.
        match class.rules.last_mut() {
          Some((last, count)) if usize::from(*last) == rule => *count += 1,
          _ => class.rules.push((rule as u16, 1)),
        }
      }
    }
    for class in &out.classes {
      out.within_rule += class.rules.iter().map(|&(_, count)| u64::from(count) - 1).sum::<u64>();
      out.between_rules += class.rules.len() as u64 - 1;
    }
    out.same_thing = same.into_values().map(|count| u64::from(count) - 1).sum();
    origins.retain(|_, count| *count > 1);
    out.together = origins.values().sum();
    out.origins = origins.len() as u64;
    for (number, count) in origins.values_mut().enumerate() {
      *count = number as u64;
    }
    let class = |one: &Asked| {
      let at = classes[&one.key?];
      Some((at, one.within == out.classes[at as usize].farthest))
    };
    let from = |one: &Asked| Some(*origins.get(&one.spot?.origin())? as u32);
    out.of = rules.iter().map(|all| all.iter().map(class).collect()).collect();
    out.from = rules.iter().map(|all| all.iter().map(from).collect()).collect();
    out
  }

  /// How many ask what another one asked.
  pub const fn again(&self) -> u64 {
    self.within_rule + self.between_rules
  }

  /// What those took, in the same unit as `took`, which has a time for each
  /// search of each rule, and the same for each set of rules that ask the same,
  /// with how many those are. In each class one search has to stay that looks
  /// the farthest, and it is the quickest of these.
  pub fn saved(&self, took: &[Vec<u32>]) -> (u64, BTreeMap<Vec<u16>, (u64, u64)>) {
    let mut sums = vec![(0_u64, u64::MAX); self.classes.len()];
    for (of, took) in self.of.iter().zip(took) {
      for (one, &took) in of.iter().zip(took) {
        if let Some((class, is_farthest)) = *one {
          let (sum, kept) = &mut sums[class as usize];
          *sum += u64::from(took);
          if is_farthest {
            *kept = (*kept).min(took.into());
          }
        }
      }
    }
    let mut groups: BTreeMap<Vec<u16>, (u64, u64)> = BTreeMap::new();
    let mut all = 0;
    for (class, (sum, kept)) in self.classes.iter().zip(sums) {
      let again = class.rules.iter().map(|&(_, count)| u64::from(count)).sum::<u64>() - 1;
      if again == 0 {
        continue;
      }
      let saved = sum.saturating_sub(kept);
      all += saved;
      let group = groups.entry(class.rules.iter().map(|one| one.0).collect()).or_default();
      group.0 += again;
      group.1 += saved;
    }
    (all, groups)
  }

  /// What all searches took that are not alone at their origin, and the dearest
  /// from each. One search around the whole thing, for every kind and as far as
  /// any of them, takes at least as long as the dearest.
  pub fn by_origin(&self, took: &[Vec<u32>]) -> (u64, u64) {
    let mut dearest = vec![0_u32; self.origins as usize];
    let mut all = 0;
    for (from, took) in self.from.iter().zip(took) {
      for (origin, &took) in from.iter().zip(took) {
        if let Some(origin) = *origin {
          all += u64::from(took);
          dearest[origin as usize] = dearest[origin as usize].max(took);
        }
      }
    }
    (all, dearest.into_iter().map(u64::from).sum())
  }
}

/// How many things searches find: none, one, two, three or four, up to eight,
/// and so on, each time twice as many.
pub fn spread(found: impl Iterator<Item = u32>) -> Option<Spread> {
  let mut all: Vec<_> = found.collect();
  if all.is_empty() {
    return None;
  }
  all.sort_unstable();
  let at = |share: f64| all[((all.len() - 1) as f64 * share).round() as usize];
  let mut steps = Vec::new();
  let (mut most, mut from) = (0_u64, 0);
  while from < all.len() {
    let to = all.partition_point(|&one| u64::from(one) <= most);
    steps.push((most, to - from));
    from = to;
    most = if most == 0 { 1 } else { most * 2 };
  }
  Some(Spread {
    half: at(0.5),
    tenth: at(0.9),
    most: at(1.0),
    mean: all.iter().map(|&one| f64::from(one)).sum::<f64>() / all.len() as f64,
    steps,
  })
}

/// Of the counts in [`spread`].
#[derive(Debug, Clone, PartialEq)]
pub struct Spread {
  /// Half of the searches find no more than this.
  pub half: u32,
  /// One in ten finds at least this.
  pub tenth: u32,
  pub most: u32,
  pub mean: f64,
  /// Up to so many, and how many searches found that and more than the last.
  pub steps: Vec<(u64, usize)>,
}

#[cfg(test)]
mod tests {
  use super::*;

  fn asked(thing: i32, within: f64) -> Asked {
    let spot = Spot { thing, place: None };
    let key = Key {
      word: 1,
      spot,
      kinds: 2,
    };
    Asked {
      key: Some(key),
      spot: Some(spot),
      judged: thing,
      within,
      found: 0,
    }
  }

  const fn at(thing: i32, north: i64) -> Spot {
    Spot {
      thing,
      place: Some((0, north)),
    }
  }

  #[test]
  fn repeats_count_once_within_a_rule_or_between_two() {
    let rules = [
      vec![asked(1, 2.0), asked(1, 1.0), asked(2, 2.0)],
      vec![asked(1, 3.0)],
      vec![asked(9, 1.0)],
    ];
    let found = Repeats::new(&rules);
    assert_eq!((found.calls, found.within_rule, found.between_rules), (5, 1, 1));
    assert_eq!((found.again(), found.same_thing), (2, 2));
  }

  #[test]
  fn the_farthest_search_stays() {
    // The second rule looks farther, so all of the first one goes.
    let rules = [vec![asked(1, 2.0), asked(1, 1.0)], vec![asked(1, 3.0)]];
    let (all, groups) = Repeats::new(&rules).saved(&[vec![100, 10], vec![70]]);
    assert_eq!(all, 110);
    assert_eq!(groups, BTreeMap::from([(vec![0, 1], (2, 110))]));
    // Of two that look as far the slower one could go.
    let rules = [vec![asked(1, 2.0)], vec![asked(1, 2.0)]];
    assert_eq!(Repeats::new(&rules).saved(&[vec![100], vec![70]]).0, 100);
  }

  #[test]
  fn another_place_kind_or_word_is_another_search() {
    let one = asked(1, 1.0);
    let other = |change: fn(&mut Key)| {
      let mut key = one.key.expect("a key");
      change(&mut key);
      Asked { key: Some(key), ..one }
    };
    let rules = [
      vec![one],
      vec![other(|key| key.word = 5)],
      vec![other(|key| key.kinds = 6)],
      vec![other(|key| key.spot = at(1, 1)), other(|key| key.spot = at(1, 2))],
    ];
    assert_eq!(Repeats::new(&rules).again(), 0);
  }

  #[test]
  fn a_failed_search_counts_as_a_call_and_is_never_the_same() {
    let failed = Asked {
      key: None,
      ..asked(1, 1.0)
    };
    let found = Repeats::new(&[vec![failed], vec![failed]]);
    assert_eq!((found.calls, found.again()), (2, 0));
    assert_eq!(found.saved(&[vec![5], vec![5]]).0, 0);
  }

  #[test]
  fn a_search_from_another_judgement_needs_an_answer_that_is_kept() {
    let later = Asked {
      judged: 7,
      ..asked(1, 1.0)
    };
    let found = Repeats::new(&[vec![asked(1, 1.0), later]]);
    assert_eq!((found.again(), found.same_thing), (1, 0));
  }

  #[test]
  fn one_wide_search_could_serve_all_from_a_thing() {
    // Another word, other kinds, and one that failed, all from the first thing.
    let wide = Key {
      word: 5,
      kinds: 6,
      ..asked(1, 1.0).key.expect("a key")
    };
    let other = Asked {
      key: Some(wide),
      ..asked(1, 9.0)
    };
    let failed = Asked {
      key: None,
      ..asked(1, 1.0)
    };
    let found = Repeats::new(&[vec![asked(1, 2.0), asked(2, 2.0)], vec![other, failed]]);
    assert_eq!((found.again(), found.together, found.origins), (0, 3, 1));
    // The dearest stays, and what starts alone is in neither sum.
    assert_eq!(found.by_origin(&[vec![100, 1000], vec![130, 7]]), (237, 130));
  }

  #[test]
  fn every_corner_of_a_path_is_the_same_origin_and_a_free_place_is_its_own() {
    let from = |spot| Asked {
      key: None,
      spot: Some(spot),
      ..asked(1, 1.0)
    };
    let path = vec![from(at(1, 1)), from(at(1, 2)), from(at(1, 3)), asked(1, 1.0)];
    let free = vec![from(at(-1, 1)), from(at(-1, 2)), from(at(-1, 2))];
    let found = Repeats::new(&[path, free]);
    assert_eq!((found.again(), found.together, found.origins), (0, 6, 2));
    assert_eq!(found.by_origin(&[vec![10, 20, 40, 30], vec![99, 5, 7]]), (112, 47));
  }

  #[test]
  fn a_spread_has_steps_of_twice_as_many() {
    let found = spread([0, 0, 1, 2, 3, 4, 5, 9].into_iter()).expect("some");
    assert_eq!(found.steps, [(0, 2), (1, 1), (2, 1), (4, 2), (8, 1), (16, 1)]);
    assert_eq!((found.half, found.most), (3, 9));
    assert_eq!(spread(std::iter::empty()), None);
  }
}
