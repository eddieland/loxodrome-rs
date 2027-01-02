//! Intern questions for one pass over one map. A handle lives for one
//! judgement. Its recipe can be compared with recipes from earlier calls.

use std::time::Duration;

use super::{Number, Quick, bounded};
use crate::words::{Takes, word_at};

#[derive(Default)]
pub(super) struct Across {
  pub limited: bool,
  seen: Quick<(usize, Vec<u64>), (usize, usize)>,
  lists: Quick<i32, usize>,
  profiles: Quick<i32, usize>,
  places: Quick<i32, usize>,
  views: Quick<i32, usize>,
}

#[derive(Default)]
pub(super) struct Question {
  pub id: Option<usize>,
  pub repeat: bool,
}

#[derive(Default)]
pub(crate) struct Count {
  pub untracked: u64,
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

  // Only the first occurrence here can repeat an earlier judgement.
  // When a recipe does not fit, count the call without guessing equality.
  pub fn observe(&mut self, call: usize, word: usize, args: &[Number], answer: Number) -> Option<Question> {
    use Number::{Float, Whole};
    let about = word_at(word);
    let name = about.name;
    let mut key = Vec::new();
    // A handle may be missing because its input was beyond the limit.
    let unknown = self.limited.then(Question::default);
    match (name, args) {
      ("list_new", _) => {
        if let Whole(list) = answer {
          bounded(&mut self.lists, list, 0, &mut self.limited);
        }
        return None;
      }
      ("list_add", [Whole(list), Float(line)]) => {
        let prefix = self.lists.remove(list)?;
        if !matches!(answer, Whole(n) if n > 0) || !valid(*line as i32) || f64::from(*line as i32) != *line {
          return None;
        }
        if let Some(id) = self.intern(call, word, vec![prefix as u64, *line as u64]).id {
          self.lists.insert(*list, id);
        }
        return None;
      }
      ("along_open", [Whole(field), Whole(left), Whole(right)]) => {
        let Some(&a) = self.lists.get(left) else { return unknown };
        key.extend([*field as u64, a as u64]);
        if *field != 2 {
          let Some(&b) = self.lists.get(right) else {
            return unknown;
          };
          key.push(b as u64);
        }
      }
      ("along_change" | "along_slice" | "along_read" | "along_stat" | "along_walk", [Whole(profile), rest @ ..]) => {
        let Some(&id) = self.profiles.get(profile) else {
          return unknown;
        };
        key.push(id as u64);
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
            (Whole(id), Some(Takes::Place)) => {
              let Some(&place) = self.places.get(id) else {
                return unknown;
              };
              place as u64
            }
            (Whole(id), _) if at == 0 && name.starts_with("geometry_") && name != "geometry_of" => {
              let Some(&view) = self.views.get(id) else {
                return unknown;
              };
              view as u64
            }
            _ => bits(arg),
          });
        }
      }
      _ => return None,
    }
    let question = self.intern(call, word, key);
    if let (Some(id), Whole(handle)) = (question.id, answer)
      && (handle >= 0 || (name == "geometry_of" && handle <= -2))
    {
      match name {
        "along_open" | "along_change" | "along_slice" => {
          bounded(&mut self.profiles, handle, id, &mut self.limited);
        }
        "geometry_of" => {
          bounded(&mut self.views, handle, id, &mut self.limited);
        }
        _ if about.gives_place => {
          bounded(&mut self.places, handle, id, &mut self.limited);
        }
        _ => {}
      }
    }
    Some(question)
  }

  fn intern(&mut self, call: usize, word: usize, key: Vec<u64>) -> Question {
    let next = self.seen.len() + 1;
    let Some((id, last)) = bounded(&mut self.seen, (word, key), (next, call), &mut self.limited) else {
      return Question::default();
    };
    let repeat = *last != call;
    *last = call;
    Question { id: Some(*id), repeat }
  }
}

pub(super) fn bits(n: &Number) -> u64 {
  match n {
    Number::Float(n) => n.to_bits(),
    Number::Whole(n) => *n as u64,
  }
}

// Temporary lines can grow even within a judgement.
pub(super) fn valid(thing: i32) -> bool {
  (0..loxodrome_engine::made::FIRST as i32).contains(&thing)
}

#[cfg(test)]
mod tests {
  use super::Across;
  use super::Number::{Float, Whole};
  use crate::words::number_of;

  #[test]
  fn changes_depend_on_the_line_and_window_and_name_a_new_profile() {
    let mut across = Across::default();
    for (call, line, over, repeated) in [
      (1, 4, 5., false),
      (2, 7, 5., false),
      (3, 4, 6., false),
      (4, 4, 5., true),
    ] {
      across.begin();
      let handle = Whole(call as i32);
      across.observe(call, number_of("list_new"), &[], handle);
      across.observe(call, number_of("list_add"), &[handle, Float(f64::from(line))], Whole(1));
      across.observe(call, number_of("along_open"), &[Whole(2), handle, Whole(-1)], handle);
      let change = across
        .observe(call, number_of("along_change"), &[handle, Float(over)], Whole(9))
        .unwrap();
      let mean = across
        .observe(
          call,
          number_of("along_stat"),
          &[Whole(9), Whole(0), Float(0.)],
          Float(0.),
        )
        .unwrap();
      assert_eq!((change.repeat, mean.repeat), (repeated, repeated));
    }
  }
}
