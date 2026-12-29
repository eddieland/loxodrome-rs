//! Intern questions for one pass over one map. A handle lives for one
//! judgement. Its recipe can be compared with recipes from earlier calls.

use std::time::Duration;

use super::{Number, Quick};
use crate::words::{Takes, word_at};

#[derive(Default)]
pub(super) struct Across {
  seen: Quick<(usize, Vec<u64>), (usize, usize)>,
  lists: Quick<i32, usize>,
  profiles: Quick<i32, usize>,
  places: Quick<i32, usize>,
  views: Quick<i32, usize>,
}

#[derive(Default)]
pub(crate) struct Count {
  pub calls: u64,
  pub repeats: u64,
  pub repeated: Duration,
}

impl Across {
  pub fn begin(&mut self) {
    self.lists.clear();
    self.profiles.clear();
    self.places.clear();
    self.views.clear();
  }

  // Return whether this is the first such question here but not on
  // this map. Count later copies separately in the usual loop analysis.
  pub fn observe(&mut self, call: usize, word: usize, args: &[Number], answer: Number) -> Option<bool> {
    use Number::{Float, Whole};
    let about = word_at(word);
    let name = about.name;
    let mut key = Vec::new();
    match (name, args) {
      ("list_new", _) => {
        if let Whole(list) = answer {
          self.lists.insert(list, 0);
        }
        return None;
      }
      ("list_add", [Whole(list), Float(line)]) => {
        let prefix = self.lists.remove(list)?;
        if !matches!(answer, Whole(n) if n > 0) || !valid(*line as i32) || f64::from(*line as i32) != *line {
          return None;
        }
        let next = self.seen.len() + 1;
        let id = self
          .seen
          .entry((word, vec![prefix as u64, *line as u64]))
          .or_insert((next, call))
          .0;
        self.lists.insert(*list, id);
        return None;
      }
      ("along_open", [Whole(field), Whole(left), Whole(right)]) => {
        key.extend([*field as u64, *self.lists.get(left)? as u64]);
        if *field != 2 {
          key.push(*self.lists.get(right)? as u64);
        }
      }
      ("along_slice" | "along_read" | "along_stat" | "along_walk", [Whole(profile), rest @ ..]) => {
        key.push(*self.profiles.get(profile)? as u64);
        key.extend(rest.iter().map(bits));
      }
      // Searches depend on reach and coverage. A reading obtained from
      // a walk can have an untracked origin.
      ("reading_place" | "precedes" | "rule_input" | "knows_height", _) => return None,
      // These can use a plane chosen by the judgement.
      (
        "place_distance" | "line_nearest" | "length_before" | "line_direction_deg" | "left_of" | "distance_to_thing"
        | "border_distance" | "thing_distance" | "border_nearest" | "crossings" | "own_crossings",
        _,
      ) => return None,
      _ if about.is_question && !name.starts_with("near_") => {
        for (at, arg) in args.iter().enumerate() {
          key.push(match (arg, about.takes.get(at)) {
            (Whole(id), Some(Takes::Thing)) if !valid(*id) => return None,
            (Whole(id), Some(Takes::Place)) => *self.places.get(id)? as u64,
            (Whole(id), _) if at == 0 && name.starts_with("geometry_") && name != "geometry_of" => {
              *self.views.get(id)? as u64
            }
            _ => bits(arg),
          });
        }
      }
      _ => return None,
    }
    let next = self.seen.len() + 1;
    let (id, last) = self.seen.entry((word, key)).or_insert((next, call));
    let repeated = *last != call;
    *last = call;
    if let Whole(handle) = answer
      && (handle >= 0 || (name == "geometry_of" && handle <= -2))
    {
      match name {
        "along_open" | "along_slice" => {
          self.profiles.insert(handle, *id);
        }
        "geometry_of" => {
          self.views.insert(handle, *id);
        }
        _ if about.gives_place => {
          self.places.insert(handle, *id);
        }
        _ => {}
      }
    }
    Some(repeated)
  }
}

fn bits(n: &Number) -> u64 {
  match n {
    Number::Float(n) => n.to_bits(),
    Number::Whole(n) => *n as u64,
  }
}

// Temporary lines can grow even within a judgement.
fn valid(thing: i32) -> bool {
  (0..1 << 30).contains(&thing)
}
