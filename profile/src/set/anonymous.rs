//! Takes the names out of a finished report, in this one place. It copies what
//! [`REPORT`] lists and nothing else, so a field that somebody adds later is
//! missing here until it stands in that list too.

use loxodrome_engine::session::WORDS;
use serde_json::Value;

use super::CHANGES;

/// What may stay of one value. No value at all may always stay.
enum Keep {
  Number,
  Flag,
  /// A text, if it is one of ours. See [`is_ours`].
  Ours,
  Each(&'static Self),
  Fields(&'static [(&'static str, Self)]),
}

use Keep::{Each, Fields, Flag, Number, Ours};

const TIME: Keep = Fields(&[("ms", Number), ("noise_ms", Number), ("is_clear", Flag)]);
const NANOSECONDS: Keep = Fields(&[("ns", Number), ("noise_ns", Number)]);
const SPLIT: Keep = Fields(&[
  ("search", TIME),
  ("measure", TIME),
  ("read", TIME),
  ("own", TIME),
  ("crossing", TIME),
  ("hand", TIME),
  ("around", TIME),
  ("start", TIME),
  ("report", TIME),
]);
const FOUND: Keep = Fields(&[
  ("median", Number),
  ("one_in_ten_at_least", Number),
  ("most", Number),
  ("mean", Number),
  ("steps", Each(&Fields(&[("up_to", Number), ("searches", Number)]))),
]);
const OPTION: Keep = Fields(&[
  ("option", Ours),
  ("ceiling_ms", Number),
  ("ceiling_share", Number),
  ("cannot_tell", Ours),
  ("reasoning", Ours),
  ("overlaps", Each(&Ours)),
]);
const RULE: Keep = Fields(&[
  ("rule", Number),
  ("judges", Ours),
  (
    "searches",
    Each(&Fields(&[
      ("search", Number),
      ("word", Ours),
      ("from", Ours),
      ("kinds_known", Flag),
      ("reach_known", Flag),
      ("when", Ours),
    ])),
  ),
  (
    "measures",
    Each(&Fields(&[("word", Ours), ("sites", Number), ("when", Ours)])),
  ),
  ("own_measures", Each(&Fields(&[("sites", Number), ("when", Ours)]))),
  ("stopped", Flag),
  ("judged", Number),
  ("starts", Number),
  ("words", Number),
  ("own_measure_calls", Number),
  ("found", FOUND),
  ("time", TIME),
  ("split", SPLIT),
  ("batchable", TIME),
]);

/// Counts, times, ratios and numbers of rules, with our own words for them.
const REPORT: Keep = Fields(&[
  ("experimental", Flag),
  ("format", Number),
  (
    "set",
    Fields(&[
      ("rules", Number),
      ("stopped", Number),
      ("set_aside", Number),
      ("things", Number),
    ]),
  ),
  (
    "clock",
    Fields(&[
      ("clean_runs", Number),
      ("clocked_runs", Number),
      ("uneven", Number),
      ("clock_ns", Number),
      ("word_ns", NANOSECONDS),
      ("judgement_ns", NANOSECONDS),
    ]),
  ),
  (
    "time",
    Fields(&[
      ("compile_once_ms", Number),
      ("whole", TIME),
      ("schema_checks", TIME),
      ("assembling", TIME),
      ("split", SPLIT),
    ]),
  ),
  ("options", Each(&OPTION)),
  (
    "searches",
    Fields(&[
      ("calls", Number),
      ("again_in_one_rule", Number),
      ("again_in_another_rule", Number),
      ("for_the_same_thing", Number),
      (
        "groups",
        Each(&Fields(&[("rules", Each(&Number)), ("served", Number), ("time", TIME)])),
      ),
      ("more_groups", Number),
      (
        "one_could_serve_by_code",
        Each(&Each(&Fields(&[("rule", Number), ("search", Number)]))),
      ),
    ]),
  ),
  (
    "words",
    Each(&Fields(&[
      ("word", Ours),
      ("work", Ours),
      ("calls", Number),
      ("ms", Number),
    ])),
  ),
  ("rules", Each(&RULE)),
]);

/// Texts that this crate writes itself, besides the words of the engine and
/// what [`CHANGES`] says.
const TEXTS: [&str; 17] = [
  // What a rule judges, and how sure its code is.
  "things",
  "links",
  "pairs",
  "always",
  "in a branch",
  // From where a search looks.
  "all of it",
  "a position of it",
  "all of the other end",
  "a position of the other end",
  "unknown",
  // What a word is for.
  "search",
  "measure",
  "read",
  "hand",
  // Why there is no ceiling.
  "the runs differ too much",
  "it is within the noise",
  "there were too many searches to compare",
];

fn is_ours(text: &str) -> bool {
  TEXTS.contains(&text)
    || WORDS.contains(&text)
    || CHANGES.iter().any(|change| change.name == text || change.why == text)
}

/// The same report without a name of the author or of the map. Rules keep
/// their numbers.
pub fn anonymous(report: &Value) -> Value {
  let mut out = kept(report, &REPORT).unwrap_or_default();
  out["has_names"] = false.into();
  out
}

fn kept(value: &Value, keep: &Keep) -> Option<Value> {
  match (keep, value) {
    (_, Value::Null) | (Number, Value::Number(_)) | (Flag, Value::Bool(_)) => Some(value.clone()),
    (Ours, Value::String(text)) => is_ours(text).then(|| value.clone()),
    (Each(keep), Value::Array(all)) => Some(all.iter().filter_map(|one| kept(one, keep)).collect()),
    (Fields(keep), Value::Object(all)) => {
      let fields = keep
        .iter()
        .filter_map(|(name, keep)| Some(((*name).to_owned(), kept(all.get(*name)?, keep)?)));
      Some(Value::Object(fields.collect()))
    }
    _ => None,
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::super::bounds::Unsure;
  use super::super::{Work, work_of};
  use super::*;

  #[test]
  fn what_nobody_allowed_goes() {
    let given = json!({
      "format": 2, "has_names": true, "map": "quokka.json", "new_count": 7919,
      "set": {"rules": 1, "things": "quokka", "new": {"rules": 3}},
      "rules": [{"rule": 1, "id": "quokka.near", "judges": "quokka", "stopped": false, "fields": ["quokka.depth"]}],
    });
    assert_eq!(
      anonymous(&given),
      json!({"format": 2, "has_names": false, "set": {"rules": 1}, "rules": [{"rule": 1, "stopped": false}]})
    );
  }

  #[test]
  fn our_own_texts_may_stay() {
    for unsure in [Unsure::Restless, Unsure::Small, Unsure::Full] {
      assert!(is_ours(unsure.why()));
    }
    let works = WORDS.iter().filter_map(|word| work_of(word)).map(Work::name);
    assert!(works.into_iter().all(is_ours));
    let overlaps = CHANGES.iter().flat_map(|change| change.overlaps);
    assert!(overlaps.into_iter().all(|name| is_ours(name)));
  }
}
