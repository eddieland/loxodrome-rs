//! Append-only string interning. Ids often outnumber all other strings
//! by millions. Store their bytes together without an allocation per id.

use std::hash::{BuildHasher, RandomState};

/// Texts or ids, each once. The assigned number remains stable across growth.
#[derive(Clone, Debug, Default)]
pub struct Names {
  text: String,
  ends: Vec<usize>,
  hash: RandomState,
  slots: Vec<Entry>,
}

// No deletions. A vacant slot ends a search. Save part of the hash to
// avoid reading a random string on every collision or during growth.
#[derive(Clone, Copy, Debug)]
struct Entry {
  hash: u32,
  number: u32,
}

const FREE: u32 = u32::MAX;

impl Names {
  #[doc = include_str!("docs/names-number.md")]
  pub fn number(&mut self, name: &str) -> u32 {
    if self.count() >= self.slots.len() * 3 / 4 {
      let n = (self.slots.len() * 2).max(16);
      let mut larger = vec![Entry { hash: 0, number: FREE }; n];
      for &entry in &self.slots {
        if entry.number != FREE {
          let mut i = entry.hash as usize & (n - 1);
          while larger[i].number != FREE {
            i = (i + 1) & (n - 1);
          }
          larger[i] = entry;
        }
      }
      self.slots = larger;
    }
    let hash = self.hash.hash_one(name) as u32;
    let slot = self.slot(hash, name);
    let known = self.slots[slot].number;
    if known != FREE {
      return known;
    }
    let number = self.count() as u32;
    self.text.push_str(name);
    self.ends.push(self.text.len());
    self.slots[slot] = Entry { hash, number };
    number
  }

  fn slot(&self, hash: u32, name: &str) -> usize {
    let mask = self.slots.len() - 1;
    let mut i = hash as usize & mask;
    loop {
      let entry = self.slots[i];
      if entry.number == FREE || (entry.hash == hash && self.name(entry.number) == name) {
        return i;
      }
      i = (i + 1) & mask;
    }
  }

  /// Distinct strings so far. Reading this does no scan.
  pub fn count(&self) -> usize {
    self.ends.len()
  }

  /// Look up exact bytes without inserting. Unseen text gives `None`.
  pub fn find(&self, name: &str) -> Option<u32> {
    if self.slots.is_empty() {
      return None;
    }
    let hash = self.hash.hash_one(name) as u32;
    let number = self.slots[self.slot(hash, name)].number;
    (number != FREE).then_some(number)
  }

  /// An unknown index and an interned empty string both yield `""`.
  pub fn name(&self, number: u32) -> &str {
    self.get(number).unwrap_or_default()
  }

  pub(crate) fn get(&self, number: u32) -> Option<&str> {
    let i = number as usize;
    let end = *self.ends.get(i)?;
    let start = if i == 0 { 0 } else { self.ends[i - 1] };
    Some(&self.text[start..end])
  }
}

#[test]
fn names_stay_in_order_and_equal_hashes_still_compare_text() {
  let mut names = Names::default();
  assert_eq!(names.find(""), None);
  assert_eq!(names.number(""), 0);
  for i in 1..5000 {
    assert_eq!(names.number(&format!("雪{i}")), i);
  }
  for i in (1..5000).rev() {
    let name = format!("雪{i}");
    assert_eq!(names.find(&name), Some(i));
    assert_eq!(names.number(&name), i);
    assert_eq!(names.name(i), name);
  }
  assert_eq!(names.get(0), Some(""));
  assert_eq!(names.get(u32::MAX), None);
  let occupied = names.slots.iter().find(|e| e.number != FREE).unwrap();
  assert_eq!(names.slots[names.slot(occupied.hash, "different")].number, FREE);
}
