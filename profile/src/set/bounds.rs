//! How much time one change could take away, from times that all have their
//! noise. Each ceiling holds for the change that its line names and no other.
//!
//! A ceiling is the time of the work that this change could make unnecessary,
//! plus twice the noise of that time. It leaves out whatever the change would
//! cost. Where the time is not above the noise there is no number.

/// A time and how far it can be off, in milliseconds.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Time {
  pub ms: f64,
  pub noise: f64,
}

impl Time {
  pub const fn new(ms: f64, noise: f64) -> Self {
    Self { ms, noise }
  }

  /// The median of some runs, and the median distance from it.
  pub fn of(mut runs: Vec<f64>) -> Self {
    let ms = median(&mut runs);
    let mut off: Vec<_> = runs.iter().map(|one| (one - ms).abs()).collect();
    Self {
      ms,
      noise: median(&mut off),
    }
  }

  /// Times that have nothing to do with each other are off in both directions.
  pub fn plus(self, other: Self) -> Self {
    Self {
      ms: self.ms + other.ms,
      noise: self.noise.hypot(other.noise),
    }
  }

  pub fn minus(self, other: Self) -> Self {
    Self {
      ms: self.ms - other.ms,
      noise: self.noise.hypot(other.noise),
    }
  }

  pub fn times(self, count: f64) -> Self {
    Self {
      ms: self.ms * count,
      noise: self.noise * count,
    }
  }

  /// Whether it is more than what the clock makes up by itself.
  pub fn is_clear(self) -> bool {
    self.ms > 2.0 * self.noise
  }

  pub fn sum(all: impl IntoIterator<Item = Self>) -> Self {
    all.into_iter().fold(Self::default(), Self::plus)
  }
}

/// Changes the order.
pub fn median(all: &mut [f64]) -> f64 {
  if all.is_empty() {
    return 0.0;
  }
  all.sort_unstable_by(f64::total_cmp);
  (all[(all.len() - 1) / 2] + all[all.len() / 2]) / 2.0
}

/// Why there is no number.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Unsure {
  /// The runs of the whole set differ too much from each other.
  Restless,
  /// The time is not above the noise.
  Small,
  /// The clock takes too much of many short calls.
  Clock,
  /// There was more to remember than there is room for.
  Full,
}

impl Unsure {
  pub const fn why(self) -> &'static str {
    match self {
      Self::Restless => "the runs differ too much",
      Self::Small => "it is within the noise",
      Self::Clock => "the clock around each call costs too much here to split the time",
      Self::Full => "there were too many searches to compare",
    }
  }
}

/// Runs that differ by more than this say nothing about parts of them.
const RESTLESS: f64 = 0.1;

/// Milliseconds that the change cannot save more than. `count` is how much work
/// there is to save, and without any it is zero. `uneven` is how far the runs
/// of the whole set differ, as a share. Then even the counts are of no use,
/// since what they stand beside is not known.
pub fn ceiling(work: Time, count: u64, uneven: f64) -> Result<f64, Unsure> {
  if uneven > RESTLESS {
    Err(Unsure::Restless)
  } else if count == 0 {
    Ok(0.0)
  } else if !work.is_clear() {
    Err(Unsure::Small)
  } else {
    Ok(work.ms + 2.0 * work.noise)
  }
}

/// The same for what is left when all timed parts are taken off. `over` is how
/// far those parts exceed the clean time, as a share.
pub fn ceiling_of_rest(work: Time, count: u64, uneven: f64, over: f64) -> Result<f64, Unsure> {
  match ceiling(work, count, uneven) {
    Ok(_) if over > RESTLESS => Err(Unsure::Clock),
    Err(Unsure::Small) if over > 0.0 => Err(Unsure::Clock),
    said => said,
  }
}

/// Where the time of one rule goes. The parts do not overlap.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Split {
  pub start: Time,
  pub search: Time,
  pub measure: Time,
  pub read: Time,
  /// Lists, names and answers that are handed over.
  pub hand: Time,
  pub crossing: Time,
  /// Between two judgements: what is next, its limit, and what broke it.
  pub around: Time,
  /// Choosing what to judge, and the answer of the whole rule.
  pub report: Time,
  /// What is left of the clean time.
  pub own: Time,
}

impl Split {
  /// The parts by name, in the order in which they are shown.
  pub const fn parts(&self) -> [(&'static str, Time); 9] {
    [
      ("search", self.search),
      ("measure", self.measure),
      ("read", self.read),
      ("own", self.own),
      ("crossing", self.crossing),
      ("hand", self.hand),
      ("around", self.around),
      ("start", self.start),
      ("report", self.report),
    ]
  }

  /// Nobody can time the rule's own code from the outside, so it gets what the
  /// other parts leave of the clean time.
  pub fn with_own(mut self, clean: Time) -> Self {
    self.own = Time::default();
    let known = Time::sum(self.parts().map(|(_, time)| time));
    self.own = clean.minus(known);
    self
  }

  /// Judging many things in one call leaves each search, each measurement and
  /// each value that is read as it is, and one start and one answer. All the
  /// rest is there once for each thing. Where the parts add up to more than
  /// the clean time, that is an error to allow for, and no time to take off.
  pub fn batched(&self) -> Time {
    let own = Time::new(self.own.ms.max(0.0), self.own.noise + (-self.own.ms).max(0.0));
    Time::sum([own, self.crossing, self.hand, self.around])
  }

  pub fn plus(&self, other: &Self) -> Self {
    Self {
      start: self.start.plus(other.start),
      search: self.search.plus(other.search),
      measure: self.measure.plus(other.measure),
      read: self.read.plus(other.read),
      hand: self.hand.plus(other.hand),
      crossing: self.crossing.plus(other.crossing),
      around: self.around.plus(other.around),
      report: self.report.plus(other.report),
      own: self.own.plus(other.own),
    }
  }
}

/// One module still has to start, and takes at least as long as the quickest.
/// Every rule brings what one start of it takes and how often it started.
pub fn fewer_starts(all: &[(Time, u64)]) -> (Time, u64) {
  let count: u64 = all.iter().map(|one| one.1).sum();
  let quickest = all
    .iter()
    .map(|one| one.0)
    .min_by(|one, other| one.ms.total_cmp(&other.ms));
  let Some(quickest) = quickest else {
    return (Time::default(), 0);
  };
  let sum = Time::sum(all.iter().map(|&(time, starts)| time.times(starts as f64)));
  (Time::new(sum.ms - quickest.ms, sum.noise), count.saturating_sub(1))
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn a_median_and_its_noise_ignore_one_slow_run() {
    assert_eq!(Time::of(vec![10.0, 12.0, 11.0, 90.0, 10.5]), Time::new(11.0, 1.0));
    assert_eq!(Time::of(vec![]), Time::default());
  }

  #[test]
  fn a_ceiling_lies_above_the_work_by_its_noise() {
    assert_eq!(ceiling(Time::new(80.0, 5.0), 100, 0.05), Ok(90.0));
  }

  #[test]
  fn nothing_to_save_is_zero_and_known() {
    assert_eq!(ceiling(Time::new(3.0, 9.0), 0, 0.05), Ok(0.0));
    // But never where the runs differ too much.
    assert_eq!(ceiling(Time::new(3.0, 9.0), 0, 0.9), Err(Unsure::Restless));
  }

  #[test]
  fn many_short_calls_are_the_fault_of_the_clock_and_not_of_the_runs() {
    let (clear, small) = (Time::new(80.0, 5.0), Time::new(3.0, 2.0));
    assert_eq!(ceiling_of_rest(clear, 7, 0.05, 0.4), Err(Unsure::Clock));
    assert_eq!(ceiling_of_rest(small, 7, 0.05, 0.04), Err(Unsure::Clock));
    assert_eq!(ceiling_of_rest(small, 7, 0.05, 0.0), Err(Unsure::Small));
    assert_eq!(ceiling_of_rest(clear, 7, 0.3, 0.4), Err(Unsure::Restless));
    assert_eq!(ceiling_of_rest(clear, 7, 0.05, 0.04), Ok(90.0));
  }

  #[test]
  fn a_clock_that_cannot_tell_gives_no_number() {
    assert_eq!(ceiling(Time::new(3.0, 2.0), 7, 0.05), Err(Unsure::Small));
    assert_eq!(ceiling(Time::new(-1.0, 0.0), 7, 0.05), Err(Unsure::Small));
    assert_eq!(ceiling(Time::new(80.0, 5.0), 7, 0.3), Err(Unsure::Restless));
  }

  fn split() -> Split {
    let part = |ms| Time::new(ms, 0.0);
    Split {
      start: part(1.0),
      search: part(30.0),
      measure: part(10.0),
      read: part(4.0),
      hand: part(3.0),
      crossing: part(5.0),
      around: part(6.0),
      report: part(2.0),
      own: part(0.0),
    }
    .with_own(part(100.0))
  }

  #[test]
  fn the_parts_make_up_the_clean_time() {
    let split = split();
    assert_eq!(split.own.ms, 39.0);
    assert_eq!(Time::sum(split.parts().map(|(_, time)| time)).ms, 100.0);
    assert_eq!(split.plus(&split).own.ms, 78.0);
  }

  #[test]
  fn batching_never_counts_a_search_a_measurement_or_a_start() {
    let split = split();
    assert_eq!(split.batched().ms, 39.0 + 5.0 + 3.0 + 6.0);
    let mut busier = split;
    busier.search.ms += 50.0;
    busier.measure.ms += 50.0;
    busier.read.ms += 50.0;
    busier.start.ms += 50.0;
    assert_eq!(busier.batched(), split.batched());
  }

  #[test]
  fn one_start_stays_and_a_new_start_after_a_gap_counts() {
    let (time, count) = fewer_starts(&[
      (Time::new(2.0, 0.0), 1),
      (Time::new(1.0, 0.0), 3),
      (Time::new(4.0, 0.0), 1),
    ]);
    assert_eq!((time.ms, count), (8.0, 4));
    assert_eq!(fewer_starts(&[(Time::new(2.0, 0.0), 1)]).1, 0);
    assert_eq!(fewer_starts(&[]), (Time::default(), 0));
  }
}
