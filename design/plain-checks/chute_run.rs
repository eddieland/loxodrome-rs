//! A sketch with stand-in types. In Rust `<=` can only give a `bool`, so it has the words only.
#![allow(dead_code)]

mod words {
  use std::marker::PhantomData;

  #[derive(Clone, Copy, PartialEq, PartialOrd)]
  pub struct Length(f64);
  #[derive(Clone, Copy)]
  pub struct Place;
  #[derive(Clone, Copy)]
  pub struct Chute;
  pub struct Comparison;
  pub struct NoVerdict;
  pub enum Verdict {
    Checked,
    Skipped,
  }
  /// `Ok` says that the rule came to an answer, also for a finding or a skip. `Err` is a gap.
  pub type Judged = Result<Verdict, NoVerdict>;

  /// A limit that has not said yet how it compares.
  pub struct Open<K>(&'static str, Length, PhantomData<K>);
  #[derive(Clone, Copy)]
  pub struct AtMost;
  #[derive(Clone, Copy)]
  pub struct AtLeast;
  #[derive(Clone, Copy)]
  pub struct Limit<K>(&'static str, Length, PhantomData<K>);
  #[derive(Clone, Copy)]
  pub struct Setting(&'static str, Length);

  pub const fn mm(count: f64) -> Length {
    Length(count)
  }

  impl Length {
    pub fn count(self, _unit: &str) -> f64 {
      self.0
    }
  }

  impl Chute {
    pub fn length(self) -> Length {
      mm(1000.0)
    }
    pub fn start(self) -> Place {
      Place
    }
    pub fn end(self) -> Place {
      Place
    }
  }

  impl AtMost {
    pub const fn new(name: &'static str, value: Length) -> Open<AtMost> {
      Open(name, value, PhantomData)
    }
  }

  impl<K: Copy> Open<K> {
    pub const fn exact(self) -> Limit<K> {
      Limit(self.0, self.1, PhantomData)
    }
    pub const fn round_to(self, _step: Length) -> Limit<K> {
      Limit(self.0, self.1, PhantomData)
    }
  }

  impl<K: Copy> Limit<K> {
    pub const fn range(self, _low: Length, _high: Length) -> Self {
      self
    }
    pub const fn why(self, _why: &str) -> Self {
      self
    }
  }

  impl Setting {
    pub const fn new(name: &'static str, value: Length) -> Self {
      Setting(name, value)
    }
    pub const fn range(self, _low: Length, _high: Length) -> Self {
      self
    }
    pub const fn why(self, _why: &str) -> Self {
      self
    }
    pub fn get(self) -> Length {
      self.1
    }
  }

  pub fn height_at(_line: Chute, _place: Place) -> Result<Length, NoVerdict> {
    Ok(mm(0.0))
  }
  pub fn at_most(_reading: Length, _limit: Limit<AtMost>) -> Comparison {
    Comparison
  }
  pub fn at_least(_reading: Length, _limit: Limit<AtLeast>) -> Comparison {
    Comparison
  }
  pub fn check<const N: usize>(_comparisons: [Comparison; N]) -> Judged {
    Ok(Verdict::Checked)
  }
  pub fn skip(_why: &str) -> Judged {
    Ok(Verdict::Skipped)
  }
}

use words::*;

// Rust has no default values, so the numbers stand in constants, each with its name for profiles and reports.
pub const MAX_START: Limit<AtMost> = AtMost::new("max_start_mm", mm(2000.0))
  .round_to(mm(1.0))
  .range(mm(1500.0), mm(2500.0))
  .why("Height of the platform");
pub const MAX_END: Limit<AtMost> = AtMost::new("max_end_mm", mm(300.0))
  .round_to(mm(1.0))
  .range(mm(100.0), mm(500.0))
  .why("One step down");
pub const MIN_RUN: Setting = Setting::new("min_run_mm", mm(1000.0))
  .range(mm(500.0), mm(1500.0))
  .why("Exclude short steps");

/// Both ends of a ride must be low enough.
pub fn judge(chute: Chute) -> Judged {
  let ride = chute.length();
  if mm(ride.count("mm").round()) < MIN_RUN.get() {
    return skip("short ride");
  }
  let end = height_at(chute, chute.end())?;
  let start = height_at(chute, chute.start())?;
  check([at_most(start, MAX_START), at_most(end, MAX_END)])
}

// Each of these must be an error.
#[cfg(wrong = "sign")]
pub fn sign(reading: Length) -> bool {
  reading <= MAX_END
}
#[cfg(wrong = "word")]
pub fn word(reading: Length) -> Comparison {
  at_least(reading, MAX_END)
}
#[cfg(wrong = "rounding")]
pub const UNSAID: Limit<AtMost> = AtMost::new("max_end_mm", mm(300.0));
