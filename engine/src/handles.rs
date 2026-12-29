//! Thread-local numbers for live maps, rules and measurement modules.
//!
//! Keep numbers increasing so that old handles stay invalid. A watch may
//! open thousands of examples while keeping one map selected between saves.
//! Store just the live entries in number order. Moving a later entry when
//! one closes moves a pointer, even for a large rule.

pub(crate) struct Handles<T> {
  next: u32,
  live: Vec<(i32, Box<T>)>,
}

impl<T> Default for Handles<T> {
  fn default() -> Self {
    Self {
      next: 0,
      live: Vec::new(),
    }
  }
}

impl<T> Handles<T> {
  pub(crate) fn insert(&mut self, value: T) -> Result<i32, String> {
    let number = i32::try_from(self.next).map_err(|_| "no more handles on this thread")?;
    self.next += 1;
    self.live.push((number, Box::new(value)));
    Ok(number)
  }

  fn index(&self, number: i32) -> Option<usize> {
    self.live.binary_search_by_key(&number, |entry| entry.0).ok()
  }

  pub(crate) fn get(&self, number: i32) -> Option<&T> {
    Some(&self.live[self.index(number)?].1)
  }

  pub(crate) fn get_mut(&mut self, number: i32) -> Option<&mut T> {
    let index = self.index(number)?;
    Some(&mut self.live[index].1)
  }

  pub(crate) fn pair(&mut self, a: i32, b: i32) -> Option<(&mut T, &mut T)> {
    let indices = [self.index(a)?, self.index(b)?];
    let [first, second] = self.live.get_disjoint_mut(indices).ok()?;
    Some((&mut first.1, &mut second.1))
  }

  pub(crate) fn remove(&mut self, number: i32) {
    if let Some(index) = self.index(number) {
      self.live.remove(index);
    }
  }

  #[cfg(test)]
  pub(crate) fn len(&self) -> usize {
    self.live.len()
  }
}

#[test]
fn closing_a_middle_handle_preserves_both_neighbours() {
  let mut handles = Handles::default();
  let first = handles.insert(1).unwrap();
  let second = handles.insert(2).unwrap();
  let third = handles.insert(3).unwrap();
  handles.remove(second);
  handles.remove(second);
  assert!(handles.pair(second, third).is_none());
  assert!(handles.pair(first, first).is_none());
  let (a, b) = handles.pair(third, first).unwrap();
  std::mem::swap(a, b);
  assert_eq!(handles.get(first), Some(&3));
  assert_eq!(handles.get(third), Some(&1));
  handles.next = i32::MAX as u32;
  assert_eq!(handles.insert(4), Ok(i32::MAX));
  assert!(handles.insert(5).is_err());
  assert_eq!(handles.len(), 3);
}
