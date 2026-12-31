//! Compare measurements against the limits in force on the selected map.
//!
//! ## Judge two park gates
//!
//! In production, take the layout JSON from `lox-schema layout` and the
//! `rule` section from the compiled rule. Here we build both so the whole
//! example runs with just `loxodrome-engine`, `loxodrome-digest` and
#![doc = include_str!("docs/judge-overview.md")]

mod decision;
pub mod explain;
pub mod pieces;
pub use decision::judge_decided;
mod reuse;
mod verdict;

use std::borrow::Cow;
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

use loxodrome_digest::codes::{Code, Diagnostic};
use serde_json::{Map as Object, Value, json};

use crate::map::{Omitted, Shape, Thing};
use crate::rule::{Number, Section, Severity, Unit};
use crate::schema::{Answer, Kind, Property, Schema};
use crate::session::{self, Destination, Emission, Failure, Label, Outcome, Slot, Unknown, with};
use crate::settings::{self, Settings};

/// Codes for [`judge_gap`]. The empty slot forwards a saved reason.
#[doc = include_str!("docs/judge-reasons.md")]
pub const REASONS: [&str; 11] = [
  "missing_value",
  "missing_link",
  "missing_thing",
  "missing_height",
  "too_short",
  "not_in_data",
  "",
  "beyond_reach",
  "arithmetic",
  "cannot_measure",
  "horizon",
];
const MISSING_VALUE: &str = REASONS[0];
const MISSING_LINK: &str = REASONS[1];
pub(crate) const MISSING_THING_CODE: i32 = 2;
const NOT_IN_DATA: &str = REASONS[5];

/// What the number that comes with a gap stands for.
const A_TEXT: i32 = 0;
pub(crate) const A_THING: i32 = 1;
/// The reason `too_short`.
pub(crate) const TOO_SHORT: i32 = 4;
pub(crate) const A_PROPERTY: i32 = 2;
/// The reason that somebody gave [`unknown`](session::unknown). Its number is
/// the subject.
pub const SAID: i32 = 6;
/// The reason `beyond_reach`.
pub(crate) const BEYOND_REACH: i32 = 7;

/// The name of a reason, by its number.
pub(crate) fn reason_of(number: i32) -> Option<&'static str> {
  let name = REASONS.get(usize::try_from(number).ok()?).copied();
  name.filter(|name| !name.is_empty())
}

/// There is no other end.
const NOTHING: i32 = -1;
/// Go on to the next: the rule is off here, or there is no verdict.
const NEXT: i32 = -2;

/// Links of one property to things of some kinds.
struct Link {
  number: usize,
  to: Vec<u8>,
  at_least: i32,
}

/// No verdict: why, and what is missing.
type Gap = (String, String);

/// The other thing in an emission and the subjects of that measurement.
type Target<'a> = (&'a Destination, &'a [Thing]);

/// What holds for a thing: the limit in its unit, the exception that set it,
/// and how bad it is to break it.
#[derive(Debug, Clone, Copy)]
struct Held {
  limit: Option<f64>,
  upper: Option<(f64, Option<usize>)>,
  by: Option<usize>,
  severity: Severity,
}

impl Held {
  fn threshold(self) -> f64 {
    self.limit.expect("only numeric rules compare readings")
  }
}

enum Violation {
  Limit(verdict::Breach),
  Decision(usize, Severity),
}

/// One end of a link, or the only thing.
struct End {
  /// Everything that can hold there: more than one if nobody knows where the
  /// thing is. `None`: the rule is off.
  can: Vec<Option<Held>>,
  more: Vec<Vec<Option<Held>>>,
  /// What nobody knows.
  unknown: Vec<verdict::Selector>,
}

impl End {
  fn choices(&self, slot: usize) -> &[Option<Held>] {
    if slot == 0 { &self.can } else { &self.more[slot - 1] }
  }
}

/// On which map, and which exceptions held there for something, by number. With
/// each the one that had switched the rule off, if it was off wherever it held.
#[derive(Default)]
struct Met {
  map: (i32, u64),
  all: MetThere,
}

type MetThere = BTreeMap<usize, Option<usize>>;

/// A rule that is ready to judge.
pub(crate) struct Rule {
  pub schema: Arc<Schema>,
  pub section: Section,
  /// Bind optional reuse to exactly the same original module declaration.
  source: String,
  cache: Option<reuse::Cache>,
  pub unit: Unit,
  /// What it was built with. Its examples are judged by that.
  own: Settings,
  /// The same with a newer file and a profile on top.
  settings: Settings,
  /// The map of the example that was opened last.
  drawn: Option<i32>,
  /// The exceptions that said something about what was judged on a map, and
  /// whether the rule was on there.
  met: Met,
  /// How far it may look, in micrometers.
  reach: Option<f64>,
  kinds: Vec<u8>,
  link: Option<Link>,
  /// What is judged now.
  now: Option<(i32, i32)>,
  /// The map selection and revision seen at the start of the judgement.
  map_epoch: u64,
  /// What holds for each of these.
  ends: Vec<End>,
  shown: Object<String, Value>,
  shown_lines: BTreeMap<String, Thing>,
  passed: Option<Vec<Value>>,
  skipped: Option<Vec<Value>>,
  pass_readings: Vec<Value>,
  findings: Vec<Value>,
  /// Index before sorting, and the unconverted reading. Only drawn
  /// examples need these. Never add them to a public report.
  example_values: Vec<(usize, f64)>,
  example_nearest: Vec<(usize, String)>,
  gaps: Vec<Value>,
  gap_start: usize,
  not_in_data: BTreeMap<String, u32>,
  /// Everything that was read, if somebody wants to know.
  reads: Option<Vec<Thing>>,
  trace: Option<Box<explain::Trace>>,
  /// What the host did wrong, or the rule.
  wrong: Option<Diagnostic>,
  /// Did examples show a pass and a failure at each edge?
  pub(crate) edges: BTreeMap<String, [bool; 2]>,
}

thread_local! {
  static RULES: RefCell<Vec<Option<Rule>>> = RefCell::default();
}

/// A rule by its number.
///
/// # Errors
/// Says that it is not open, or what the call says.
pub(crate) fn on<T>(number: i32, call: impl FnOnce(&mut Rule) -> Result<T, String>) -> Result<T, String> {
  RULES.with_borrow_mut(|all| {
    let one = usize::try_from(number)
      .ok()
      .and_then(|number| all.get_mut(number)?.as_mut());
    call(one.ok_or("this rule is not open")?)
  })
}

/// Keep a failure from the rule distinct from a closed handle.
pub(crate) fn on_diagnostic<T>(
  number: i32,
  call: impl FnOnce(&mut Rule) -> Result<T, Diagnostic>,
) -> Result<T, Diagnostic> {
  on(number, |rule| Ok(call(rule))).map_err(|e| Code::Answer.error(e))?
}

/// The same for what a rule answers. If that cannot be, [`judge_said`] says so,
/// also to a host that does not look at what this gives.
fn answered<T>(number: i32, kind: Code, call: impl FnOnce(&mut Rule) -> Result<T, String>) -> Result<T, String> {
  on(number, |rule| {
    rule.collect_number_error();
    let (changed, invalid) = with(|s| {
      (
        rule.now.is_some() && rule.map_epoch != s.map_epoch(),
        s.read_status() == 2,
      )
    });
    let said = if changed {
      Err("the selected map changed while the rule was running".into())
    } else if invalid {
      Err("invalid or expired geometry view".into())
    } else {
      call(rule)
    };
    if let Err(wrong) = &said {
      let code = if changed {
        Code::MapChanged
      } else if invalid {
        Code::View
      } else {
        kind
      };
      rule.wrong.get_or_insert_with(|| code.error(wrong));
    }
    said
  })
}

/// Read layout and rule section JSON. Pass empty strings for absent TOML
/// overrides. Apply the side file first and the profile last. Keep the
/// handle on this thread and release it with [`drop_rule`]. See the
/// [gate example](crate::judge) for the call order.
///
/// # Errors
/// Rejects an incompatible layout or module declaration, unresolved
/// kinds or properties, and inconsistent settings.
pub fn open_rule(layout: &str, source: &str, file: &str, profile: &str) -> Result<i32, String> {
  open_diagnostic(layout, source, file, profile).map_err(String::from)
}

/// As [`open_rule`], with the cause of a refusal for a host report.
///
/// # Errors
/// An incompatible declaration, schema, helper, measurement or setting.
pub fn open_diagnostic(layout: &str, source: &str, file: &str, profile: &str) -> Result<i32, Diagnostic> {
  let schema = Arc::new(Schema::read(layout).map_err(|e| Code::Schema.error(e))?);
  let section = Section::checked(&schema, source)?;
  let filled = if file.is_empty() {
    None
  } else {
    let text = settings::fill(layout, source, file).map_err(|e| Code::Settings.error(e))?;
    Some(Section::checked(&schema, &text)?)
  };
  let id = section.rule.id.clone();
  let mut rule = Rule::new(schema, section, source).map_err(|error| Code::Bind.error(format!("{id}: {error}")))?;
  rule.lay(filled.as_ref(), profile).map_err(|error| {
    let code = if profile.is_empty() {
      Code::Settings
    } else {
      Code::Profile
    };
    code.error(format!("{id}: {error}"))
  })?;
  RULES.with_borrow_mut(|all| {
    all.push(Some(rule));
    Ok(all.len() as i32 - 1)
  })
}

/// Kind masks are decimal strings to avoid rounding 64-bit integers.
/// Also return the number of text constants. Resolve their indices
#[doc = "on the selected map with [`rule_texts`].\n\n# Errors"]
/// The rule is closed or a declaration does not match its layout.
pub fn rule_facts(number: i32) -> Result<Value, String> {
  on(number, |rule| {
    let section = &rule.section;
    let (properties, covers) = globals(&rule.schema, &section.properties, &section.kinds)?;
    let is_judged = |one: &&Kind| one.number.is_some_and(|number| rule.kinds.contains(&number));
    let mut judged = rule.schema.kinds.iter().filter(is_judged);
    let has_place = judged.all(|one| one.shape != Shape::None);
    let facts = json!({
      "id": section.rule.id,
      "text": section.rule.text,
      "kinds": rule.kinds,
      "whole": rule.unit.of.is_empty(),
      "optional_drawings": section.requires_optional_drawings,
      "properties": properties,
      "reads": section.reads,
      "covers": covers,
      "texts": section.texts.len(),
      "files": section.files,
      "examples": section.examples.len(),
      "measures": section.measures,
      "reach_um": rule.reach,
      "horizon": section.bound_horizon(),
      "has_place": has_place,
      "version": section.rule.version,
      "rerun": rule.settings.numbers.iter().filter(|n| n.stricter == 0).map(|n|&n.name).collect::<Vec<_>>(),
      "trial": rule.settings.trial,
      "when": rule.settings.when,
    });
    Ok(facts)
  })
}

/// The numbers of the properties that a module names, and a bit for each kind
/// that one of its kinds covers.
///
/// # Errors
/// Says what the schema has not got.
pub(crate) fn globals(
  schema: &Schema,
  properties: &[(String, String)],
  kinds: &[String],
) -> Result<(Vec<usize>, Vec<String>), String> {
  let of = |(kind, name): &(String, String)| {
    let mut there = schema.properties.iter();
    there
      .find(|one| one.of == *kind && one.name == *name)
      .map(|one| one.number)
  };
  let properties: Option<Vec<usize>> = properties.iter().map(of).collect();
  let mut covers = Vec::new();
  for name in kinds {
    let bits = schema.below(name)?.into_iter().try_fold(0_u64, |all, kind| {
      let bit = 1_u64.checked_shl(kind.into());
      Some(all | bit?)
    });
    let bits = bits.ok_or("a module can tell only the first 64 kinds apart")?;
    // JavaScript has no whole numbers of 64 bits in JSON.
    covers.push(bits.to_string());
  }
  let properties = properties.ok_or("a module takes a property that the schema has not got")?;
  Ok((properties, covers))
}

/// Number of each text on the selected map, below 0 for one that it does not
/// have.
pub(crate) fn numbers_of(texts: &[String]) -> Vec<i32> {
  with(|session| {
    let known = |text: &String| session.map()?.texts.find(text).map(|found| found as i32);
    let all = texts.iter().zip(0..);
    all.map(|(text, at)| known(text).unwrap_or(ABSENT - at)).collect()
  })
}

/// Check the selected map against the rule's schema even if no text
/// needs translating. Return map text numbers in declaration order.
/// Missing literals get [`ABSENT`] minus their index. An explicit empty
/// starting table is sufficient. For partial maps see [`report_texts`].
///
/// # Errors
/// No such rule, no map, a different layout digest or an omitted starting
/// table.
pub fn rule_texts(number: i32) -> Result<Vec<i32>, String> {
  texts(number, true)
}

/// Translate literals for a report that lists [`session::missing_tables`]
/// separately. This lets a rule on a base kind judge the supplied tables
/// even when another concrete table is absent.
///
/// # Errors
/// No such rule, no map or a different layout digest.
pub fn report_texts(number: i32) -> Result<Vec<i32>, String> {
  texts(number, false)
}

fn texts(number: i32, require_tables: bool) -> Result<Vec<i32>, String> {
  on(number, |rule| {
    rule
      .fits()
      .map_err(|wrong| format!("{}: {wrong}", rule.section.rule.id))?;
    if require_tables {
      with(|session| {
        let map = session.map().ok_or("no map is open")?;
        if let Some(name) = rule.kinds.iter().find_map(|&kind| map.missing_table(kind)) {
          return Err(format!(
            "{}: supply the {name} table or write \"{name}\": [] if it is empty.",
            rule.section.rule.id
          ));
        }
        Ok(())
      })?;
    }
    Ok(numbers_of(&rule.section.texts))
  })
}

/// Number of the first text that is not on the map. -1 and -2 have a meaning.
pub const ABSENT: i32 = -3;

/// What somebody should know who laid a profile on a rule: that it was written
/// for another version, that a limit of the rule stays, and which of its places
/// nothing lay in that was judged so far. Ask at the end. Checked pieces
/// combine observations across jobs before wording the notes.
///
/// # Errors
/// Says that the rule is not open.
pub fn rule_notes(number: i32) -> Result<Vec<String>, String> {
  notes_for(number, None)
}

#[doc = "Indices of the effective exceptions met on the selected map, including off.\n"]
/// # Errors
/// The rule is not open.
pub fn met_exceptions(number: i32) -> Result<Vec<usize>, String> {
  on(number, |rule| {
    Ok(if rule.met.map == with(|s| s.map_stamp()) {
      rule.met.all.keys().copied().collect()
    } else {
      Vec::new()
    })
  })
}

fn notes_for(number: i32, merged: Option<&MetThere>) -> Result<Vec<String>, String> {
  on(number, |rule| {
    let mut notes = rule.settings.notes.clone();
    let laid = rule.settings.laid..rule.settings.exceptions.len();
    let is_here = rule.met.map == with(|s| s.map_stamp());
    let place = |at: usize| &rule.settings.exceptions[at].place;
    for at in laid {
      let what = match merged
        .or_else(|| is_here.then_some(&rule.met.all))
        .and_then(|all| all.get(&at))
      {
        None => "nothing that was judged lies there".to_owned(),
        Some(&Some(off)) => {
          let mut both = place(off).clone();
          both.extend(place(at).clone());
          format!(
            "all that lies there is where the rule is off, for {}. To have it judged, say `off = false` for {}",
            settings::told(&rule.schema, place(off)),
            settings::told(&rule.schema, &both)
          )
        }
        Some(None) => continue,
      };
      notes.push(format!(
        "the profile has an exception for {}, and {what}",
        settings::told(&rule.schema, place(at))
      ));
    }
    Ok(notes)
  })
}

/// Release this thread's rule slot. Unknown handles are ignored. Returns
/// zero. Discard the handle because a later rule may use that slot.
pub fn drop_rule(number: i32) -> i32 {
  RULES.with_borrow_mut(|all| {
    if let Some(one) = usize::try_from(number).ok().and_then(|number| all.get_mut(number)) {
      *one = None;
    }
    0
  })
}

/// Start one subject. Visit [`judge_at`] once for a single argument
/// or once per link. On −1 read the error with [`judge_said`].
/// A count of zero leaves no calls for this subject.
pub fn judge_begin(rule: i32, thing: i32) -> i32 {
  on(rule, |rule| Ok(rule.begin(thing))).unwrap_or(-1)
}

/// The thing at the other end of a link, -1 if the rule takes one thing only,
/// and -2 if there is nothing to measure.
/// Use each zero-based index below [`judge_begin`]'s result once.
#[doc = "A disabled comparison, a replay or an unavailable link can give −2.\n\n# Panics"]
/// Link lookup requires the same live selected map throughout the call.
pub fn judge_at(rule: i32, thing: i32, at: i32) -> i32 {
  on(rule, |one| {
    let other = one.at(thing, at);
    if other != NEXT {
      with(|s| s.call.text_rule = Some(rule));
    }
    Ok(other)
  })
  .unwrap_or(NEXT)
}

/// Add a pin using the zero-based index of a declared label. Returns
/// zero on success and −1 on failure. See [`judge_said`].
pub fn judge_shows(rule: i32, label: i32, place: i32) -> i32 {
  let shown = answered(rule, Code::Shown, |rule| {
    let label = usize::try_from(label).ok().and_then(|at| rule.section.labels.get(at));
    let label = label.cloned().ok_or("the rule shows a place without a name")?;
    rule.show(label, place)
  });
  shown.map_or(-1, |()| 0)
}

#[doc = "Add a pin by label text.\n\n# Errors\nThe rule or position is unavailable."]
pub fn judge_shows_said(rule: i32, label: &str, place: i32) -> Result<(), String> {
  answered(rule, Code::Shown, |rule| rule.show(label.to_owned(), place))
}

#[doc = include_str!("docs/judge-judge_measured.md")]
pub fn judge_measured(rule: i32, value: f64, place: i32) -> i32 {
  answered(rule, Code::Answer, |rule| {
    if with(|s| !s.call.emitted.is_empty()) {
      return Err("after emit, finish with an empty return".into());
    }
    if rule.section.rule.limit.is_none() {
      return Err("a decision cannot return a reading".into());
    }
    with(|s| s.call.finish_search());
    if rule.blocked() {
      return Ok(2);
    }
    rule.measured(session::Outcome::Reading(value), place, None)
  })
  .unwrap_or(-1)
}

/// Finish a call with an empty return. Zero means no measurements, otherwise
/// one plus the number without a verdict. On error returns -1 and records why.
pub fn judge_emitted(rule: i32) -> i32 {
  finish_emissions(rule).0
}

/// As [`judge_emitted`], also say whether the call was empty or only skipped.
/// Count before draining, independently of the optional skip report.
pub fn finish_emissions(rule: i32) -> (i32, bool) {
  let pending = with(session::Session::take_emissions);
  if pending.is_empty() {
    return (0, true);
  }
  let mut skipped = true;
  let result = answered(rule, Code::InvalidEmission, |rule| {
    if with(|s| {
      s.call
        .numbers
        .iter()
        .any(|(slot, v)| *slot != Slot::Input && v.is_some())
    }) {
      return Err("give additional readings before each emit".into());
    }
    if rule.blocked() {
      return Ok(2);
    }
    let mut result = 1;
    for one in pending {
      skipped &= matches!(one.value, Some(session::Outcome::Skip(_)));
      result += i32::from(rule.finish_emission(one)? == 2);
    }
    Ok(result)
  })
  .unwrap_or(-1);
  (result, skipped && result == 1)
}

/// Use [`REASONS`] for the code. `about` tags `subject` as 0 a text, 1 a
/// thing, 2 a thing that lacks `property`. If the reason is [`SAID`], it is the
/// number of what a measurement said. -1 if that cannot be: see [`judge_said`].
/// Use a global property number with tag 2. Zero means accepted.
pub fn judge_gap(rule: i32, reason: i32, about: i32, subject: i32, property: i32) -> i32 {
  let noted = answered(rule, Code::InvalidGap, |rule| {
    let (first, _) = rule.now.ok_or("a gap without a judgement")?;
    let gap = rule.read_gap(
      Unknown {
        reason,
        about,
        subject,
        property,
      },
      false,
    )?;
    with(session::Session::take_emissions);
    if rule.blocked() {
      return Ok(());
    }
    rule.save_gap(&gap);
    rule.note(first, gap, None);
    Ok(())
  });
  noted.map_or(-1, |()| 0)
}

#[doc = "Discard emissions and record a gap.\n\n# Errors\nUnknown reason or no active judgement."]
pub fn judge_gap_said(rule: i32, reason: &str, about: &str) -> Result<(), String> {
  answered(rule, Code::InvalidGap, |rule| {
    let all = || REASONS.iter().filter(|name| !name.is_empty()).copied();
    if !all().any(|name| name == reason) {
      let all: Vec<_> = all().collect();
      return Err(format!("there is no reason {reason:?}. There are: {}", all.join(", ")));
    }
    let (first, _) = rule.now.ok_or("a gap without a judgement")?;
    with(session::Session::take_emissions);
    let gap = (reason.to_owned(), about.to_owned());
    if rule.blocked() {
      return Ok(());
    }
    rule.save_gap(&gap);
    rule.note(first, gap, None);
    Ok(())
  })
}

/// Collect the keys of passing comparisons. Set before starting the run.
/// Like findings, these are drained by judge_said, even on error.
/// Nonzero starts a new collection. Zero discards it. Returns zero, or
/// −1 for a closed rule.
pub fn judge_passes(rule: i32, yes: i32) -> i32 {
  on(rule, |r| {
    r.passed = (yes != 0).then(Vec::new);
    r.pass_readings.clear();
    Ok(())
  })
  .map_or(-1, |()| 0)
}

/// Collect explicit skips with their keys, subjects and literal reasons.
/// Zero disables recording. Returns −1 for a closed rule.
pub fn judge_skips(rule: i32, yes: i32) -> i32 {
  on(rule, |r| {
    r.skipped = (yes != 0).then(Vec::new);
    Ok(())
  })
  .map_or(-1, |()| 0)
}

/// Opt into retaining measurements on one map. Zero clears and disables it.
/// A nonzero value starts a fresh cache. Returns zero or −1 for a closed rule.
pub fn judge_remember(rule: i32, yes: i32) -> i32 {
  on(rule, |r| {
    r.cache = (yes != 0).then(reuse::Cache::default);
    Ok(())
  })
  .map_or(-1, |()| 0)
}

/// Transfer retained measurements when reopening the same module with new
#[doc = "settings. Returns 1 for unchanged inputs, 0 for a fresh start, -1 for\ninvalid handles."]
pub fn judge_reuse(previous: i32, next: i32) -> i32 {
  reuse::transfer(previous, next)
}

/// Record a completed call with no applicable measurement.
/// Does not add a passing key. Zero means accepted. On −1 read [`judge_said`].
pub fn judge_nothing(rule: i32) -> i32 {
  answered(rule, Code::Answer, |r| {
    if r.blocked() {
      with(session::Session::take_emissions);
    } else if let Some(missing) = with(|s| s.call.unlocated) {
      let (first, _) = r.now.ok_or("an empty search without a judgement")?;
      let gap = ("missing_value".into(), id(missing as i32));
      r.save_gap(&gap);
      r.note(first, gap, None);
    } else {
      if r.focus().is_some() {
        r.explain_empty();
      }
      r.save(reuse::Saved::Nothing);
    }
    Ok(())
  })
  .map_or(-1, |()| 0)
}

/// Nonzero starts a fresh list of reads. [`judge_said`] returns sorted,
#[doc = "distinct thing numbers. Zero stops recording. Returns −1 for a closed rule,\nzero otherwise."]
pub fn judge_reads(rule: i32, yes: i32) -> i32 {
  let set = on(rule, |rule| {
    rule.reads = (yes != 0).then(Vec::new);
    Ok(())
  });
  set.map_or(-1, |()| 0)
}

/// What holds where a thing is, or nothing if the rule is off. Beside it
/// the exceptions that say something there, as [`Met`] has them.
fn holds_at(holds: &Settings, number: Option<&Number>, places: &[Vec<Option<Answer>>]) -> (Option<Held>, MetThere) {
  let mut met = MetThere::new();
  let upper = holds.end(number.map_or(&holds.upper, |n| &n.upper));
  let mut held = Held {
    upper: upper.and_then(|n| n.value).map(|v| (v as f64, None)),
    limit: number.and_then(|n| n.value).map(|v| v as f64).or(holds.limit),
    by: None,
    severity: holds.severity,
  };
  let mut off = None;
  for at in holds.matching(places) {
    let one = &holds.exceptions[at];
    met.insert(at, None);
    off = one.off.map_or(off, |off| off.then_some(at));
    held.severity = one.severity.unwrap_or(held.severity);
    let limit = match number {
      None => one.limit,
      Some(n) => one.numbers.get(&n.name).map(|&v| v as f64),
    };
    if let Some(limit) = limit {
      (held.limit, held.by) = (Some(limit), Some(at));
    }
    if let Some(value) = upper.and_then(|n| one.numbers.get(&n.name)) {
      held.upper = Some((*value as f64, Some(at)));
    }
  }
  for (at, by) in &mut met {
    // Whatever else says that it is off does something.
    *by = off.filter(|_| holds.exceptions[*at].off.is_none());
  }
  (off.is_none().then_some(held), met)
}

/// Finish a batch before restoring the caller. The host may ask for the
/// accumulated results later, after another rule has begun.
pub fn judge_leave(number: i32) {
  let _ = on(number, |rule| {
    rule.finish();
    Ok(())
  });
  with(session::Session::leave);
}

/// Finish the last subject and drain this batch. Findings and gaps are
/// sorted by key. Empty results are arrays. `passed` and `reads` appear
/// only when requested. Sorting costs up to O(n log n).
///
/// # Errors
/// An invalid handle or a retained rule, measurement or host error. A
/// failed final read also drains the accumulated results.
pub fn judge_said(number: i32) -> Result<Value, String> {
  judge_result(number).map_err(String::from)
}

/// Drain the same answers as [judge_said], keeping the reason for a stop.
///
/// # Errors
/// The rule is closed or an answer was refused.
pub fn judge_result(number: i32) -> Result<Value, Diagnostic> {
  answers(number, Output::Report { last: true })
}

/// Drain a batch after a complete first subject. Only commit it after
/// [`judge_said`] confirms that the entire rule succeeded. Leave any
#[doc = "pending rule error for that final check, just like an in-memory run.\n\n# Errors\nThe rule is not open."]
#[cfg(not(target_arch = "wasm32"))]
pub fn judge_batch(number: i32) -> Result<Value, String> {
  answers(number, Output::Report { last: false }).map_err(String::from)
}

enum Output {
  Report { last: bool },
  Example,
}

pub(crate) fn example_answers(number: i32) -> Result<Value, Diagnostic> {
  answers(number, Output::Example)
}

fn answers(number: i32, output: Output) -> Result<Value, Diagnostic> {
  on_diagnostic(number, |rule| {
    rule.finish();
    let mut reads = rule.reads.replace(Vec::new());
    if reads.is_none() {
      rule.reads = None;
    }
    if let Some(reads) = &mut reads {
      reads.sort_unstable();
      reads.dedup();
    }
    let passed = rule.passed.as_mut().map(std::mem::take);
    let skipped = rule.skipped.as_mut().map(std::mem::take);
    let mut pass_readings = std::mem::take(&mut rule.pass_readings);
    let mut findings = std::mem::take(&mut rule.findings);
    for (index, base) in rule.example_values.drain(..) {
      if matches!(output, Output::Example) {
        findings[index]["base"] = json!(base);
      }
    }
    for (index, name) in rule.example_nearest.drain(..) {
      if matches!(output, Output::Example) {
        findings[index]["nearest"][name] = true.into();
      }
    }
    let mut gaps = std::mem::take(&mut rule.gaps);
    rule.gap_start = 0;
    let not_in_data = std::mem::take(&mut rule.not_in_data);
    if !matches!(output, Output::Report { last: false })
      && let Some(wrong) = rule.wrong.take()
    {
      if let Some(cache) = &mut rule.cache {
        *cache = reuse::Cache::default();
      }
      return Err(wrong.code.error(format!("{}: {}", rule.section.rule.id, wrong.message)));
    }
    let text = |one: &Value, name: &str| one[name].as_str().unwrap_or_default().to_owned();
    findings.sort_by_cached_key(|one| text(one, "key"));
    gaps.sort_by_cached_key(|one| ["key", "reason", "about"].map(|name| text(one, name)));
    let mut said = json!({});
    if let Some(mut keys) = passed {
      keys.sort_unstable_by(|a, b| a.as_str().cmp(&b.as_str()));
      said["passed"] = Value::Array(keys);
      if !pass_readings.is_empty() {
        pass_readings.sort_by_cached_key(|one| text(one, "key"));
        said["pass_readings"] = pass_readings.into();
      }
    }
    if let Some(mut rows) = skipped {
      rows.sort_by_cached_key(|one| text(one, "key"));
      said["skipped"] = rows.into();
    }
    said["findings"] = Value::Array(findings);
    said["gaps"] = Value::Array(gaps);
    said["not_in_data"] = json!(not_in_data);
    if let Some(reads) = reads {
      said["reads"] = json!(reads);
    }
    Ok(said)
  })
}

/// What lies so near to a thing that the rule can have looked from there and
/// found it. After an edit, whoever read one of these judges again too. More
/// than that can be in it.
///
/// # Errors
/// Says that the rule is not open.
pub fn judge_near(number: i32, thing: i32) -> Result<Vec<i32>, String> {
  on(number, |rule| {
    let near = rule.reach.and_then(|reach| {
      with(|session| {
        let map = session.map()?;
        let thing = Thing::try_from(thing).ok()?;
        let positions = map.ecef(thing);
        // A new unlocated row can matter everywhere. Only the current
        // witness can change an answer, even in a large batch of edits.
        // Readers of an old witness already depend on its id.
        if positions.is_empty() && map.tree().unknown.get(&map.kind(thing)) == Some(&thing) {
          return Some(
            (0..map.ids.count() as Thing)
              .filter(|&t| !map.ecef(t).is_empty())
              .collect(),
          );
        }
        Some(map.tree().around(positions, reach / 1e6))
      })
    });
    Ok(near.unwrap_or_default().into_iter().map(|one| one as i32).collect())
  })
}

fn gap_code(reason: &str) -> &'static str {
  // A host can give emit_gap_said its own reason name.
  Code::gap(reason).unwrap_or(Code::HostGap).id()
}

/// A source gap retains every known occurrence even without a live owner.
pub(crate) fn source_gaps(rule: &str, first: &str, ends: &[String], reason: &str, missing: &[String]) -> Vec<Value> {
  let record = |subjects: &[&str]| {
    json!({
      "rule":rule,"key":result_key(rule, subjects.iter().copied(), []),
      "subjects":subjects,"reason":reason,"code":gap_code(reason),
      "about":missing.join(", "),"missing":missing
    })
  };
  if ends.is_empty() {
    vec![record(&[first])]
  } else {
    ends.iter().map(|end| record(&[first, end])).collect()
  }
}

/// A rejected first id gets one job, but its links can come from different
/// rows. Keep the finding of the row that supplied each occurrence.
fn schema_gaps(rule: &str, first: &str, kinds: &[u8], each: Option<usize>, omitted: &[Omitted]) -> Option<Vec<Value>> {
  let mut rows = omitted
    .iter()
    .filter(|o| o.id == first && kinds.contains(&o.kind) && !o.finding["subjects"][0].is_null());
  let owner = rows.next()?;
  let gaps = |row: &Omitted, ends: &[String]| {
    let mut gaps = source_gaps(rule, first, ends, "schema", &row.reason().1);
    for gap in &mut gaps {
      gap["cause"] = row.finding["key"].clone();
    }
    gaps
  };
  let mut pairs = Vec::new();
  if let Some(p) = each {
    for row in std::iter::once(owner).chain(rows) {
      if let Some(ends) = row.links.get(&p)
        && !ends.is_empty()
      {
        pairs.extend(gaps(row, ends));
      }
    }
  }
  Some(if pairs.is_empty() { gaps(owner, &[]) } else { pairs })
}

pub(crate) fn key_part(id: &str) -> Cow<'_, str> {
  if id.contains(['%', '/', '@', '#']) {
    Cow::Owned(
      id.replace('%', "%25")
        .replace('/', "%2F")
        .replace('@', "%40")
        .replace('#', "%23"),
    )
  } else {
    Cow::Borrowed(id)
  }
}

/// Separate judged ids from targets even when an id is empty.
pub fn result_key<'a>(
  rule: &str,
  judged: impl IntoIterator<Item = &'a str>,
  targets: impl IntoIterator<Item = &'a str>,
) -> String {
  let mut key = key_part(rule).into_owned();
  for id in judged {
    key.push('/');
    key.push_str(&key_part(id));
  }
  for (i, id) in targets.into_iter().enumerate() {
    key.push(if i == 0 { '@' } else { '/' });
    key.push_str(&key_part(id));
  }
  key
}

fn id(thing: i32) -> String {
  with(|session| session.map().map_or("", |map| map.id(thing as Thing)).to_owned())
}

fn text(number: i32) -> String {
  with(|session| session.map().map_or("", |map| map.texts.name(number as u32)).to_owned())
}

/// Nobody knows a property: of this thing, or at all.
fn missing(one: &Property, thing: i32, reason: &str, judged: i32) -> Gap {
  if one.reverse_of.is_none() && session::has_column(one.number as i32) == 0 {
    return (NOT_IN_DATA.to_owned(), one.column());
  }
  let about = if thing == judged { one.name.clone() } else { id(thing) };
  (reason.to_owned(), about)
}

/// Latitude and longitude of a place.
pub(crate) fn position(place: i32) -> Option<Value> {
  let point = with(|s| s.peek_place(place))?.position;
  Some(json!({ "lat_ndeg": point.lat_ndeg, "lon_ndeg": point.lon_ndeg }))
}

// A temporary path has no map row to draw. Snapshot its vertices
// before the next judgement, including when we keep a passing reading.
#[derive(Clone)]
struct Pin {
  at: Option<Value>,
  constructed: Option<Vec<crate::grid::GridPosition>>,
}

impl Pin {
  fn attach(self, answer: &mut Value) {
    if self.at == Some(Value::Null) {
      answer["no_place"] = true.into();
    }
    answer["at"] = self.at.unwrap_or(Value::Null);
    if let Some(points) = self.constructed {
      answer["constructed"] = json!(points);
    }
  }
}

// Keep Some(null) distinct from a failed lookup, including when replaying a
// pass as a finding. Only the subjects in the key decide the default, never
// extra names.
fn pin(first: i32, second: i32, emitted: Option<Target<'_>>, place: i32) -> Option<Value> {
  if place >= 0 {
    return position(place);
  }
  // A default pin must not turn an independent measurement into a drawing read.
  with(|s| {
    let map = s.map()?;
    if !map.without_geometry(first as Thing) {
      let p = map.position(first as Thing, 0).ok()?;
      return Some(json!({"lat_ndeg":p.lat_ndeg, "lon_ndeg":p.lon_ndeg}));
    }
    ((second == -1 || map.without_geometry(second as Thing))
      && emitted.is_none_or(|(target, _)| map.without_geometry(target.other as Thing)))
    .then_some(Value::Null)
  })
}

impl Rule {
  fn new(schema: Arc<Schema>, section: Section, source: &str) -> Result<Self, String> {
    let rule = &section.rule;
    let unit = rule.unit(&schema)?;
    let reach = rule.reach(&schema)?;
    let kinds = schema.below(&rule.kind)?;
    let link = match &rule.link {
      None => None,
      Some(name) => {
        let one = schema
          .properties
          .iter()
          .find(|one| one.of == rule.kind && one.name == *name);
        let one = one.or_else(|| schema.of(*kinds.first()?).find(|one| one.name == *name));
        let one = one.filter(|one| !one.link.is_empty());
        let one = one.ok_or_else(|| format!("{}.{name} is no link", rule.kind))?;
        // They are the same links, and a finding names each from its own side.
        if let Some(turned) = &one.reverse_of {
          return Err(format!(
            "{}.{name} turns {turned} around. Judge the links of {turned}",
            rule.kind
          ));
        }
        Some(Link {
          number: one.number,
          to: one.to.clone(),
          at_least: i32::try_from(one.at_least).unwrap_or(i32::MAX),
        })
      }
    };
    let ends = link.iter().flat_map(|link| &link.to);
    let judged: Vec<u8> = kinds.iter().chain(ends).copied().collect();
    let own = Settings::of(&schema, rule, &unit, &judged)?;
    Ok(Self {
      settings: own.clone(),
      own,
      drawn: None,
      met: Met::default(),
      reach,
      unit,
      kinds,
      link,
      schema,
      section,
      source: source.to_owned(),
      cache: None,
      now: None,
      map_epoch: 0,
      ends: Vec::new(),
      shown: Object::new(),
      shown_lines: BTreeMap::new(),
      passed: None,
      skipped: None,
      pass_readings: Vec::new(),
      findings: Vec::new(),
      example_values: Vec::new(),
      example_nearest: Vec::new(),
      gaps: Vec::new(),
      gap_start: 0,
      not_in_data: BTreeMap::new(),
      reads: None,
      trace: None,
      wrong: None,
      edges: BTreeMap::new(),
    })
  }

  /// Take a newer file, and lay a profile on top.
  fn lay(&mut self, newer: Option<&Section>, profile: &str) -> Result<(), String> {
    let ends = self.link.iter().flat_map(|link| &link.to);
    let judged: Vec<u8> = self.kinds.iter().chain(ends).copied().collect();
    if let Some(newer) = newer {
      self.settings = Settings::of(&self.schema, &newer.rule, &self.unit, &judged)?;
    }
    if !profile.is_empty() {
      self
        .settings
        .lay(&self.schema, &self.section, &self.unit, &judged, profile)?;
    }
    Ok(())
  }

  /// The map of one of its examples is open from now on.
  pub fn draws(&mut self, map: i32) {
    self.drawn = Some(map);
  }

  /// Whether the open map is one of its examples.
  fn is_drawn(&self) -> bool {
    self.drawn.is_some_and(|map| with(|session| session.selected()) == map)
  }

  /// What holds on the open map.
  pub(crate) fn holds(&self) -> &Settings {
    if self.is_drawn() { &self.own } else { &self.settings }
  }

  fn collect_number_error(&mut self) {
    if let Some((slot, problem)) = with(|s| s.call.number_error) {
      let name = self.section.rule.numbers.get(slot as usize);
      self.wrong.get_or_insert_with(|| {
        let name = name.map_or_else(|| format!("slot {slot}"), |n| n.name.clone());
        Code::Additional.error(format!("{problem} for the additional reading {name}"))
      });
    }
  }

  fn finish(&mut self) {
    if self.now.is_some() {
      self.collect();
      with(session::Session::clear);
      self.now = None;
    }
  }

  /// Keep what was read, and whether it looked too far, before the next
  /// judgement forgets it.
  fn collect(&mut self) {
    if self.now.is_none() {
      return;
    }
    self.collect_number_error();
    with(|session| {
      if let Some(wrong) = session.wrong_look() {
        self.wrong.get_or_insert(wrong);
      }
      if let Some(reads) = &mut self.reads {
        reads.extend(session.touched());
      }
      if !session.call.skipped.is_empty()
        && let Some((first, _)) = self.now
      {
        session.call.skipped.sort_unstable();
        session.call.skipped.dedup();
        if let Some(map) = session.map() {
          let later = map.id(first as Thing);
          let rule = &self.section.rule.id;
          for &owner in &session.call.skipped {
            let earlier = map.id(owner);
            self.gaps.push(json!({
              "rule":rule, "key":result_key(rule, [earlier], [later]), "subjects":[earlier, later],
              "reason":"owner_not_selected", "code":Code::OwnerNotSelected.id(), "about":earlier,
            }));
          }
        }
      }
      if !session.call.emitted.is_empty() {
        session.call.emitted.clear();
        self
          .wrong
          .get_or_insert_with(|| Code::InvalidEmission.error("the host did not finish the emitted measurements"));
      }
    });
  }

  fn read_gap(&self, read: Unknown, local: bool) -> Result<Gap, String> {
    let Unknown {
      reason,
      about,
      subject,
      property,
    } = read;
    let (reason, about, subject, property) = if reason == SAID {
      let said = with(|session| session.reason(subject));
      let said = said.ok_or("the rule hands on a reason that nobody gave")?;
      (said.reason, said.about, said.subject, said.property)
    } else if local && about == A_PROPERTY {
      let (kind, name) = self
        .section
        .properties
        .get(property as usize)
        .ok_or("unknown property in emission")?;
      let property = self
        .schema
        .properties
        .iter()
        .find(|p| &p.of == kind && &p.name == name)
        .ok_or("unknown property in emission")?;
      (reason, about, subject, property.number as i32)
    } else {
      (reason, about, subject, property)
    };
    let (first, _) = self.now.ok_or("a gap without a judgement")?;
    let why = reason_of(reason).ok_or("the rule gives a reason that there is not")?;
    let gap = match about {
      A_TEXT => {
        let own = ABSENT.checked_sub(subject).and_then(|at| usize::try_from(at).ok());
        let own = own.and_then(|at| self.section.texts.get(at)).cloned();
        let text = own
          .or_else(|| with(|session| session.map()?.texts.get(subject as u32).map(str::to_owned)))
          .ok_or("the rule gives a text that there is not")?;
        (why.to_owned(), text)
      }
      A_THING => {
        let name = with(|session| session.map()?.known_id(subject as Thing).map(str::to_owned))
          .ok_or("the rule has no verdict on something that there is not")?;
        (why.to_owned(), name)
      }
      A_PROPERTY
        if with(|session| {
          session
            .map()
            .is_some_and(|map| map.known_id(subject as Thing).is_some())
        }) =>
      {
        let property = usize::try_from(property)
          .ok()
          .and_then(|number| self.schema.properties.get(number));
        let property = property.ok_or("the rule misses a property that there is not")?;
        if let Some(trace) = self.focus() {
          trace.missing(subject, &property.name);
        }
        missing(property, subject, why, first)
      }
      _ => return Err("the rule has no verdict on something that there is not".to_owned()),
    };
    Ok(gap)
  }

  fn finish_emission(&mut self, mut one: Emission) -> Result<i32, String> {
    if let Some(failure) = one.gap {
      let gap = match failure {
        Failure::Read(read) => self.read_gap(read, true)?,
        Failure::Said(reason, about) => (reason, about),
      };
      let (first, _) = self.now.ok_or("a gap without a judgement")?;
      if self.saving() {
        self.save(reuse::Saved::Unknown {
          gap: gap.clone(),
          named: one.named.clone(),
          target: Some(one.target.clone()),
          cause: one.cause.clone(),
        });
      }
      self.record_gap(first, gap, Some((&one.target, &one.named)), one.cause, None);
      return Ok(2);
    }
    self.shown.clear();
    self.shown_lines.clear();
    with(|s| {
      if let Some(pins) = &mut s.call.example_pins {
        pins.shown.clear();
      }
    });
    for (label, place) in one.shown.drain(..) {
      let name = match label {
        Label::Index(i) => self
          .section
          .labels
          .get(i as usize)
          .cloned()
          .ok_or("unknown label in emit")?,
        Label::Said(name) => name,
      };
      self.show(name, place)?;
    }
    with(|s| {
      s.call.local_search = one.local_search;
      s.call.numbers = one.numbers;
      s.call.bound = one.bound;
    });
    self.measured(
      one.value.ok_or("missing emission")?,
      one.place,
      Some((&one.target, &one.named)),
    )
  }

  /// Something else is judged now.
  fn turn(&mut self, first: i32, second: i32) {
    self.collect();
    self.shown.clear();
    self.shown_lines.clear();
    self.gap_start = self.gaps.len();
    self.now = Some((first, second));
    if let Some(trace) = &mut self.trace {
      trace.turn(&with(|s| Self::key(s, &self.section.rule.id, first, second, None)));
    }
    self.ends.clear();
    let numbers = self.holds().slots();
    self.map_epoch = with(|session| {
      session.start(first, second);
      let example = self.drawn == Some(session.selected());
      session.call.decision = self.section.rule.limit.is_none();
      session.call.optional_drawings = self.section.requires_optional_drawings;
      // A 0.1.0 module may have a passing example with unlocated neighbours.
      // Check it as built so it still loads. Repair every actual map.
      session.call.legacy_example = !session.call.optional_drawings && example;
      if example {
        session.call.example_pins = Some(Box::default());
      }
      session.look(self.reach);
      session.emission_format(self.unit.of.is_empty(), self.section.labels.len());
      session.call.numbers.extend(numbers.iter().map(|n| {
        if n.stricter == 0 {
          (
            Slot::Input,
            n.value.map(|v| crate::rows::whole(v as f64 * n.unit.factor)),
          )
        } else if n.unit.of.is_empty() {
          (Slot::Count, None)
        } else {
          (Slot::Quantity, None)
        }
      }));
      session.map_epoch()
    });
  }

  /// Whether the open map is one for this rule.
  fn fits(&self) -> Result<(), &'static str> {
    match with(|session| session.map().map(|map| map.schema.digest == self.schema.digest)) {
      Some(true) => Ok(()),
      Some(false) => Err("the open map has another schema"),
      None => Err("no map is open"),
    }
  }

  fn blocked(&mut self) -> bool {
    let Some((reason, about)) = with(|s| {
      s.finish_places();
      s.call.blocked.clone()
    }) else {
      return false;
    };
    let Some((first, _)) = self.now else { return false };
    let gap = (reason.to_owned(), about);
    // This may be an exception lookup. Another profile may never read it.
    self.note(first, gap, None);
    true
  }

  fn begin(&mut self, thing: i32) -> i32 {
    if let Err(wrong) = self.fits() {
      self.wrong.get_or_insert_with(|| Code::Bind.error(wrong));
      return -1;
    }
    let rejected = with(|s| {
      let map = s.map()?;
      if map.kind(thing as Thing) != crate::map::NOT_HERE {
        return None;
      }
      // Reuse this lookup for selections. An absent number without a named
      // rejection has neither a measurement nor a schema gap.
      let gaps = map.ids.get(thing as Thing).and_then(|id| {
        schema_gaps(
          &self.section.rule.id,
          id,
          &self.kinds,
          self.link.as_ref().map(|l| l.number),
          &map.omitted,
        )
      });
      gaps.or_else(|| s.call.selection.is_some().then(Vec::new))
    });
    if let Some(gaps) = rejected {
      if gaps.is_empty() {
        return 0;
      }
      self.turn(thing, NOTHING);
      self.gaps.extend(gaps);
      return 0;
    }
    let Some((number, at_least)) = self.link.as_ref().map(|link| (link.number, link.at_least)) else {
      return 1;
    };
    self.turn(thing, NOTHING);
    // Each occurrence is its own judgement. A missing end must not
    // invalidate a different pair, unlike a rule counting the whole list.
    let count = with(|s| Some(s.map()?.links(thing as Thing, number)?.len() as i32)).unwrap_or(NOTHING);
    if count >= at_least {
      return count;
    }
    // Nobody knows where it leads, which is not the same as nowhere.
    let gap = missing(&self.schema.properties[number], thing, MISSING_LINK, thing);
    self.unless_off(thing, gap);
    0
  }

  fn at(&mut self, thing: i32, at: i32) -> i32 {
    let mut other = NOTHING;
    if let Some(link) = &self.link {
      let number = link.number as i32;
      self.turn(thing, NOTHING);
      other = with(|s| {
        s.map()?
          .links(thing as Thing, number as usize)?
          .get(at as usize)
          .copied()
      })
      .map_or(NOTHING, |t| t as i32);
      let there = session::kind(other);
      let fits = u8::try_from(there).is_ok_and(|kind| self.link.as_ref().is_some_and(|link| link.to.contains(&kind)));
      if !fits {
        self.turn(thing, other);
        let (reason, about, cause) = with(|s| {
          s.map()
            .expect("selected map")
            .link_failure(thing as Thing, number as usize, other as Thing)
        });
        self.look_up(&[thing], thing);
        if !self.blocked() && !self.is_off() {
          self.record_gap(thing, (reason.into(), about), None, cause, None);
        }
        return NEXT;
      }
    }
    self.turn(thing, other);
    self.look_up(&[thing, other], thing);
    if self.blocked() || self.is_off() || (self.cache.is_some() && self.replay()) {
      return NEXT;
    }
    other
  }

  /// What holds for these things, for the measurement that comes.
  fn look_up(&mut self, things: &[i32], judged: i32) {
    // Keep the same allocation across jobs. Looking up one end does
    // not depend on which exceptions were met at the previous one.
    self.ends.clear();
    for &thing in things.iter().filter(|&&thing| thing >= 0) {
      let (end, met) = self.end(thing, judged);
      self.ends.push(end);
      self.meets(met);
    }
    if self.trace.is_some() {
      self.explain_absence(self.is_off());
    }
  }

  /// These exceptions said something on the open map.
  fn meets(&mut self, met: impl IntoIterator<Item = (usize, Option<usize>)>) {
    if self.is_drawn() {
      return;
    }
    let map = with(|s| s.map_stamp());
    if self.met.map != map {
      self.met = Met {
        map,
        all: MetThere::new(),
      };
    }
    for (at, off) in met {
      let before = self.met.all.entry(at).or_insert(off);
      *before = before.and(off);
    }
  }

  /// Whether the rule holds for none of them, whatever nobody knows.
  fn is_off(&self) -> bool {
    self.ends.iter().all(|end| end.can.iter().all(Option::is_none))
  }

  /// Note that there is no verdict, if the rule holds there at all.
  fn unless_off(&mut self, thing: i32, gap: Gap) {
    self.look_up(&[thing], thing);
    if !self.blocked() && !self.is_off() {
      self.note(thing, gap, None);
    }
  }

  fn note(&mut self, thing: i32, gap: Gap, emitted: Option<Target<'_>>) {
    self.record_gap(thing, gap, emitted, None, None);
  }

  fn record_gap(
    &mut self,
    thing: i32,
    (reason, about): Gap,
    emitted: Option<Target<'_>>,
    cause: Option<String>,
    missing_pin: Option<Pin>,
  ) {
    if reason == NOT_IN_DATA && emitted.is_none() {
      if self.focus().is_some() {
        let (key, subjects) = self.identity(thing, self.now.map_or(NOTHING, |n| n.1), None);
        self.explain_gap(
          None,
          Some(json!({"key":key,"subjects":subjects,"reason":reason,"code":gap_code(&reason),"about":about})),
        );
      }
      *self.not_in_data.entry(about).or_default() += 1;
      return;
    }
    let second = self.now.map_or(NOTHING, |now| now.1);
    let (key, subjects) = self.identity(thing, second, emitted);
    let mut gap = json!({
      "rule": self.section.rule.id, "key": key, "subjects": subjects,
      "reason": reason, "about": about,
    });
    if let Some(pin) = missing_pin
      && !self.shown.is_empty()
    {
      gap["shown"] = std::mem::take(&mut self.shown).into();
      if let Some(points) = pin.constructed {
        gap["constructed"] = json!(points);
      }
    }
    let cause = with(|s| {
      cause.or_else(|| s.cause()).or_else(|| {
        if !matches!(reason.as_str(), "missing_thing" | "unknown_incoming") {
          return None;
        }
        let m = s.map()?;
        let t = m.ids.find(&about)?;
        Some(m.omission(t)?.finding["key"].as_str()?.to_owned())
      })
    });
    let reason = if let Some(cause) = cause {
      gap["cause"] = cause.into();
      gap["reason"] = "schema".into();
      "schema"
    } else {
      &reason
    };
    gap["code"] = gap_code(reason).into();
    // A shared search records one gap under the parent key. An explanation
    // for any affected target needs that gap too, even after deduplication.
    if let Some(trace) = self.focus()
      && trace.pending.is_some()
      && trace.key != key
    {
      self.explain_gap(emitted, Some(gap.clone()));
    }
    // An identical reason can arrive twice within one call. A repeated link
    // is a separate call. Emissions already have distinct targets.
    if emitted.is_some() || !self.gaps[self.gap_start..].contains(&gap) {
      if self.trace.is_some() {
        self.explain_gap(emitted, None);
      }
      self.gaps.push(gap);
    }
  }

  /// The key names the judgement. Extra names are for readers only.
  fn key(session: &session::Session, rule: &str, first: i32, second: i32, emitted: Option<Target<'_>>) -> String {
    let name = |thing| session.map().map_or("", |map| map.id(thing));
    let judged = [first, second]
      .into_iter()
      .filter(|&t| t >= 0)
      .map(|t| name(t as Thing));
    let target = emitted.map(|(other, _)| name(other.other as Thing));
    let mut key = result_key(rule, judged, target);
    if let Some(station) = emitted.and_then(|(target, _)| target.station.as_ref()) {
      key.push('#');
      key.push_str(&station.key);
    }
    key
  }

  fn identity(&self, first: i32, second: i32, emitted: Option<Target<'_>>) -> (String, Vec<String>) {
    with(|session| {
      let key = Self::key(session, &self.section.rule.id, first, second, emitted);
      let name = |thing| session.map().map_or("", |map| map.id(thing));
      let named = emitted.map_or(session.named(), |(_, named)| named);
      let subjects = named.iter().map(|&t| name(t).to_owned()).collect();
      (key, subjects)
    })
  }

  fn pin_evidence(&self, first: i32, second: i32, emitted: Option<Target<'_>>, place: i32) -> Pin {
    let at = pin(first, second, emitted, place);
    let constructed = with(|s| {
      // A shown witness never supplies the pin. Keep its route on both
      // an unpinned finding and a gap caused by a missing default pin.
      let line = if place < 0 && at.as_ref().is_none_or(Value::is_null) {
        *self.shown_lines.values().next()?
      } else {
        s.place(place)?.thing
      };
      Some(s.map()?.made.extended(line)?.positions.clone())
    });
    Pin { at, constructed }
  }

  /// A finding shows this place too.
  pub fn show(&mut self, label: String, place: i32) -> Result<(), String> {
    let Some(at) = position(place) else {
      if with(|s| s.missing_place(place)) {
        return Ok(());
      }
      return Err(format!("{label:?} is shown at no place"));
    };
    let line = with(|s| {
      if let Some(pins) = &mut s.call.example_pins {
        pins.shown.insert(label.clone(), place);
      }
      let thing = s.place(place)?.thing;
      s.map()?.made.extended(thing).map(|_| thing)
    });
    if let Some(line) = line {
      self.shown_lines.insert(label.clone(), line);
    } else {
      self.shown_lines.remove(&label);
    }
    self.shown.insert(label, at);
    Ok(())
  }

  fn measured(&mut self, value: session::Outcome, place: i32, emitted: Option<Target<'_>>) -> Result<i32, String> {
    if self.saving() {
      let (first, second) = self.now.ok_or("nothing is judged")?;
      let at = self.pin_evidence(first, second, emitted, place);
      let (named, numbers) = with(|s| {
        let names = emitted.map_or(s.named(), |(_, named)| named);
        (names.to_vec(), s.call.numbers.clone())
      });
      self.save(reuse::Saved::Reading {
        bound: with(|s| s.call.bound.clone().map(Box::new)),
        search: with(|s| (s.call.unlocated, s.call.local_search)),
        target: emitted.map(|(target, _)| target.clone()),
        value,
        at,
        named,
        numbers,
        shown: self.shown.clone(),
      });
    }
    self.resolve(value, place, None, emitted)
  }

  #[inline]
  fn readings<'a>(
    rule: &'a crate::rule::Declared,
    unit: &'a Unit,
    own: &'a Settings,
    value: Option<f64>,
  ) -> Result<Vec<verdict::Reading<'a>>, String> {
    let mut readings = Vec::new();
    let limit = rule.limit.as_ref().ok_or("a decision cannot return a reading")?;
    let primary = (
      &limit.name,
      unit,
      limit.stricter,
      limit.break_at,
      own.exact,
      limit.round_to.as_ref(),
      own.limit.ok_or("missing limit")?,
      own.end(&own.upper),
      value,
    );
    let others = own
      .slots()
      .iter()
      .enumerate()
      .filter(|(_, n)| n.stricter != 0)
      .map(|(at, n)| {
        (
          &n.name,
          &n.unit,
          n.stricter,
          n.break_at,
          n.exact.unwrap_or_default(),
          n.round_to.as_ref(),
          n.value.unwrap_or_default() as f64,
          own.end(&n.upper),
          with(|s| s.call.numbers.get(at).and_then(|n| n.1)),
        )
      });

    for (name, unit, direction, break_at, exact, step, default, upper, reading) in
      std::iter::once(primary).chain(others)
    {
      let raw = if value.is_none() {
        0.
      } else {
        reading.ok_or_else(|| format!("missing measurement for {name}. Supply it with also"))?
      };
      let scale = if exact { unit.factor } else { 1. };
      let value = if exact {
        raw
      } else {
        crate::rule::Step::rounded(step, raw, unit.factor)
      };
      if !value.is_finite() || (value / scale).abs() >= crate::rows::TOO_LARGE {
        return Err(format!("it measured {raw}, which is no number that one can compare"));
      }
      readings.push(verdict::Reading {
        name,
        unit: &unit.name,
        direction,
        break_at,
        upper: upper.map(|n| (n.name.as_str(), n.value.unwrap_or_default() as f64)),
        default,
        exact,
        step: crate::rule::Step::size(step),
        scale,
        value,
      });
    }
    Ok(readings)
  }

  fn resolve(
    &mut self,
    outcome: Outcome,
    place: i32,
    saved: Option<Pin>,
    emitted: Option<Target<'_>>,
  ) -> Result<i32, String> {
    let (first, second) = self.now.ok_or("it measured something, and nothing is judged")?;
    let drawn = self.is_drawn();
    let own = if drawn { &self.own } else { &self.settings };
    let rule = &self.section.rule;
    let readings = match outcome {
      Outcome::Reading(value) => Self::readings(rule, &self.unit, own, Some(value))?,
      _ => Vec::new(),
    };
    let checking =
      drawn && !readings.is_empty() && (!own.numbers.is_empty() || rule.limit.as_ref().is_some_and(|l| l.break_at));
    let (bound, unlocated, local) = with(|s| (s.call.bound.take(), s.call.unlocated, s.call.local_search));
    if bound.as_ref().is_some_and(|b| b.at_horizon) && self.section.bound_horizon().is_none() {
      return Err("declare the horizon on the rule".into());
    }
    let mut verdict = if readings.is_empty() {
      if bound.is_some() {
        return Err("only readings can have bounds".into());
      }
      self.decide(outcome)?
    } else {
      self.verdict(&readings, bound.as_ref()).map(|b| b.map(Violation::Limit))
    };
    // A search outside a callback belongs to the judgement as a
    // whole. Coalesce its missing evidence across passing emissions.
    let mut gap_target = emitted;
    if matches!(verdict, Ok(None))
      && let Some(missing) = unlocated.or(local)
    {
      verdict = Err(("missing_value".into(), id(missing as i32)));
      if unlocated.is_some() {
        gap_target = None;
      }
    }
    // Only a finding needs a pin. A rule with independent evidence can
    // still prove a pass or point at another place on the map.
    let pin = if matches!(verdict, Ok(Some(_))) {
      let pin = saved.unwrap_or_else(|| self.pin_evidence(first, second, emitted, place));
      if self.section.requires_optional_drawings
        && pin.at.is_none()
        && place < 0
        && let Some(name) = with(|s| {
          let map = s.map()?;
          let p = &map.schema.properties[map.drawing_property(first as Thing)?];
          (!p.required).then(|| p.name.clone())
        })
      {
        verdict = Err(("missing_value".into(), name));
      }
      Some(pin)
    } else {
      None
    };
    let evidence = if !readings.is_empty() && self.trace.is_some() {
      self.explain_comparison(&readings, bound.as_ref(), &verdict, place, emitted)
    } else {
      None
    };
    let show_mode = readings.iter().any(verdict::Reading::needs_detail);
    if checking {
      for (slot, reading) in readings.iter().enumerate() {
        let defaults =
          |h: Held| h.limit == Some(reading.default) && h.upper.map(|(v, _)| v) == reading.upper.map(|(_, v)| v);
        let pass = matches!(verdict, Ok(None))
          && self
            .ends
            .iter()
            .any(|e| e.choices(slot).iter().all(|v| v.is_some_and(defaults)));
        let fail = matches!(&verdict, Ok(Some(Violation::Limit(b))) if b.certain && b.slot == slot && defaults(b.held));
        let first = (
          reading.name,
          (reading.count() - reading.default) * f64::from(reading.direction),
        );
        let second = reading.upper.map(|(name, limit)| (name, limit - reading.count()));
        for (name, distance) in std::iter::once(first).chain(second) {
          let at_edge = if reading.exact {
            // A drawing can move across equality. Test each side within
            // one named unit, and always require the actual verdict.
            pass && (-1.0..=0.0).contains(&distance) || fail && (0.0..=1.0).contains(&distance)
          } else {
            // Both endpoints are on the grid. Subtraction of displayed
            // decimals such as 100.1 and 100 can lose the exact step.
            let steps = crate::rows::whole(distance / reading.step);
            let first_failure = if reading.break_at { 0. } else { 1. };
            pass && steps == first_failure - 1. || fail && steps == first_failure
          };
          if at_edge {
            self.edges.entry(name.to_owned()).or_default()[usize::from(fail)] = true;
          }
        }
      }
    }
    if let Some(evidence) = evidence
      && let Some(trace) = &mut self.trace
    {
      if verdict.is_err() {
        trace.pending = Some(evidence);
      } else {
        trace.answers.push(evidence);
      }
    }
    let breach = match verdict {
      Err(gap) => {
        self.record_gap(first, gap, gap_target, None, pin);
        return Ok(2);
      }
      Ok(None) => {
        if let Outcome::Skip(index) = outcome {
          self.record_skip(first, second, emitted, index);
          return Ok(0);
        }
        if !drawn && let Some(passed) = &mut self.passed {
          let key = with(|s| Self::key(s, &self.section.rule.id, first, second, emitted));
          if show_mode {
            self
              .pass_readings
              .push(Self::passing(&self.ends, &key, &readings, bound.as_ref()));
          }
          passed.push(Value::String(key));
        }
        if matches!(outcome, Outcome::Pass) {
          self.explain_decision(emitted, "pass", None, None);
        }
        return Ok(0);
      }
      Ok(Some(breach)) => breach,
    };
    let pin = pin.expect("a breach has a pin decision");
    if pin.at.is_none() {
      return Err(format!("{} has no place, so say where the finding points", id(first)));
    }
    let (key, subjects) = self.identity(first, second, emitted);
    // Reserve the 0.1.0 slot for "at" before Pin::attach fills it.
    let mut finding = json!({
      "key":key, "rule":rule.id, "version":rule.version, "subjects":subjects, "at":null
    });
    let mut example_base = None;
    let mut direction = None;
    match breach {
      Violation::Decision(index, severity) => {
        self.explain_decision(emitted, "finding", Some(index), Some((&pin, place >= 0)));
        finding["reason"] = self.section.texts[index].clone().into();
        finding["severity"] = severity.name().into();
      }
      Violation::Limit(breach) => {
        let held = breach.held;
        let reading = &readings[breach.slot];
        example_base = (drawn && reading.exact).then_some(reading.value);
        let (name, unit, count) = (
          reading.name.to_owned(),
          reading.unit.to_owned(),
          verdict::number(reading.count()),
        );
        let source = |by: Option<usize>| by.map_or_else(|| json!({}), |at| json!(self.holds().exceptions[at].place));
        let mut limit = json!({
          "name":name, "certain":breach.certain, "alternatives":breach.alternatives,
          "value":held.threshold() as i64, "where":source(held.by),
        });
        if show_mode {
          limit["comparison"] = reading.comparison().into();
        }
        if reading.step != 1. {
          limit["round_to"] = verdict::number(reading.step);
        }
        if reading.break_at {
          limit["break_at"] = json!(true);
        }
        if let Some((value, by)) = held.upper {
          limit["upper"] = json!({"name":reading.upper.map(|(n,_)|n),"value":value as i64,"where":source(by)});
        }
        self.meets(
          held
            .by
            .into_iter()
            .chain(held.upper.and_then(|(_, by)| by))
            .map(|at| (at, None)),
        );
        finding["measured"] = count;
        finding["unit"] = unit.into();
        finding["severity"] = held.severity.name().into();
        finding["limit"] = limit;
        if breach.slot == 0 {
          direction = bound.map(|b| b.direction);
        }
      }
    }
    finding["shown"] = std::mem::take(&mut self.shown).into();
    pin.attach(&mut finding);
    if let Some(direction) = direction {
      finding["bound"] = if direction == 1 { "lower" } else { "upper" }.into();
    }
    if drawn {
      with(|s| {
        if let Some(pins) = &mut s.call.example_pins {
          pins.shown.insert(String::new(), place);
          for (name, handle) in std::mem::take(&mut pins.shown) {
            if pins.nearest.binary_search(&handle).is_ok() {
              self.example_nearest.push((self.findings.len(), name));
            }
          }
        }
      });
    }
    if let Some(base) = example_base {
      self.example_values.push((self.findings.len(), base));
    }
    self.findings.push(finding);
    Ok(1)
  }

  /// Which of two broken limits is told: the worse one, then the stricter one,
  /// then the one whose place has the lower name.
  fn before(&self, one: &Held, other: &Held, direction: i8) -> bool {
    let place = |held: &Held| {
      let place = held.by.map(|at| &self.holds().exceptions[at].place);
      let place = place.filter(|place| !place.is_empty());
      place.map_or("*".to_owned(), |place| {
        place
          .values()
          .map(|value| match value {
            Answer::Text(s) => s.as_str(),
            Answer::None => "false",
          })
          .collect::<Vec<_>>()
          .join(",")
      })
    };
    let stricter = (one.threshold() - other.threshold()) * f64::from(direction);
    let worse = one.severity.cmp(&other.severity);
    worse.is_gt() || worse.is_eq() && (stricter < 0.0 || (stricter == 0.0 && place(one) < place(other)))
  }

  /// What can hold for a thing: one, unless nobody knows where it is. And the
  /// exceptions that say something there for certain.
  fn end(&self, thing: i32, judged: i32) -> (End, MetThere) {
    let holds = self.holds();
    let mut unknown = Vec::new();
    // One list for each property, the innermost place last, and several of
    // these if nobody knows a property.
    let mut places: Vec<Vec<Vec<Option<Answer>>>> = vec![Vec::new()];
    for name in &holds.limits_by {
      let kind = u8::try_from(session::kind(thing)).unwrap_or(crate::map::NOT_HERE);
      let property = self.schema.of(kind).find(|one| one.name == *name);
      let (known, gap) = self.values(thing, property, judged);
      if let Some(trace) = self.focus()
        && let Some(p) = property
      {
        trace.selector(thing, name, &known, gap.as_ref(), p.holds == "bool");
      }
      // What nobody knows can be any place that an exception names. It goes
      // behind the inner ones, which are known.
      let mut can = vec![[&[None], &known[..]].concat()];
      if let Some((gap, property)) = gap.zip(property) {
        let named = holds.exceptions.iter().filter_map(|one| one.place.get(name));
        let mut named: BTreeSet<&Answer> = named.collect();
        // An unknown parent can add an outer place, but cannot undo
        // a known direct link. Only the direct link can be absent.
        if !known.is_empty() || !property.can_be_none() {
          named.remove(&Answer::None);
        }
        // Kinds can have different choices under the same name. An
        // unnamed choice or an explicit null can still take the default.
        if property.holds == "bool" && !property.optional && named.len() == 2 {
          can.clear();
        }
        if let Some(choices) = &property.choices {
          named.retain(|value| match value {
            Answer::Text(s) => choices.contains(s),
            Answer::None => true,
          });
          if named.len() == choices.len() + usize::from(property.optional) {
            can.clear();
          }
        }
        let named = named.into_iter().cloned().map(Some);
        let named = named.filter(|one| !known.contains(one));
        can.extend(named.map(|one| [&[None, one], &known[..]].concat()));
        if can.len() > 1 {
          unknown.push(verdict::Selector {
            gap,
            prefixes: places.len(),
            choices: can.len(),
          });
        }
      }
      let with = |before: &Vec<_>, one: &Vec<_>| [&before[..], std::slice::from_ref(one)].concat();
      places = places
        .iter()
        .flat_map(|before| can.iter().map(move |one| with(before, one)))
        .collect();
    }
    if let Some(trace) = self.focus() {
      trace.end(self, thing, &places);
    }
    let (can, met): (Vec<_>, Vec<_>) = places.iter().map(|places| holds_at(holds, None, places)).unzip();
    let in_all = met.into_iter().reduce(|one, other| {
      let both = |(at, off): (usize, Option<usize>)| Some((at, off.and(*other.get(&at)?)));
      one.into_iter().filter_map(both).collect()
    });
    let more = holds
      .slots()
      .iter()
      .filter(|n| n.stricter != 0)
      .map(|n| places.iter().map(|p| holds_at(holds, Some(n), p).0).collect())
      .collect();
    (End { can, more, unknown }, in_all.unwrap_or_default())
  }

  /// What an exception can name for a property of a thing, the innermost last.
  /// And why nobody knows all of it: what is missing lies around the rest.
  fn values(&self, thing: i32, property: Option<&Property>, judged: i32) -> (Vec<Option<Answer>>, Option<Gap>) {
    let Some(one) = property else {
      return (Vec::new(), None);
    };
    if one.holds == "bool" {
      let value = session::number_of(thing, one.number as i32);
      return if value.is_nan() {
        (Vec::new(), Some(missing(one, thing, MISSING_VALUE, judged)))
      } else if value.is_infinite() {
        (Vec::new(), None)
      } else {
        (vec![Some(Answer::Text((value != 0.0).to_string()))], None)
      };
    }
    if one.link.is_empty() {
      return match session::text_of(thing, one.number as i32) {
        -1 => (Vec::new(), Some(missing(one, thing, MISSING_VALUE, judged))),
        -2 => (vec![Some(Answer::None)], None),
        found => (vec![Some(Answer::Text(text(found)))], None),
      };
    }
    // What it is a part of, and what that is a part of in turn.
    let (mut up, mut gap) = (Vec::new(), None);
    let (mut here, mut property) = (thing, one);
    loop {
      let count = session::link_count(here, property.number as i32);
      let parent = if count > 0 {
        session::link_at(here, property.number as i32, 0)
      } else {
        NOTHING
      };
      if let Some(trace) = self.focus() {
        trace.parent(here, &property.name, count, parent);
      }
      match count {
        ..0 => {
          gap = Some(missing(property, thing, MISSING_LINK, judged));
          break;
        }
        0 if up.is_empty() && one.optional => return (vec![Some(Answer::None)], None),
        0 => break,
        _ => here = parent,
      }
      if here < 0 || up.contains(&here) {
        break;
      }
      up.push(here);
      let Ok(kind) = u8::try_from(session::kind(here)) else {
        break;
      };
      let Some(next) = self.schema.parent_link(kind) else {
        break;
      };
      property = next;
    }
    (
      up.into_iter().rev().map(|one| Some(Answer::Text(id(one)))).collect(),
      gap,
    )
  }
}
