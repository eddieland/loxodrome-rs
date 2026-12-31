//! Which searches one search could serve, from the code of the rules alone.

use std::collections::BTreeMap;

use super::trace::From;

/// How sure it is that a judgement comes to a search.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum When {
  Always,
  Branch,
  /// Through a table of functions, so perhaps never.
  Possible,
}

impl When {
  pub fn read(text: &str) -> Self {
    match text {
      "always" => Self::Always,
      "branch" => Self::Branch,
      _ => Self::Possible,
    }
  }

  pub const fn name(self) -> &'static str {
    match self {
      Self::Always => "always",
      Self::Branch => "in a branch",
      Self::Possible => "unknown",
    }
  }
}

/// A search that stands in the code of a rule. Nothing where the code does not
/// make it clear.
#[derive(Debug, Clone, PartialEq)]
pub struct Search {
  /// Which rule of the set, from 0.
  pub rule: usize,
  pub word: &'static str,
  /// What the rule judges.
  pub subject: String,
  /// The link to the other end, if it judges links.
  pub link: Option<String>,
  pub from: Option<From>,
  pub kinds: Option<String>,
  /// In micrometers.
  pub within: Option<f64>,
  pub when: When,
}

/// Places in the list of searches that the farthest of them could serve: the
/// same word from the same origin for the same kinds, and no farther. A search
/// of which one of these is unknown is in no group.
pub fn groups(all: &[Search]) -> Vec<Vec<usize>> {
  let mut same: BTreeMap<_, Vec<usize>> = BTreeMap::new();
  for (at, one) in all.iter().enumerate() {
    let (Some(from), Some(kinds), Some(_)) = (one.from, &one.kinds, one.within) else {
      continue;
    };
    // The other end is another thing for another link.
    let link = match from {
      From::Thing(0) | From::Place(0, _) => None,
      _ => one.link.as_deref(),
    };
    let key = (one.word, one.subject.as_str(), link, from, kinds.as_str());
    same.entry(key).or_default().push(at);
  }
  let mut found: Vec<_> = same.into_values().filter(|group| group.len() > 1).collect();
  found.sort_unstable();
  found
}

#[cfg(test)]
mod tests {
  use super::*;

  fn search(rule: usize, within: f64) -> Search {
    Search {
      rule,
      word: "near_thing",
      subject: "swing".into(),
      link: None,
      from: Some(From::Thing(0)),
      kinds: Some("tree".into()),
      within: Some(within),
      when: When::Always,
    }
  }

  #[test]
  fn a_smaller_reach_joins_a_larger_one() {
    assert_eq!(groups(&[search(0, 2e6), search(1, 2.1e6), search(1, 1e6)]), [[0, 1, 2]]);
  }

  #[test]
  fn another_origin_kind_subject_or_word_stays_apart() {
    let place = Search {
      from: Some(From::Place(0, 0)),
      ..search(1, 1.0)
    };
    let end = Search {
      from: Some(From::Place(0, 1)),
      ..search(1, 1.0)
    };
    let kinds = Search {
      kinds: Some("bench".into()),
      ..search(1, 1.0)
    };
    let subject = Search {
      subject: "bench".into(),
      ..search(1, 1.0)
    };
    let word = Search {
      word: "near_thing_drawn",
      ..search(1, 1.0)
    };
    assert!(groups(&[search(0, 1.0), place, end, kinds, subject, word]).is_empty());
  }

  #[test]
  fn the_other_end_is_the_same_only_by_the_same_link() {
    let by = |rule, link: &str, end| Search {
      link: Some(link.into()),
      from: Some(From::Thing(end)),
      ..search(rule, 1.0)
    };
    let all = [
      by(0, "hangs_on", 1),
      by(1, "beside", 1),
      by(2, "hangs_on", 1),
      by(3, "beside", 0),
      search(4, 9.0),
    ];
    assert_eq!(groups(&all), [[0, 2], [3, 4]]);
  }

  #[test]
  fn what_is_unknown_is_never_guessed() {
    let from = Search {
      from: None,
      ..search(1, 1.0)
    };
    let kinds = Search {
      kinds: None,
      ..search(2, 1.0)
    };
    let within = Search {
      within: None,
      ..search(3, 1.0)
    };
    assert!(
      groups(&[
        search(0, 1.0),
        from.clone(),
        from,
        kinds.clone(),
        kinds,
        within.clone(),
        within
      ])
      .is_empty()
    );
  }
}
