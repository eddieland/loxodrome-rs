//! The same as a file for a viewer that draws flame graphs: [`VIEWER`].

use std::collections::HashMap;

use serde_json::{Value, json};

use crate::report::Way;
use crate::stack::Stacks;

/// The command that opens such a file, without its name. It shows the file in a
/// browser and sends it nowhere: <https://www.speedscope.app>.
pub const VIEWER: &str = "npx speedscope";

/// All rules in one file, each as a profile with its name. A rule comes with
/// its id, how long it took in milliseconds, and what was seen.
pub fn flame(rules: &[(String, f64, &Stacks, &[Way])]) -> Value {
  let mut frames = Frames::default();
  let profiles = rules.iter().map(|(id, time, stacks, ways)| {
    let ticks = stacks.start + stacks.around + stacks.all.iter().map(|one| one.ticks).sum::<f64>();
    let to_ms = if ticks > 0.0 { time / ticks } else { 0.0 };
    let mut samples: Vec<(Vec<usize>, f64)> = vec![
      (vec![frames.engine("start")], stacks.start),
      (
        vec![frames.engine("around the rule: limits and findings")],
        stacks.around,
      ),
    ];
    for (stack, way) in stacks.all.iter().zip(*ways) {
      if stack.ticks == 0.0 {
        continue;
      }
      let first = stack.is_first.then(|| frames.engine("first judgement"));
      let mut sample: Vec<_> = first.into_iter().collect();
      sample.extend(way.own.iter().map(|one| frames.number(&one.name, &one.file, one.line)));
      match (&way.measure, way.word, &way.inside) {
        (Some(name), word, _) => {
          sample.push(frames.engine(&format!("{name} (measurement)")));
          sample.extend(word.map(|word| frames.engine(&format!("{word} (engine)"))));
        }
        (None, Some(word), _) => sample.push(frames.engine(&format!("{word} (engine)"))),
        (None, None, Some(name)) => sample.push(frames.engine(&format!("{name} (language)"))),
        (None, None, None) => {}
      }
      if sample.is_empty() {
        sample.push(frames.engine("own code"));
      }
      samples.push((sample, stack.ticks));
    }
    samples.retain(|one| one.1 > 0.0);
    samples.sort_by(|one, other| one.0.cmp(&other.0));
    json!({
      "type": "sampled", "name": id, "unit": "milliseconds", "startValue": 0, "endValue": time,
      "samples": samples.iter().map(|one| &one.0).collect::<Vec<_>>(),
      "weights": samples.iter().map(|one| one.1 * to_ms).collect::<Vec<_>>(),
    })
  });
  let profiles: Vec<_> = profiles.collect();
  json!({
    "$schema": "https://www.speedscope.app/file-format-schema.json",
    "exporter": "lox-profile", "activeProfileIndex": 0,
    "shared": { "frames": frames.all }, "profiles": profiles,
  })
}

#[derive(Default)]
struct Frames {
  all: Vec<Value>,
  known: HashMap<(String, String, u32), usize>,
}

impl Frames {
  fn number(&mut self, name: &str, file: &str, line: u32) -> usize {
    let all = &mut self.all;
    *self
      .known
      .entry((name.to_owned(), file.to_owned(), line))
      .or_insert_with(|| {
        let shown = if name.is_empty() { "function" } else { name };
        all.push(if file.is_empty() {
          json!({ "name": shown })
        } else {
          // The viewer puts all lines of a function together if only its place
          // tells them apart.
          json!({ "name": format!("{shown}, line {line}"), "file": file, "line": line })
        });
        all.len() - 1
      })
  }

  fn engine(&mut self, name: &str) -> usize {
    self.number(name, "", 0)
  }
}
