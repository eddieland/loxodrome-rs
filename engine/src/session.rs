//! Thread-local maps and the numeric calls shared with WebAssembly.
//!
//! Use [`with`] only to borrow one [`Session`]. Return before calling
//! a free function that borrows it again. Re-entry panics. Keep map
//! handles on this thread. Places, lists, profiles and readings last
#![doc = include_str!("docs/session-overview.md")]

mod views;
pub use views::*;
mod along;
mod geometry;
mod texts;

use std::cell::RefCell;
use std::collections::{BTreeMap, HashSet};

pub use self::along::*;
pub use self::geometry::*;
pub use self::texts::*;
use crate::made;
use crate::map::{Map, TEXT_EMPTY, TEXT_UNKNOWN, Thing};
use crate::measure::{Home, Place, drawn_at, holds, length_um, nearest, size_m2};

/// No such thing or place.
const NOTHING: i32 = -1;

/// What was measured, by number. Numbers go on from one judgement to the next,
/// so an old one finds nothing, and not something else.
struct Shelf<T> {
  first: i32,
  all: Vec<T>,
}

impl<T> Default for Shelf<T> {
  fn default() -> Self {
    Self {
      first: 0,
      all: Vec::new(),
    }
  }
}

impl<T> Shelf<T> {
  fn end(&self) -> i32 {
    self.first + self.all.len() as i32
  }
  fn put(&mut self, one: T) -> i32 {
    if self.end() == i32::MAX {
      return NOTHING;
    }
    self.all.push(one);
    self.end() - 1
  }
  fn get(&self, number: i32) -> Option<&T> {
    self.all.get(usize::try_from(number.checked_sub(self.first)?).ok()?)
  }
  fn get_mut(&mut self, number: i32) -> Option<&mut T> {
    self.all.get_mut(usize::try_from(number.checked_sub(self.first)?).ok()?)
  }
  fn clear(&mut self) {
    self.first = self.end();
    self.all.clear();
  }
}

/// All maps of a thread, and the shelves of what is judged now.
#[derive(Default)]
pub struct Session {
  maps: Vec<Option<Map>>,
  revision: u64,
  /// Map switches retire active judgements without invalidating cached
  /// readings.
  map_epoch: u64,
  open: usize,
  views: views::Views,
  pub(crate) call: Judgement,
  #[cfg(not(target_arch = "wasm32"))]
  pub(crate) comparisons: Option<std::collections::BTreeSet<(Thing, Thing)>>,
  // Only interpreted rules can start another judgement on the same thread.
  active: Option<i32>,
  parents: Vec<SuspendedJudgement>,
  /// How many numbers of lines that were made are used up.
  made: Thing,
  along: along::Along,
  // Keep the owner of an undrawn place until the operation that uses it.
  // Only a ticket outside the shelf is expired.
  places: Shelf<Result<Place, Thing>>,
  // Old modules see −1 for an absent place. Keep its cause for a search
  // without changing that value into a pin or a valid vertex.
  legacy_place: Option<Thing>,
  lists: Shelf<Vec<f64>>,
  /// Incomplete searches and the first thing beyond the certain prefix.
  prefixes: Vec<(i32, Thing)>,
  reasons: Shelf<Unknown>,
  /// The last of them that nobody asked for yet.
  why: Option<i32>,
}

struct SuspendedJudgement {
  rule: i32,
  call: Judgement,
  emission_places: Vec<Option<Place>>,
}

enum BadAnswer {
  Invalid(&'static str),
  Repeated(String),
}

impl BadAnswer {
  fn explain(&self, file: &str) -> String {
    let id = match self {
      Self::Invalid(why) => return (*why).into(),
      Self::Repeated(id) => id,
    };
    let example = if file.ends_with(".rs") {
      "RULE.emit_at(other, place, || Ok(measured(value)))"
    } else if file.ends_with(".ts") {
      "emit(other, () => ({ value }), place)"
    } else if file.ends_with(".py") {
      "emit(other, lambda: Measured(value), place)"
    } else {
      "emit_begin(other, place)"
    };
    format!(
      "emit repeated partner {id:?} without a distinct place. Emit once per partner or give each crossing a different place on the first judged thing with {example}"
    )
  }
}

/// What belongs to one judgement, even while the host runs another one.
/// The shelves and their ticket counters stay with the session. Restoring a
/// caller must never bring back a view that has expired.
#[derive(Default)]
pub(crate) struct Judgement {
  /// Resolve negative text numbers against the rule that made this call.
  pub(crate) text_rule: Option<i32>,
  pub(crate) optional_drawings: bool,
  pub(crate) legacy_example: bool,
  pub(crate) example_pins: Option<Box<crate::example::Pins>>,
  // A selection spans a batch. A full sweep (including Live and checked
  // pieces) has no selection even when the host runs one job at a time.
  pub(crate) selection: Option<HashSet<Thing>>,
  pub(crate) skipped: Vec<Thing>,
  pub(crate) bound: Option<Bound>,
  /// Inputs and additional readings, in declaration order and base units.
  pub(crate) numbers: Vec<(Slot, Option<f64>)>,
  pub(crate) number_error: Option<(i32, &'static str)>,
  /// What is judged comes first. Everything that a finding names follows.
  named: Vec<Thing>,
  /// The same, to find one.
  names: HashSet<Thing>,
  judged: usize,
  pub(crate) emitted: Vec<Emission>,
  // An empty set marks a single unlocated emission. Only allocate the
  // inner table for a partner with explicit places.
  others: std::collections::HashMap<Thing, HashSet<Station>>,
  scope: Option<Destination>,
  pub(crate) decision: bool,
  whole_emissions: bool,
  emission_labels: usize,
  /// Everything that was read, also what is not on the map.
  touched: Vec<Thing>,
  pub(crate) home: Option<Home>,
  // For an unordered pair, both membership and the reading must use
  // the same distance, even when the other end owns it after a rename.
  pair_distances: BTreeMap<Thing, f64>,
  /// How far the rule that judges may look, in micrometers.
  reach: Option<f64>,
  /// Preserve the first missing dependency even if a module ignores the
  /// sentinel or finishes with no measurements.
  pub(crate) blocked: Option<(&'static str, String)>,
  // An incomplete search still supplies measurements. Only a breach
  // can settle it. Searches inside a callback belong to that target.
  pub(crate) unlocated: Option<Thing>,
  pub(crate) local_search: Option<Thing>,
  // A place may be obtained before opening its emission. An unused
  // request for a missing drawing still blocks the outer judgement.
  pending_places: BTreeMap<i32, Thing>,
  // Only an explicit bound of the right kind can settle this read.
  unfinished: Option<Unfinished>,
  /// A word was used incorrectly, even if the caller ignored its return value.
  wrong_look: Option<BadAnswer>,
  near_error: Option<String>,
  invalid: bool,
  cause: Option<String>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Unfinished {
  Walk,
  Search,
  SearchBound,
}

impl Judgement {
  /// Consume a search gap only with the reading it bounds. An empty return,
  /// or an emission outside a callback, cannot discharge a call's gap.
  pub(crate) fn finish_search(&mut self) {
    if self.unfinished == Some(Unfinished::SearchBound) {
      self.unfinished = None;
      let (reason, table) = self.blocked.take().expect("unfinished search");
      self.bound = Some(Bound {
        direction: 1,
        at_horizon: false,
        gap: (reason.into(), table),
      });
    }
  }

  fn emission_pins(&mut self) -> impl Iterator<Item = &mut i32> {
    self
      .emitted
      .iter_mut()
      .flat_map(|one| std::iter::once(&mut one.place).chain(one.shown.iter_mut().map(|(_, place)| place)))
  }
}

/// Additional numbers declared by the rule. An input survives every emit.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Slot {
  Input,
  Count,
  Quantity,
}

/// Direction of the unknown remainder and what was left unmeasured.
#[derive(Clone)]
pub(crate) struct Bound {
  pub direction: i32,
  #[doc = "Validate the author's stopping point even if the gap names an earlier\nuncovered link."]
  pub at_horizon: bool,
  pub gap: (String, String),
}

// Keep the public key format. As with repeated links, a key can have
// several occurrences. Track them separately for staging and explanation.
#[derive(Clone, Eq, PartialEq, Hash)]
pub(crate) struct Station {
  pub key: String,
  occurrence: u32,
}

/// Identifies a candidate even when its measurement cannot be made.
#[derive(Clone)]
pub(crate) struct Destination {
  pub other: i32,
  pub station: Option<Station>,
}

pub(crate) enum Failure {
  Said(String, String),
  Read(Unknown),
}

#[derive(Clone, Copy)]
pub(crate) enum Outcome {
  Reading(f64),
  Pass,
  Fail(usize),
  Skip(usize),
}

/// One candidate, pending until the rule completes this call.
pub(crate) struct Emission {
  pub local_search: Option<Thing>,
  pub target: Destination,
  pub bound: Option<Bound>,
  pub gap: Option<Failure>,
  pub cause: Option<String>,
  pub value: Option<Outcome>,
  pub place: i32,
  pub named: Vec<Thing>,
  pub shown: Vec<(Label, i32)>,
  /// Each emission has its own measurements for the additional limits.
  pub numbers: Vec<(Slot, Option<f64>)>,
}

pub(crate) enum Label {
  Index(i32),
  Said(String),
}

/// Why something could not be measured, as [`judge_gap`](crate::judge::judge_gap)
/// takes it. `property` is a number of the schema.
#[derive(Debug, Clone, Copy)]
pub struct Unknown {
  /// Index in [`crate::judge::REASONS`]. Six forwards an earlier reason.
  pub reason: i32,
  #[doc = "Interpret the subject as text (0), thing (1) or thing missing a property\n(2)."]
  pub about: i32,
  #[doc = "Map text or thing number, or the saved reason handle for\n[`crate::judge::SAID`]."]
  pub subject: i32,
  /// Layout property for tag 2. Ignored for the other tags.
  pub property: i32,
}

thread_local! {
  static SESSION: RefCell<Session> = RefCell::default();
}

#[doc = include_str!("docs/session-with.md")]
pub fn with<T>(call: impl FnOnce(&mut Session) -> T) -> T {
  SESSION.with_borrow_mut(call)
}

impl Session {
  /// Append a slot on this thread. Selection clears scratch handles.
  pub fn hold_map(&mut self, map: Map) -> i32 {
    self.map_epoch += 1;
    self.clear();
    self.maps.push(Some(map));
    self.open = self.maps.len() - 1;
    self.clear();
    self.open as i32
  }
  /// Lend the selected map to concurrent readers. Edits are unavailable
  /// until all readers and the loan itself are dropped.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn share(&self) -> Option<crate::map::Shared> {
    self.map().map(Map::share)
  }

  /// Select a shared snapshot with fresh scratch space on this thread.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn hold_shared(&mut self, shared: &crate::map::Shared) -> i32 {
    self.hold_map(Map::reader(shared))
  }

  /// Release the slot. The selected number stays unchanged. An already
  /// empty slot is harmless. Dropping the current map expires scratch data.
  pub fn drop_map(&mut self, number: i32) {
    if number == self.selected() {
      self.map_epoch += 1;
      self.clear();
    }
    if let Some(map) = self.maps.get_mut(number as usize) {
      *map = None;
    }
  }
  /// Last slot selected. It may be empty, so check [`Self::map`].
  pub fn selected(&self) -> i32 {
    self.open as i32
  }
  pub(crate) fn map_stamp(&self) -> (i32, u64) {
    (self.selected(), self.revision)
  }
  pub(crate) fn map_epoch(&self) -> u64 {
    self.map_epoch
  }
  /// Borrowing for edits clears scratch handles even without a write.
  /// Returns `None` with no selection or while a loan is live.
  pub fn map_mut(&mut self) -> Option<&mut Map> {
    if !self.map()?.exclusive() {
      return None;
    }
    self.changed();
    self.open_map()
  }

  fn changed(&mut self) {
    self.revision += 1;
    self.map_epoch += 1;
    self.clear();
  }

  /// Apply a JSON table load or edit to the selected map.
  ///
  /// # Errors
  /// No map, a shared map, or a refusal from [`crate::rows::edit`].
  pub fn edit(&mut self, rows: &str) -> Result<crate::rows::Changed, String> {
    let map = self.open_map().ok_or("no map is open")?;
    if !map.exclusive() {
      return Err("cannot edit a shared map".into());
    }
    // A fatal row error leaves the map untouched. Keep the judgement too.
    let result = crate::rows::edit(map, rows)?;
    self.changed();
    Ok(result)
  }

  /// Load batches into a map with no ids. A table may span batches. Existing
  /// coverage and declarations of empty tables still apply. Returns the
  /// updated map for recording source ids.
  ///
  /// # Errors
  /// Refuse a missing, shared or populated map, a piece of a map, repeated ids,
  /// or a batch that fails [`Map::fits`]. A refusal leaves the judgement,
  /// its scratch handles and the map revision alone.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn load_tables(&mut self, batches: &[crate::map::Batch<'_>]) -> Result<&mut Map, String> {
    let map = self.map().ok_or("no map is open")?;
    let offsets = map.check_tables(batches)?;
    for batch in batches {
      map.check_positions(batch)?;
    }
    let map = self.map_mut().ok_or("cannot load tables while the map is shared")?;
    for (batch, offset) in batches.iter().zip(offsets) {
      map.add_checked(batch, offset);
    }
    map.connect();
    Ok(map)
  }

  /// Check whether a reader should start collecting input for
  /// [`Self::try_load`].
  ///
  /// # Errors
  /// Refuse an absent, populated or shared map, or a piece of a map, without
  /// retiring any readings.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn for_load(&self) -> Result<&Map, String> {
    let map = self.map().ok_or("no map is open")?;
    if map.ids.count() != 0 {
      return Err("load_tables needs a fresh map".into());
    }
    map.check_editable()?;
    if !map.exclusive() {
      return Err("cannot load tables while the map is shared".into());
    }
    Ok(map)
  }

  /// Read tables into a private copy of the selected map before its first
  /// row. Publish the columns together, retiring readings only on success.
  ///
  /// # Errors
  /// Reject an absent, populated or shared map, or a piece of a map, before
  /// calling the reader.
  /// A reader error discards the private copy and leaves the session intact.
  #[cfg(not(target_arch = "wasm32"))]
  pub fn try_load(&mut self, read: impl FnOnce(Map) -> Result<Map, String>) -> Result<(), String> {
    let map = self.for_load()?;
    let staged = read(map.staged())?;
    self
      .map_mut()
      .ok_or("cannot load tables while the map is shared")?
      .publish(staged);
    Ok(())
  }

  fn open_map(&mut self) -> Option<&mut Map> {
    self.maps.get_mut(self.open)?.as_mut()
  }
  #[doc = "Borrow the selected snapshot or return `None` before selection or after\nrelease."]
  pub fn map(&self) -> Option<&Map> {
    self.maps.get(self.open)?.as_ref()
  }
  pub(crate) fn cause(&self) -> Option<String> {
    self.call.cause.clone()
  }
  /// Whether the current call has staged measurements, before it returns.
  pub fn has_emissions(&self) -> bool {
    !self.call.emitted.is_empty()
  }
  pub(crate) fn take_emissions(&mut self) -> Vec<Emission> {
    self.call.others.clear();
    if self.call.scope.take().is_some() {
      self
        .call
        .wrong_look
        .get_or_insert(BadAnswer::Invalid("unfinished emission"));
    }
    std::mem::take(&mut self.call.emitted)
  }
  /// What the finding of this judgement names, the judged things first.
  pub fn named(&self) -> &[Thing] {
    &self.call.named
  }
  /// Sort and deduplicate all rows read in the current judgement.
  pub fn touched(&mut self) -> &[Thing] {
    self.call.touched.sort_unstable();
    self.call.touched.dedup();
    &self.call.touched
  }

  /// What stands in a list, for whoever looks on. Unlike the words for a rule
  /// it notes nothing, so an incomplete search stays as it was.
  pub fn list(&self, list: i32) -> Option<&[f64]> {
    self.lists.get(list).map(Vec::as_slice)
  }

  /// The thing that a place is on, −1 for a free one, and where that is, for
  /// whoever looks on. It notes nothing either.
  pub fn whereabouts(&self, place: i32) -> Option<(i32, crate::grid::GridPosition)> {
    let place = self.places.get(place)?.ok()?;
    let made = self.map().and_then(|map| map.owner(&place));
    Some((made.unwrap_or(place.thing) as i32, place.position))
  }

  /// From here to the next judgement a rule may look so far, in micrometers.
  pub(crate) fn look(&mut self, reach: Option<f64>) {
    self.call.reach = reach;
  }
  pub(crate) fn emission_format(&mut self, whole: bool, labels: usize) {
    self.call.whole_emissions = whole;
    self.call.emission_labels = labels;
  }
  /// Misuse of a search or an emission.
  pub(crate) fn wrong_look(&self) -> Option<String> {
    self
      .detail("")
      .or_else(|| self.call.scope.as_ref().map(|_| "unfinished emission".to_owned()))
  }

  fn detail(&self, file: &str) -> Option<String> {
    self
      .call
      .near_error
      .clone()
      .or_else(|| self.call.wrong_look.as_ref().map(|why| why.explain(file)))
  }

  #[doc = include_str!("docs/session-enter.md")]
  pub fn enter(&mut self, rule: i32, selection: Option<Vec<Thing>>) -> Result<(), &'static str> {
    if self.active == Some(rule) || self.parents.iter().any(|parent| parent.rule == rule) {
      return Err("the same judge is already running");
    }
    if let Some(rule) = self.active.replace(rule) {
      let mut call = std::mem::take(&mut self.call);
      // Save the judge's pins before retiring the rule's tickets.
      let emission_places = call.emission_pins().map(|pin| self.peek_place(*pin)).collect();
      self.parents.push(SuspendedJudgement {
        rule,
        call,
        emission_places,
      });
      self.retire();
    }
    self.call.selection = selection.map(|things| things.into_iter().collect());
    Ok(())
  }

  pub(crate) fn leave(&mut self) {
    self.call.selection = None;
    self.active = self.parents.pop().map(|mut parent| {
      self.retire();
      for (pin, place) in parent.call.emission_pins().zip(parent.emission_places) {
        let restored = self.hold_place(place);
        if restored != NOTHING {
          *pin = restored;
        }
      }
      self.call = parent.call;
      parent.rule
    });
  }

  pub(crate) fn start(&mut self, first: i32, second: i32) {
    self.clear();
    self.call.optional_drawings = true;
    self.call.legacy_example = false;
    for thing in [first, second] {
      if let Some(thing) = self.touch(thing) {
        self.call.named.push(thing);
        self.call.names.insert(thing);
      }
    }
    self.call.judged = self.call.named.len();
  }

  pub(crate) fn clear(&mut self) {
    self.call.example_pins = None;
    self.call.invalid = false;
    self.call.text_rule = None;
    self.call.cause = None;
    self.call.numbers.clear();
    self.call.bound = None;
    self.call.number_error = None;
    self.call.named.clear();
    self.call.names.clear();
    self.call.judged = 0;
    self.call.emitted.clear();
    self.call.others.clear();
    self.call.skipped.clear();
    self.call.scope = None;
    self.emission_format(false, 0);
    self.call.touched.clear();
    self.call.home = None;
    self.call.pair_distances.clear();
    self.call.reach = None;
    self.call.blocked = None;
    self.call.unlocated = None;
    self.call.local_search = None;
    self.call.pending_places.clear();
    self.call.unfinished = None;
    self.call.wrong_look = None;
    self.call.near_error = None;
    self.retire();
  }

  fn retire(&mut self) {
    self.views.clear();
    self.along.clear();
    self.places.clear();
    self.legacy_place = None;
    self.lists.clear();
    self.prefixes.clear();
    self.reasons.clear();
    self.why = None;
    if let Some(Some(map)) = self.maps.get_mut(self.open) {
      self.made = map.forget_made(self.made);
    }
  }
  /// What was said under this number since the last judgement began.
  pub fn reason(&self, number: i32) -> Option<Unknown> {
    self.reasons.get(number).copied()
  }
  fn block(&mut self, reason: &'static str, thing: Thing) {
    if self.call.blocked.is_none() && self.call.cause.is_none() {
      self.call.cause = self
        .map()
        .and_then(|m| m.omission(thing)?.finding["key"].as_str().map(str::to_owned));
    }
    let id = self.map().expect("selected map").id(thing).to_owned();
    self.block_read(reason, id);
    self.touch(thing as i32);
  }

  fn block_read(&mut self, reason: &'static str, about: String) {
    if self.call.scope.is_none() {
      self.call.emitted.clear();
      self.call.named.truncate(self.call.judged);
    }
    self.call.blocked.get_or_insert((reason, about));
    self.call.unfinished = None;
  }

  // Never allow a bound for one kind of read to cover another.
  fn unfinished(&mut self, what: Unfinished, table: String) {
    let eligible = self.call.blocked.is_none() || self.call.unfinished == Some(what);
    self.block_read("outside_coverage", table);
    self.call.unfinished = eligible.then_some(what);
  }

  /// A passive look for explain. Asking for the length via full_list
  /// would turn an incomplete prefix into a gap.
  pub(crate) fn peek_list(&self, list: i32) -> Vec<f64> {
    self.lists.get(list).cloned().unwrap_or_default()
  }

  fn full_list(&mut self, list: i32) -> Option<&Vec<f64>> {
    if let Some(&(_, thing)) = self.prefixes.iter().find(|&&(n, _)| n == list) {
      self.block("missing_thing", thing);
      self.not_known(crate::judge::MISSING_THING_CODE, thing);
    }
    self.lists.get(list)
  }

  fn read_links(&mut self, thing: i32, property: i32, ids_only: bool) -> Option<&[Thing]> {
    let thing = self.touch(thing)?;
    let map = self.map()?;
    // Membership can be decided from the supplied pair alone. Resolving
    // the list (including its length) needs every source and target.
    if !ids_only
      && let Some(delivery) = &map.delivery
      && let Some(ids) = delivery.missing(thing, property as usize)
      && let Some(id) = ids.first().cloned()
    {
      map.lost_reads.borrow_mut().extend(ids.iter().cloned());
      self.block_read("missing_thing", id);
      return None;
    }
    let gap = if ids_only {
      map.blocked_incoming(thing, property as usize)
    } else {
      map.blocked_link(thing, property as usize)
    };
    if let Some((reason, target)) = gap {
      if reason == "missing_thing" {
        let t = map.ids.find(&target)?;
        let (why, about, cause) = map.link_failure(thing, property as usize, t);
        if self.call.blocked.is_none() {
          self.call.cause = cause;
        }
        if why == "outside_coverage" {
          self.unfinished(Unfinished::Walk, about);
        } else {
          self.block_read(why, about);
        }
        self.touch(t as i32);
      } else if reason == "unknown_incoming"
        && let Some(t) = map.ids.find(&target)
        && map.omission(t).is_some()
      {
        self.block(reason, t);
      } else {
        self.block_read(reason, target);
      }
      return None;
    }
    self.map()?.recorded_links(thing, property as usize)
  }

  fn touch(&mut self, thing: i32) -> Option<Thing> {
    let thing = Thing::try_from(thing).ok()?;
    // What a made line consists of was read when it was made.
    if thing < made::FIRST && self.call.touched.last() != Some(&thing) {
      self.call.touched.push(thing);
    }
    Some(thing)
  }
  fn hold_place(&mut self, place: Option<Place>) -> i32 {
    let Some(place) = place else { return NOTHING };
    self.places.put(Ok(place))
  }
  pub(crate) fn peek_place(&self, number: i32) -> Option<Place> {
    self.places.get(number)?.as_ref().ok().copied()
  }
  pub(crate) fn place(&mut self, number: i32) -> Option<Place> {
    match *self.places.get(number)? {
      Ok(place) => Some(place),
      Err(owner) => {
        self.need_place(number, owner);
        None
      }
    }
  }
  pub(crate) fn missing_place(&mut self, number: i32) -> bool {
    let Some(&Err(owner)) = self.places.get(number) else {
      return false;
    };
    self.need_place(number, owner);
    true
  }
  fn need_place(&mut self, number: i32, owner: Thing) {
    self.call.pending_places.remove(&number);
    if let Some(column) = self.map().and_then(|map| map.drawing_property(owner)) {
      self.missing_drawing(owner, column);
    }
  }
  pub(crate) fn finish_places(&mut self) {
    if let Some((&number, &owner)) = self.call.pending_places.first_key_value() {
      self.need_place(number, owner);
    }
  }
  /// Everything is measured in the plane at the first position of what is
  /// judged, or if that has none, at the first place that is asked about.
  fn home(&mut self, place: &Place) -> Home {
    if let Some(home) = self.call.home {
      return home;
    }
    let first = self.call.named.first().copied();
    let first = first.and_then(|thing| {
      let map = self.map()?;
      (!map.ecef(thing).is_empty()).then(|| Place::vertex(map, thing, 0))
    });
    *self.call.home.insert(Home::at(first.as_ref().unwrap_or(place)))
  }
}

fn handle(answer: Option<i32>) -> i32 {
  answer.unwrap_or(NOTHING)
}

fn number(answer: Option<f64>) -> f64 {
  answer.unwrap_or(f64::NAN)
}

/// Without a selected map the result is empty, even with an invalid profile.
#[doc = "Read validation evidence without changing the map revision.\n\n# Errors\nRefuses a malformed profile."]
pub fn validation(profile: &str) -> Result<crate::settings::Validation, String> {
  with(|s| {
    s.map()
      .map_or_else(|| Ok(Default::default()), |m| m.validation(profile))
  })
}

#[doc = include_str!("docs/session-missing_tables.md")]
pub fn missing_tables(rules: Vec<(String, Vec<u8>)>) -> BTreeMap<String, Vec<String>> {
  with(|s| {
    s.map().map_or_else(BTreeMap::new, |map| {
      map.missing_tables(rules.iter().map(|(id, kinds)| (id.as_str(), kinds.as_slice())))
    })
  })
}

#[doc = "Pass the numeric guest import signatures to a host macro. The order\nmatches [`WORDS`]."]
#[macro_export]
macro_rules! each_word {
  ($with:ident) => {
    $with! {
      name(thing: i32) -> i32;
      emit_begin(other: i32, along: i32) -> i32;
      emit_gap(reason: i32, about: i32, subject: i32, property: i32) -> i32;
      knows_height(ticket: i32, place: i32) -> i32;
      written(thing: i32, property: i32) -> i32;
      precedes(one: i32, other: i32) -> i32;
      search_bound() -> i32;
      rule_bound(direction: i32, reason: i32, subject: i32) -> i32;
      emit(other: i32, value: f64, place: i32) -> i32;
      emit_decided(other: i32, status: i32, reason: i32, place: i32) -> i32;
      emit_show(label: i32, place: i32) -> i32;
      natural_log(value: f64) -> f64;
      kind(thing: i32) -> i32;
      rule_input(slot: i32) -> f64;
      rule_also(slot: i32, value: f64) -> i32;
      drawing_state(thing: i32, property: i32) -> i32;
      geometry_of(thing: i32, property: i32, survey: i32) -> i32;
      geometry_length(ticket: i32) -> f64;
      geometry_vertex(ticket: i32, position: i32) -> i32;
      vertex_height(place: i32, survey: i32) -> f64;
      geometry_size(ticket: i32) -> f64;
      geometry_holds(ticket: i32, place: i32) -> i32;
      number_of(thing: i32, property: i32) -> f64;
      text_of(thing: i32, property: i32) -> i32;
      text_ends_with(text: i32, part: i32, bytes: i32) -> i32;
      text_starts_with(text: i32, part: i32, bytes: i32) -> i32;
      text_contains(text: i32, part: i32, bytes: i32) -> i32;
      incoming(thing: i32, property: i32) -> i32;
      link_count(thing: i32, property: i32) -> i32;
      link_at(thing: i32, property: i32, at: i32) -> i32;
      links_to(thing: i32, property: i32, other: i32) -> i32;
      position_count(thing: i32) -> i32;
      place_on(thing: i32, position: i32) -> i32;
      geometry_height(ticket: i32, place: i32) -> f64;
      distance_to_thing(place: i32, thing: i32) -> f64;
      thing_distance(one: i32, other: i32) -> f64;
      place_distance(one: i32, other: i32) -> f64;
      place_thing(place: i32) -> i32;
      area_holds(area: i32, place: i32) -> i32;
      area_size(area: i32) -> f64;
      line_length(line: i32) -> f64;
      line_nearest(line: i32, place: i32) -> i32;
      place_along(line: i32, after: f64) -> i32;
      length_before(line: i32, spot: i32) -> f64;
      direction_deg(spot: i32, towards: i32) -> f64;
      line_direction_deg(line: i32, spot: i32) -> f64;
      turn_deg(before: f64, after: f64) -> f64;
      left_of(begin: i32, towards: i32, spot: i32) -> f64;
      border_distance(area: i32, spot: i32) -> f64;
      nearest_pin(drawing: i32, spot: i32) -> i32;
      border_nearest(area: i32, spot: i32) -> i32;
      crossings(one: i32, other: i32) -> i32;
      own_crossings(one: i32) -> i32;
      along_open(field: i32, left: i32, right: i32) -> i32;
      along_slice(profile: i32, how: i32, a: f64, b: f64) -> i32;
      along_read(profile: i32, how: i32, offset: f64) -> i32;
      along_stat(profile: i32, how: i32, value: f64) -> f64;
      along_walk(profile: i32) -> i32;
      along_budget(steps: f64) -> i32;
      along_steps() -> i32;
      reading_length(reading: i32, after: i32) -> f64;
      reading_place(reading: i32, side: i32) -> i32;
      near_place(place: i32, kinds: i32, within: f64) -> i32;
      near_place_drawn(place: i32, kinds: i32, within: f64) -> i32;
      near_place_if_covered(place: i32, kinds: i32, within: f64) -> i32;
      near_thing(thing: i32, kinds: i32, within: f64) -> i32;
      near_thing_drawn(thing: i32, kinds: i32, within: f64) -> i32;
      near_thing_if_covered(thing: i32, kinds: i32, within: f64) -> i32;
      line_new() -> i32;
      line_add(line: i32, place: i32) -> i32;
      line_extend(line: i32, first: i32, last: i32) -> i32;
      line_has_extent(line: i32) -> i32;
      list_new() -> i32;
      list_add(list: i32, value: f64) -> i32;
      list_count(list: i32) -> i32;
      list_at(list: i32, at: i32) -> f64;
      unknown(reason: i32, about: i32, subject: i32, property: i32) -> i32;
      why() -> i32;
      vertex_turn_deg(line: i32, spot: i32) -> f64;
      near_pair(thing: i32, kinds: i32, within: f64) -> i32;
    }
  };
}

/// Pass host-only map and position signatures to a binding macro.
#[macro_export]
macro_rules! each_call {
  ($with:ident) => {
    $with! {
      read_status() -> i32;
      select(map: i32) -> i32;
      selected() -> i32;
      drop_map(map: i32) -> i32;
      begin(first: i32, second: i32) -> i32;
      set_optional_drawings(enabled: i32) -> i32;
      has_column(property: i32) -> i32;
      place_at(lat_deg: f64, lon_deg: f64, turned_deg: f64, east_m: f64, north_m: f64) -> i32;
      place_lat_ndeg(place: i32) -> f64;
      place_lon_ndeg(place: i32) -> f64;
    }
  };
}

/// Pass the host's judgement callbacks to a binding macro.
#[macro_export]
macro_rules! each_step {
  ($with:ident) => {
    $with! {
      drop_rule(rule: i32) -> i32;
      judge_begin(rule: i32, thing: i32) -> i32;
      judge_at(rule: i32, thing: i32, at: i32) -> i32;
      judge_shows(rule: i32, label: i32, place: i32) -> i32;
      judge_emitted(rule: i32) -> i32;
      judge_measured(rule: i32, value: f64, place: i32) -> i32;
      judge_decided(rule: i32, status: i32, reason: i32, place: i32) -> i32;
      judge_gap(rule: i32, reason: i32, about: i32, subject: i32, property: i32) -> i32;
      judge_passes(rule: i32, yes: i32) -> i32;
      judge_skips(rule: i32, yes: i32) -> i32;
      judge_remember(rule: i32, yes: i32) -> i32;
      judge_reuse(previous: i32, next: i32) -> i32;
      judge_nothing(rule: i32) -> i32;
      judge_reads(rule: i32, yes: i32) -> i32;
    }
  };
}

macro_rules! names {
  ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => { &[$(stringify!($name)),*] };
}

/// Allowed core import names in [`each_word!`](crate::each_word) order.
pub const WORDS: &[&str] = each_word!(names);

/// Choose a map number on this thread. Returns 1 if live, 0 otherwise.
/// An invalid selection leaves no map. Changing maps expires scratch handles.
pub fn select(map: i32) -> i32 {
  with(|session| {
    if session.selected() != map {
      session.map_epoch += 1;
    } else if session.active.is_some() {
      session.retire();
      return i32::from(session.map().is_some());
    }
    session.clear();
    session.open = map as usize;
    session.clear();
    i32::from(session.map().is_some())
  })
}

/// Last selected slot, even if it has been dropped. Use [`Session::map`]
/// to test whether that slot still holds a map.
pub fn selected() -> i32 {
  with(|session| session.selected())
}

/// Release this thread's slot, ignoring unknown numbers. Always returns
#[doc = "zero. Dropping the selected map clears scratch handles and leaves the\nsame slot selected but empty."]
pub fn drop_map(map: i32) -> i32 {
  with(|session| {
    session.drop_map(map);
    0
  })
}
/// Switch drawing semantics for a separately compiled measurement. Only the
/// host can do this. Restore the returned setting when the measurement ends.
pub fn set_optional_drawings(enabled: i32) -> i32 {
  with(|s| i32::from(std::mem::replace(&mut s.call.optional_drawings, enabled != 0)))
}
/// Empty the shelves, and say what is judged now: one thing, or two.
/// Use −1 for a missing second thing. Returns zero. During an active rule
/// this retires scratch handles without erasing a failed read.
pub fn begin(first: i32, second: i32) -> i32 {
  with(|session| {
    // A drawing helper can release its scratch places during a rule. Only
    // the judge may start a fresh judgement and clear a failed read.
    if session.active.is_some() {
      session.retire();
    } else {
      session.start(first, second);
    }
    0
  })
}
#[doc = "Add a subject once, preserving first mention order. Ignores negative\nand temporary numbers. Returns zero."]
pub fn name(thing: i32) -> i32 {
  with(|session| {
    if let Ok(thing) = Thing::try_from(thing)
      && thing < made::FIRST
      && session.call.names.insert(thing)
    {
      session.call.named.push(thing);
    }
    0
  })
}
#[doc = include_str!("docs/session-emit_begin.md")]
pub fn emit_begin(other: i32, along: i32) -> i32 {
  with(|s| {
    if s.call.unfinished.is_some() && s.call.scope.is_none() {
      // An earlier read belongs to the entire call, never this callback.
      s.call.unfinished = None;
      return -1;
    }
    if s.call.scope.is_some() || s.call.blocked.is_some() || !s.valid_target(other) {
      return s.bad_answer("invalid or nested emission");
    }
    let station = if along == -1 {
      None
    } else {
      let Some(p) = s.place(along).filter(|p| Some(&p.thing) == s.call.named.first()) else {
        return s.bad_answer("the emission place must be on the judged thing");
      };
      let key = if p.part == 0. {
        p.index.to_string()
      } else {
        format!("{}:{}:{}", p.index, p.position.x, p.position.y)
      };
      Some(Station {
        key,
        occurrence: p.occurrence,
      })
    };
    s.call.scope = Some(Destination { other, station });
    0
  })
}
/// Close a callback with a reason in the same form as a returned gap.
#[doc = "Property numbers here are local to the module. Returns zero on\nsuccess or −1 for a rejected emission."]
pub fn emit_gap(reason: i32, about: i32, subject: i32, property: i32) -> i32 {
  with(|s| {
    s.stage(
      -1,
      None,
      -1,
      Some(Failure::Read(Unknown {
        reason,
        about,
        subject,
        property,
      })),
    )
  })
}
/// Close the current emission with a reason name and detail string.
/// Returns zero for a staged gap or −1 for a rejected emission.
pub fn emit_gap_said(reason: String, about: String) -> i32 {
  with(|s| s.stage(-1, None, -1, Some(Failure::Said(reason, about))))
}
/// Stage a measurement. A target of -1 closes the current callback.
/// Use the rule's smallest unit and a place handle, or −1 for its default
/// pin. Returns zero on success or −1 for a rejected emission.
pub fn emit(other: i32, value: f64, place: i32) -> i32 {
  with(|s| {
    if s.call.decision {
      return s.bad_answer("a decision cannot emit a measurement");
    }
    s.stage(other, Some(Outcome::Reading(value)), place, None)
  })
}

/// Stage a pass or a failure for a target. Returns −1 for a bad decision.
pub fn emit_decided(other: i32, status: i32, reason: i32, place: i32) -> i32 {
  let rule = with(|s| s.call.text_rule);
  let result = rule.and_then(|number| crate::judge::on(number, |rule| rule.outcome(status, reason, place)).ok());
  with(|s| match result {
    Some(value) => s.stage(other, Some(value), place, None),
    None => s.bad_answer("invalid emitted decision or reason"),
  })
}

impl Session {
  fn valid_target(&self, other: i32) -> bool {
    self.call.judged > 0
      && self
        .map()
        .is_some_and(|m| m.kind(other as Thing) != crate::map::NOT_HERE)
  }

  fn bad_answer(&mut self, why: &'static str) -> i32 {
    self.call.wrong_look.get_or_insert(BadAnswer::Invalid(why));
    -1
  }

  fn missing_pin(&mut self, place: i32) -> Option<Failure> {
    let &Err(owner) = self.places.get(place)? else {
      return None;
    };
    self.call.pending_places.remove(&place);
    let column = self.map()?.drawing_property(owner)?;
    Some(Failure::Said("missing_value".into(), self.missing_about(owner, column)))
  }

  fn stage(&mut self, other: i32, value: Option<Outcome>, place: i32, mut gap: Option<Failure>) -> i32 {
    let mut cause = None;
    let target = match self.call.scope.take() {
      Some(target) if other == -1 => {
        if gap.is_none() {
          self.call.finish_search();
        }
        if let Some((reason, about)) = self.call.blocked.take() {
          self.call.unfinished = None;
          cause = self.call.cause.take();
          gap = Some(Failure::Said(reason.into(), about));
        }
        target
      }
      None if gap.is_none() && self.valid_target(other) => Destination { other, station: None },
      _ => return self.bad_answer("invalid or nested emission"),
    };
    // Pins and witnesses can be captured before opening the emission.
    if let Some(failure) = self.missing_pin(place) {
      gap.get_or_insert(failure);
    }
    if gap.is_none() {
      if matches!(value, Some(Outcome::Reading(v)) if !v.is_finite())
        || place < -1
        || place >= 0 && self.places.get(place).is_none()
      {
        return self.bad_answer("invalid value or place in emit");
      }
      if self.call.whole_emissions && matches!(value,Some(Outcome::Reading(v)) if v.fract() != 0.) {
        return self.bad_answer("emit needs a whole number for this limit");
      }
      if matches!(value, Some(Outcome::Reading(_)))
        && self
          .call
          .numbers
          .iter()
          .any(|(slot, reading)| *slot != Slot::Input && reading.is_none())
      {
        return self.bad_answer("missing additional reading in emit. Supply it with also");
      }
    }
    let thing = target.other as Thing;
    use std::collections::hash_map::Entry;
    let fresh = match self.call.others.entry(thing) {
      Entry::Vacant(entry) => {
        entry.insert(target.station.iter().cloned().collect());
        true
      }
      Entry::Occupied(mut entry) => {
        !entry.get().is_empty()
          && target
            .station
            .as_ref()
            .is_some_and(|station| entry.get_mut().insert(station.clone()))
      }
    };
    if !fresh {
      let id = self.map().expect("a valid target").ids.name(thing).to_owned();
      self.call.wrong_look.get_or_insert(BadAnswer::Repeated(id));
      return -1;
    }
    self.touch(target.other);
    let mut named = self.call.named[..self.call.judged].to_vec();
    if !named.contains(&thing) {
      named.push(thing);
    }
    for extra in self.call.named.drain(self.call.judged..) {
      self.call.names.remove(&extra);
      if extra != thing {
        named.push(extra);
      }
    }
    // An input belongs to the rule. An `also` belongs to just the next
    // emission, so the next candidate must supply its own readings.
    let numbers = self
      .call
      .numbers
      .iter_mut()
      .map(|(slot, value)| (*slot, if *slot == Slot::Input { *value } else { value.take() }))
      .collect();
    self.call.emitted.push(Emission {
      local_search: self.call.local_search.take(),
      bound: self.call.bound.take(),
      numbers,
      target,
      gap,
      cause,
      value,
      place,
      named,
      shown: Vec::new(),
    });
    0
  }
}

/// Show another place on the last measurement.
/// Use a declared zero-based label. Returns zero or −1 for a bad label,
/// an expired place or no preceding emission.
pub fn emit_show(label: i32, place: i32) -> i32 {
  show_on_last(Label::Index(label), place)
}

/// Show a place on the last emission, by name in an interpreted rule.
/// Returns zero or −1 for an expired place or no preceding emission.
pub fn emit_show_said(label: String, place: i32) -> i32 {
  show_on_last(Label::Said(label), place)
}
/// Dimensionless natural logarithm. Zero gives negative infinity. A
/// negative input gives NaN. The calling rule must check the domain.
pub fn natural_log(value: f64) -> f64 {
  value.ln()
}

fn show_on_last(label: Label, place: i32) -> i32 {
  with(|s| {
    if let Label::Index(index) = &label
      && *index as usize >= s.call.emission_labels
    {
      s.call.wrong_look = Some(BadAnswer::Invalid("unknown label in emit"));
      return -1;
    }
    let missing = s.missing_pin(place);
    if s.places.get(place).is_some()
      && let Some(one) = s.call.emitted.last_mut()
    {
      if let Some(failure) = missing {
        one.gap.get_or_insert(failure);
      } else {
        one.shown.push((label, place));
      }
      return 0;
    }
    s.call.wrong_look = Some(BadAnswer::Invalid("emit_show needs a measurement and a place"));
    -1
  })
}
/// Concrete layout number, or −1 for an absent or unreadable thing.
pub fn kind(thing: i32) -> i32 {
  with(|session| {
    let Some(thing) = session.touch(thing) else {
      return NOTHING;
    };
    let kind = session.map().map(|map| map.kind(thing));
    kind
      .filter(|&kind| kind != crate::map::NOT_HERE)
      .map_or(NOTHING, i32::from)
  })
}
/// One if the source has a live table with this column, zero otherwise.
/// Checked pieces keep the source answer even without those rows.
pub fn has_column(property: i32) -> i32 {
  with(|session| {
    let property = property as usize;
    i32::from(session.map().is_some_and(|map| {
      map
        .piece_columns
        .get(property)
        .copied()
        .unwrap_or_else(|| map.has_column(property))
    }))
  })
}
/// A measurement input in base units. Limits are private to the engine.
pub fn rule_input(slot: i32) -> f64 {
  with(|session| {
    if let Some((Slot::Input, Some(value))) = session.call.numbers.get(slot as usize) {
      return *value;
    }
    session
      .call
      .number_error
      .get_or_insert((slot, "Read a declared input with setting"));
    f64::NAN
  })
}
/// Return the count so far as a lower bound. The engine supplies the gap.
pub fn search_bound() -> i32 {
  with(|s| {
    if s.call.unfinished != Some(Unfinished::Search) || s.call.bound.is_some() {
      return s.bad_answer("so_far needs an uncovered search and no other bound");
    }
    s.call.unfinished = Some(Unfinished::SearchBound);
    0
  })
}
/// The true primary reading can be higher (+1) or lower (-1).
/// Bind the reason to this candidate, without changing the comparison.
pub fn rule_bound(direction: i32, reason: i32, subject: i32) -> i32 {
  with(|s| {
    let Some(why) = crate::judge::reason_of(reason).filter(|&r| r != "not_in_data") else {
      return s.bad_answer("invalid reason for a bound");
    };
    let Some(id) = s.map().and_then(|m| m.known_id(subject as Thing)).map(str::to_owned) else {
      return s.bad_answer("a bound must name a thing");
    };
    if !matches!(direction, 1 | -1) || s.call.bound.is_some() || s.call.unfinished == Some(Unfinished::SearchBound) {
      return s.bad_answer("give one direction for a bound");
    }
    s.touch(subject);
    let gap = if s.call.unfinished == Some(Unfinished::Walk) {
      s.call.unfinished = None;
      let (reason, table) = s.call.blocked.take().expect("unfinished link");
      (reason.into(), table)
    } else {
      (why.into(), id)
    };
    s.call.bound = Some(Bound {
      direction,
      at_horizon: why == "horizon",
      gap,
    });
    0
  })
}

/// Supply one additional reading in base units. A duplicate invalidates the
/// answer.
pub fn rule_also(slot: i32, value: f64) -> i32 {
  with(|session| {
    let problem = match session.call.numbers.get_mut(slot as usize) {
      Some((Slot::Count | Slot::Quantity, None)) if !value.is_finite() => "Supply a finite number",
      Some((Slot::Count, None)) if value.fract() != 0.0 => "Supply a whole number",
      Some((Slot::Count | Slot::Quantity, reading @ None)) => {
        *reading = Some(value);
        return 0;
      }
      _ => "Supply exactly one additional reading for a declared limit",
    };
    session.call.number_error.get_or_insert((slot, problem));
    -1
  })
}

/// Read a numeric column by global property number. Engine counts retain
/// their base units. NaN means unknown and positive infinity means known
/// absence. A geometry property invalidates the call. See [`crate::judge`]
/// for how to report a missing gate count.
pub fn number_of(thing: i32, property: i32) -> f64 {
  with(|session| {
    let thing = session.touch(thing)?;
    if session
      .map()?
      .schema
      .properties
      .get(property as usize)
      .is_some_and(crate::schema::Property::geometry)
    {
      session.call.invalid = true;
      return None;
    }
    session.check_promise(thing, property as usize)?;
    Some(session.map()?.number(thing, property as usize))
  })
  .unwrap_or(f64::NAN)
}

/// Number of the text, -1 if the data does not have it, -2 if it says that
/// there is none.
pub fn text_of(thing: i32, property: i32) -> i32 {
  with(|session| {
    let thing = session.touch(thing)?;
    Some(match session.map()?.text(thing, property as usize) {
      TEXT_UNKNOWN => -1,
      TEXT_EMPTY => -2,
      text => text as i32,
    })
  })
  .unwrap_or(-1)
}

/// Count a forward list as written, including repetitions and missing ids.
/// Only the source is a dependency, even when there are no target rows.
pub fn written(thing: i32, property: i32) -> i32 {
  handle(with(|s| {
    let t = s.touch(thing)?;
    let m = s.map()?;
    let p = m.schema.properties.get(property as usize)?;
    let kind = m.kind(t);
    if p.reverse_of.is_some() || p.link != "several" || !m.schema.of(kind).any(|own| own.number == p.number) {
      s.call.wrong_look = Some(BadAnswer::Invalid("written needs a forward link list of this kind"));
      return None;
    }
    Some(m.links(t, p.number)?.len() as i32)
  }))
}

/// Strict order of map identities, independent of row or handle order.
pub fn precedes(one: i32, other: i32) -> i32 {
  handle(with(|s| {
    let (a, b) = (s.touch(one)?, s.touch(other)?);
    let map = s.map()?;
    let earlier = map.known_id(a)? < map.known_id(b)?;
    #[cfg(not(target_arch = "wasm32"))]
    if a != b
      && s.call.named.first() == Some(&a)
      && let Some(pairs) = &mut s.comparisons
    {
      pairs.insert((a, b));
    }
    if !earlier
      && a != b
      && s.call.named.first() == Some(&a)
      && s.call.selection.as_ref().is_some_and(|owners| !owners.contains(&b))
    {
      s.call.skipped.push(b);
    }
    Some(i32::from(earlier))
  }))
}

/// List of source handles, one per forward occurrence in table and row
/// order. Requires a reverse property. Check [`read_status`] as for
/// [`link_count`].
pub fn incoming(thing: i32, property: i32) -> i32 {
  handle(with(|s| {
    let map = s.map()?;
    let p = property as usize;
    let t = thing as Thing;
    if !map
      .schema
      .of(map.kind(t))
      .any(|one| one.number == p && one.reverse_of.is_some())
    {
      s.call.invalid = true;
      return None;
    }
    // Use exactly the same evidence and gap cause as the distinct list.
    s.read_links(thing, property, false)?;
    let entries = s
      .map()?
      .incoming_entries(t, p)?
      .iter()
      .copied()
      .map(f64::from)
      .collect();
    Some(s.lists.put(entries))
  }))
}

/// Number of resolved links, zero for an empty list. A blocked read can
/// return −1. Check [`read_status`] before using the count.
pub fn link_count(thing: i32, property: i32) -> i32 {
  handle(with(|session| {
    Some(session.read_links(thing, property, false)?.len() as i32)
  }))
}

/// The thing at a link. It may not be on the map: see [`kind`].
pub fn link_at(thing: i32, property: i32, at: i32) -> i32 {
  handle(with(|session| {
    let links = session.read_links(thing, property, false)?;
    let target = *links.get(at as usize)? as i32;
    session.touch(target)?;
    Some(target)
  }))
}

/// Whether a known list names this id. This does not follow the other
/// links. As with link_count, an unknown list gives -1.
pub fn links_to(thing: i32, property: i32, other: i32) -> i32 {
  handle(with(|session| {
    let to = session.touch(other)?;
    let p = usize::try_from(property).ok()?;
    let map = session.map()?;
    let one = map.schema.properties.get(p)?;
    if !one.to.contains(&map.kind(to)) {
      return None;
    }
    let minimum = one.at_least as usize;
    let required = one.link == "one" && !one.optional;
    let links = session.read_links(thing, property, true)?;
    if links.len() < minimum || (links.is_empty() && required) {
      return None;
    }
    Some(i32::from(links.contains(&to)))
  }))
}

/// Number of vertices, excluding implicit closure. Zero for an unreadable
/// thing or a row without a drawing.
pub fn position_count(thing: i32) -> i32 {
  with(|session| {
    let thing = session.drawn(thing)?;
    Some(session.map()?.ecef(thing).len() as i32)
  })
  .unwrap_or(0)
}

/// A drawn position. Below 0 counts from the last one.
/// Index zero is first, −1 last. An absent row or out-of-range index
/// gives −1. An optional drawing can be absent. Retain its owner for a
/// search inside an emission. All handles expire at the next judgement.
pub fn place_on(thing: i32, position: i32) -> i32 {
  handle(with(|s| {
    let owner = s.touch(thing)?;
    let map = s.map()?;
    let count = map.ecef(owner).len() as i32;
    if count == 0
      && let Some(column) = map.drawing_property(owner)
    {
      if !s.call.optional_drawings {
        s.legacy_place = Some(owner);
        return None;
      }
      let handle = s.places.put(Err(owner));
      if s.call.scope.is_some() {
        s.missing_drawing(owner, column);
      } else {
        s.call.pending_places.insert(handle, owner);
      }
      return Some(handle);
    }
    let index = if position < 0 { count + position } else { position };
    if !(0..count).contains(&index) {
      s.legacy_place = None;
      return None;
    }
    let place = Place::vertex(map, owner, index as usize);
    Some(s.places.put(Ok(place)))
  }))
}

/// A place on nothing, some meters from a position, for a drawing. `turned_deg`
/// turns the drawing to the left. -1 beyond 89 degrees north or south, where
/// east and north soon mean something else.
/// Latitude comes first. Offsets beyond 20 km or longitude outside
/// ±180° also give −1. See [`crate::measure::drawn_at`] for rounding.
pub fn place_at(lat_deg: f64, lon_deg: f64, turned_deg: f64, east_m: f64, north_m: f64) -> i32 {
  with(|session| session.hold_place(drawn_at(lat_deg, lon_deg, turned_deg, [east_m, north_m])))
}

/// In micrometers. No number without heights.
#[cfg(test)]
pub fn place_height(place: i32) -> f64 {
  number(with(|session| {
    let point = session.place(place)?;
    session.check_survey(point.thing)?;
    point.height_um(session.map()?)
  }))
}

/// Seen from above, in micrometers.
/// NaN for invalid handles. See [`Home::distance_um`] for the 20 km switch.
pub fn place_distance(one: i32, other: i32) -> f64 {
  number(with(|session| {
    let (one, other) = (session.place(one)?, session.place(other)?);
    Some(session.home(&one).distance_um(&one, &other))
  }))
}

/// On Earth whole nanodegrees north from −90° through 90°, on a flat plane y in
/// whole micrometres. NaN for an invalid place.
pub fn place_lat_ndeg(place: i32) -> f64 {
  number(with(|session| Some(session.place(place)?.position.y as f64)))
}

/// On Earth whole nanodegrees east, on a flat plane x in whole micrometres. NaN
/// for an invalid place. Map rows on Earth use [−180°, 180°) and zero at the
/// poles.
pub fn place_lon_ndeg(place: i32) -> f64 {
  number(with(|session| Some(session.place(place)?.position.x as f64)))
}

/// Source thing or −1 for a free or expired place. On a temporary path,
/// use the owner at the preceding vertex.
pub fn place_thing(place: i32) -> i32 {
  handle(with(|session| {
    let place = session.place(place)?;
    let made = session.map().and_then(|map| map.owner(&place));
    Some(made.unwrap_or(place.thing) as i32)
  }))
}

/// One inside or on the border, zero outside, −1 for unreadable handles.
pub fn area_holds(area: i32, place: i32) -> i32 {
  handle(with(|session| {
    let (area, place) = (session.drawn(area)?, session.place(place)?);
    Some(i32::from(holds(session.map()?, area, &place)))
  }))
}

/// Square metres in the first vertex's plane. NaN without positions.
/// See [`crate::measure::size_m2`] for self contacts.
pub fn area_size(area: i32) -> f64 {
  number(with(|session| {
    let area = session.drawn(area)?;
    size_m2(session.map()?, area)
  }))
}

/// Sum of plan chords in micrometres, ignoring heights. Zero for a single
/// vertex, NaN for no positions. Scans the line.
pub fn line_length(line: i32) -> f64 {
  number(with(|session| {
    let line = session.drawn(line)?;
    length_um(session.map()?, line)
  }))
}

/// The nearest place of a line, seen from above. -1 if it is not nearby.
/// The first vertex must be within 20 km. Equal distances favour the
/// first edge. See [`crate::measure::nearest`].
pub fn line_nearest(line: i32, place: i32) -> i32 {
  handle(with(|session| {
    let line = session.drawn(line)?;
    let place = session.place(place)?;
    let home = session.home(&place);
    let map = session.map()?;
    let near = nearest(map, &home, line, &place)?;
    // Only drawn examples need the hint. On one edge both pins coincide.
    let suggest = session.call.example_pins.is_some()
      && map.ecef(line).len() > 2
      && crate::measure::nearest_pin(map, &home, line, &place).is_some_and(|pin| pin.position != near.position);
    let pin = session.places.put(Ok(near));
    if pin >= 0
      && suggest
      && let Some(pins) = &mut session.call.example_pins
    {
      pins.nearest.push(pin);
    }
    Some(pin)
  }))
}

/// A line without positions, which is not on the map. It is gone at the next
/// judgement. -1 without a map.
pub fn line_new() -> i32 {
  handle(with(|session| Some(session.open_map()?.make_line() as i32)))
}

/// Put a place at the end of such a line. Gives how many positions it has now,
/// -1 if there is no such place, if this line is on the map, or if the place
/// lies more than 20 km from the first one. Only the last has a reason.
pub fn line_add(line: i32, place: i32) -> i32 {
  handle(with(|session| {
    let place = session.place(place)?;
    let line = Thing::try_from(line).ok()?;
    let count = session.open_map()?.lengthen(line, &place)?;
    session.known(count).map(|count| count as i32)
  }))
}

/// Append up to 256 consecutive live place handles, inclusive, and keep
/// this line's route for pins. Use the same handle twice for one vertex.
/// Returns the total count, or −1 on failure. Only an out-of-range
/// vertex supplies a reason. Discard the line after a failed append.
pub fn line_extend(line: i32, first: i32, last: i32) -> i32 {
  handle(with(|session| {
    session.why = None;
    if last < first || last.abs_diff(first) >= 256 {
      return None;
    }
    let line = Thing::try_from(line).ok()?;
    let mut count = 0;
    for handle in first..=last {
      let place = session.place(handle)?;
      let appended = session.open_map()?.lengthen(line, &place)?;
      count = session.known(appended)?;
    }
    session.open_map()?.made.get_mut(line)?.extended = true;
    Some(count as i32)
  }))
}

/// One if the temporary line has two distinct points in its plan, zero
/// if it has collapsed. A stale handle or fewer than two places gives −1.
pub fn line_has_extent(line: i32) -> i32 {
  handle(with(|session| {
    let line = Thing::try_from(line).ok()?;
    let map = session.map()?;
    if map.made.get(line)?.ecef.len() < 2 {
      return None;
    }
    // Chord length can be positive even when every place projects to
    // the same micrometre. Use the same grid as place_distance.
    let first = Place::vertex(map, line, 0);
    let frame = session.home(&first).plane_from(&first);
    let start = frame.project(first.ecef);
    let rest = &session.map()?.made.get(line)?.ecef[1..];
    Some(i32::from(rest.iter().any(|&p| frame.project(p) != start)))
  }))
}

/// An empty list. What is in it means what whoever made it says.
pub fn list_new() -> i32 {
  with(|session| session.lists.put(Vec::new()))
}

/// Put a number at the end. Gives how many there are now, -1 if there is no
/// such list or this is no number.
pub fn list_add(list: i32, value: f64) -> i32 {
  handle(with(|session| {
    session.full_list(list)?;
    let list = session.lists.get_mut(list).filter(|_| !value.is_nan())?;
    list.push(value);
    Some(list.len() as i32)
  }))
}

/// Number of entries, or −1 for a bad handle. Counting an incomplete
/// search prefix records a gap even when the returned count is positive.
/// Check [`read_status`] before using the result.
pub fn list_count(list: i32) -> i32 {
  handle(with(|session| Some(session.full_list(list)?.len() as i32)))
}

/// Zero-based item or NaN for an expired list or out-of-range index.
/// Reading past the known prefix can expose an incomplete search.
pub fn list_at(list: i32, at: i32) -> f64 {
  number(with(|session| {
    let item = session.lists.get(list)?.get(usize::try_from(at).ok()?).copied();
    if item.is_none() {
      session.full_list(list)?;
    }
    item
  }))
}

/// Say why something could not be measured, for whoever asked. `about` and
/// `subject` are those of a gap, but no text: each module counts its own. -1 if
/// there is no such reason.
pub fn unknown(reason: i32, about: i32, subject: i32, property: i32) -> i32 {
  let why = Unknown {
    reason,
    about,
    subject,
    property,
  };
  handle(with(|session| {
    // If this is refused, nobody gets an older one in its place.
    session.why = None;
    // One that was said before goes on as it is.
    let said = if reason == crate::judge::SAID {
      session.reason(subject)?
    } else {
      why
    };
    let known = crate::judge::reason_of(said.reason).is_some();
    if !known || ![crate::judge::A_THING, crate::judge::A_PROPERTY].contains(&said.about) {
      return None;
    }
    let number = session.reasons.put(said);
    session.why = Some(number);
    Some(number)
  }))
}

/// The number of the last reason, once: whoever asks again gets -1.
pub fn why() -> i32 {
  handle(with(|session| session.why.take()))
}

/// Copy the current call's search error without clearing it. A missing
/// reach or an excessive radius can set this even without a reason code.
pub fn near_error() -> Option<String> {
  with(|s| s.call.near_error.clone())
}

/// Detail from a failed word, even if the guest trapped. An interrupted
/// callback is not by itself an unfinished emission.
pub fn rule_error(file: &str) -> Option<String> {
  with(|s| {
    s.detail(file)
      .or_else(|| s.call.number_error.map(|(_, why)| why.to_owned()))
  })
}
