//! Browser build, for `page/core.mjs`.
//!
//! Numbers go straight in and out. A text goes in as memory from
//! [`text_alloc`], and comes out with its length in front.

use std::alloc::{Layout, alloc, dealloc};
use std::borrow::Cow;

use loxodrome_digest::codes::Code;

use crate::map::{Map, Thing};
use crate::schema::Schema;
use crate::session::{WORDS, with};
use crate::{each_call, each_step, each_word, example, judge, measures, rows};

const HEADER: usize = 8;

macro_rules! export {
  ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
    $(
      #[unsafe(no_mangle)]
      extern "C" fn $name($($value: $kind),*) -> $gives {
        crate::session::$name($($value),*)
      }
    )*
  };
}
// Link guests straight to WebAssembly. Trap before the guest can see a
// failed read. Return from the operation (and release any session borrow
// and stack storage) before trapping, since the host reuses this instance.
macro_rules! word {
  ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
    $(
      #[unsafe(no_mangle)]
      extern "C" fn $name($($value: $kind),*) -> $gives {
        #[inline(never)]
        fn run($($value: $kind),*) -> $gives {
          crate::session::$name($($value),*)
        }
        let answer = run($($value),*);
        if crate::session::read_status() != 0 {
          core::arch::wasm32::unreachable();
        }
        answer
      }
    )*
  };
}
each_word!(word);
each_call!(export);

macro_rules! export_step {
  ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
    $(
      #[unsafe(no_mangle)]
      extern "C" fn $name($($value: $kind),*) -> $gives {
        crate::judge::$name($($value),*)
      }
    )*
  };
}
each_step!(export_step);

/// Reserve some bytes.
#[unsafe(no_mangle)]
extern "C" fn text_alloc(length: usize) -> *mut u8 {
  let Ok(layout) = Layout::from_size_align(length.max(1), HEADER) else {
    return std::ptr::null_mut();
  };
  // SAFETY: the layout has a size of at least one byte.
  unsafe { alloc(layout) }
}

/// Free memory from any function here.
///
/// # Safety
/// `address` must come from one of these functions, with the same `length`, and
/// must not be used again.
#[unsafe(no_mangle)]
unsafe extern "C" fn text_free(address: *mut u8, length: usize) {
  if let Ok(layout) = Layout::from_size_align(length.max(1), HEADER)
    && !address.is_null()
  {
    // SAFETY: the caller passes what `text_alloc` got.
    unsafe { dealloc(address, layout) }
  }
}

/// # Safety
/// `address` must point at `length` initialized bytes.
unsafe fn text<'a>(address: *const u8, length: usize) -> Cow<'a, str> {
  // SAFETY: guaranteed by the caller.
  String::from_utf8_lossy(unsafe { std::slice::from_raw_parts(address, length) })
}

fn reply(text: &str) -> *mut u8 {
  let out = text_alloc(text.len() + HEADER);
  if !out.is_null() {
    // SAFETY: `out` has room for both and is a new allocation, so nothing
    // overlaps.
    unsafe {
      std::ptr::copy_nonoverlapping((text.len() as u32).to_le_bytes().as_ptr(), out, 4);
      std::ptr::copy_nonoverlapping(text.as_ptr(), out.add(HEADER), text.len());
    }
  }
  out
}

/// JSON of an answer, or of what is wrong.
fn answer<T: serde::Serialize>(said: Result<T, String>) -> *mut u8 {
  let text = match said {
    Ok(said) => serde_json::to_string(&(true, said)),
    Err(wrong) => serde_json::to_string(&(false, wrong)),
  };
  reply(&text.unwrap_or_default())
}

fn on_map<T>(call: impl FnOnce(&mut Map) -> Result<T, String>) -> Result<T, String> {
  with(|session| call(session.map_mut().ok_or("no map is open")?))
}

/// The calls of the Python build that take or give a text, by name. Each takes
/// one text and one number.
///
/// # Safety
/// Each address must point at as many initialized bytes.
#[unsafe(no_mangle)]
unsafe extern "C" fn text_call(
  name: *const u8,
  name_length: usize,
  given: *const u8,
  given_length: usize,
  number: i32,
) -> *mut u8 {
  // SAFETY: guaranteed by the caller.
  let (name, given) = unsafe { (text(name, name_length), text(given, given_length)) };
  let thing = number as Thing;
  match &*name {
    "open_map" => {
      let map = Schema::read(&given).and_then(Map::new);
      answer(map.map(|map| with(|session| session.hold_map(map))))
    }
    "fatal" => answer(two(&given).map(|[layout, data, error]: [String; 3]| rows::refused(&layout, &data, &error))),
    "edit" => answer(on_map(|map| rows::edit(map, &given))),
    "validation" => answer(crate::session::validation(&given)),
    "missing_tables" => answer(two(&given).map(crate::session::missing_tables)),
    #[cfg(feature = "pieces")]
    "piece_validation" => answer(
      two(&given).and_then(|(profile, findings): (String, Vec<serde_json::Value>)| {
        crate::settings::validation(&profile, findings)
      }),
    ),
    // Enumerating subjects must not advance the revision used by replay.
    "subjects" => answer(two(&given).and_then(|kinds: Vec<u8>| {
      with(|session| Some(session.map()?.subjects(&kinds))).ok_or_else(|| "no map is open".to_owned())
    })),
    "things" => answer(
      with(|session| Some(session.map()?.things(number as u8).collect::<Vec<_>>()))
        .ok_or_else(|| "no map is open".to_owned()),
    ),
    "id_of" => answer(Ok(on_known(|map| map.id(thing).to_owned()))),
    "text" => answer(Ok(on_known(|map| map.texts.name(thing).to_owned()))),
    "words" => answer(Ok(WORDS)),
    "diagnostic" => answer(
      Code::named(&given)
        .map(Code::id)
        .ok_or_else(|| format!("Unknown diagnostic {given}")),
    ),
    "open_diagnostic" => answer(two(&given).map(|[schema, rule, file, profile]: [String; 4]| {
      judge::open_diagnostic(&schema, &rule, &file, &profile).map_err(|e| (e.message, e.code.id()))
    })),
    "example_suite" => answer(Ok(example::suite(number).map_err(|e| (e.message, e.code.id())))),
    "example_problem" => answer(two(&given).map(|(rule, at)| {
      example::difference(rule, at)
        .map(|problem| problem.map(|e| (e.message, e.code.id())))
        .map_err(|e| (e.message, e.code.id()))
    })),
    "open_rule" => answer(
      two(&given)
        .and_then(|[schema, rule, file, profile]: [String; 4]| judge::open_rule(&schema, &rule, &file, &profile)),
    ),
    "rule_facts" => answer(judge::rule_facts(number)),
    "fault" => answer(Ok(loxodrome_digest::module::fault(number as u32, &given))),
    "fault_problem" => {
      let fault = number as u32;
      answer(Ok((
        loxodrome_digest::module::fault(fault, &given),
        loxodrome_digest::module::fault_code(fault, &given).id(),
      )))
    }
    "rule_problem" => answer(Ok(
      crate::session::rule_problem(&given).map(|e| (e.message, e.code.id())),
    )),
    "rule_error" => answer(Ok(crate::session::rule_error(&given))),
    "near_error" => answer(Ok(crate::session::near_error())),
    "rule_notes" => answer(judge::rule_notes(number)),
    "strangers" => {
      answer(two(&given).and_then(|(profile, ids): (String, Vec<String>)| crate::settings::strangers(&profile, &ids)))
    }
    "rule_texts" => answer(judge::rule_texts(number)),
    "report_texts" => answer(judge::report_texts(number)),
    "measures_facts" => answer(measures::measures_facts(number)),
    "measures_texts" => answer(measures::measures_texts(number)),
    "drop_measures" => answer(Ok(measures::drop_measures(number))),
    "judge_near" => answer(two(&given).and_then(|(rule, thing)| judge::judge_near(rule, thing))),
    "judge_result" => {
      let result = judge::judge_result(number).map_err(|e| (e.message, e.code.id()));
      #[cfg(feature = "pieces")]
      let result = result.map(|mut said| {
        said.sort_all_objects();
        said
      });
      answer(Ok(result))
    }
    #[cfg(not(feature = "pieces"))]
    "judge_said" => answer(judge::judge_said(number)),
    #[cfg(feature = "pieces")]
    "judge_said" => answer(judge::judge_said(number).map(|mut said| {
      said.sort_all_objects();
      said
    })),
    "example_count" => answer(example::example_count(number)),
    "example_open" => answer(two(&given).and_then(|(rule, at)| example::example_open(rule, at))),
    "example_differs" => answer(two(&given).and_then(|(rule, at)| example::example_differs(rule, at))),
    #[cfg(feature = "pieces")]
    other if other.starts_with("piece_") => piece_call(other, &given, number),
    _ => answer::<()>(Err(format!("there is no {name}"))),
  }
}

/// Digest the exact bytes supplied to the page host.
///
/// # Safety
/// The caller supplies `length` initialized bytes.
#[unsafe(no_mangle)]
unsafe extern "C" fn text_digest(_: usize, _: usize, module: *const u8, length: usize) -> *mut u8 {
  // SAFETY: guaranteed by the caller.
  reply(&loxodrome_digest::digest(unsafe {
    std::slice::from_raw_parts(module, length)
  }))
}

/// [`measures::open_measures`], the layout of a schema and a module.
///
/// # Safety
/// Each address must point at as many initialized bytes.
#[unsafe(no_mangle)]
unsafe extern "C" fn text_measures(
  layout: *const u8,
  layout_length: usize,
  module: *const u8,
  module_length: usize,
) -> *mut u8 {
  // SAFETY: guaranteed by the caller.
  let (layout, module) = unsafe {
    (
      text(layout, layout_length),
      std::slice::from_raw_parts(module, module_length),
    )
  };
  answer(measures::open_measures(&layout, module))
}

/// Two values in one text.
fn two<T: serde::de::DeserializeOwned>(given: &str) -> Result<T, String> {
  serde_json::from_str(given).map_err(|error| error.to_string())
}

/// Nothing if no map is open, as in the Python build.
fn on_known<T: Default>(call: impl FnOnce(&Map) -> T) -> T {
  with(|session| session.map().map(call).unwrap_or_default())
}

#[cfg(feature = "pieces")]
fn piece_call(name: &str, given: &str, number: i32) -> *mut u8 {
  use loxodrome_digest::json::Unique;

  use crate::pieces::{self, Cuts, Inputs, Job, Manifest, Module, Owners, Plan, Receipt};
  match name {
    "piece_check" => {
      pieces::checking();
      answer(Ok(()))
    }
    "piece_inputs" => answer(two(given).and_then(
      |(module, measures, file, profile, times): (Module, Vec<Module>, String, String, u32)| {
        pieces::inputs(number, &module, &measures, &file, &profile, times)
      },
    )),
    "piece_cut" => answer(two(given).and_then(
      |(layout, data, rules, cuts, max, Unique(owners)): (String, String, Vec<Inputs>, Cuts, usize, Unique)| {
        let owners: Owners = serde_json::from_value(owners).map_err(|error| error.to_string())?;
        pieces::cut_with_owners(&layout, &data, &rules, &cuts, max, &owners)
      },
    )),
    "piece_prepare" => answer(two(given).and_then(
      |(layout, rules, piece, rows): (String, Vec<Inputs>, Manifest, Vec<String>)| {
        pieces::prepare(&layout, &rules, &piece, &rows)
      },
    )),
    "piece_begin" => answer(two(given).and_then(|rule| pieces::begin(number, &rule))),
    "piece_finish_diagnostic" => {
      type JobResult = (Inputs, Job, String, Option<(String, String)>);
      answer(two(given).map(|(rule, job, tag, stopped): JobResult| {
        let error = stopped.map(|(message, code)| Code::lookup(&code).unwrap_or(Code::PieceStop).error(message));
        pieces::finish_diagnostic(number, &rule, &job, &tag, error)
      }))
    }
    "piece_finish" => answer(
      two(given).map(|(rule, job, tag, error): (Inputs, Job, String, Option<String>)| {
        pieces::finish(number, &rule, &job, &tag, error)
      }),
    ),
    "piece_merge" => answer(two(given).and_then(
      |(numbers, rules, plan, replies): (Vec<i32>, Vec<Inputs>, Plan, Vec<Receipt>)| {
        // Workers keep insertion order for a native merger. A page
        // orders JSON keys as in the ordinary page engine.
        let mut result = pieces::merge(&numbers, &rules, &plan, replies)?;
        for problem in &mut result.findings {
          problem.sort_all_objects();
        }
        for one in &mut result.heard {
          one.said.sort_all_objects();
        }
        Ok(result)
      },
    )),
    _ => answer::<()>(Err(format!("there is no {name}"))),
  }
}

#[cfg(feature = "pieces")]
#[unsafe(no_mangle)]
extern "C" fn piece_link(property: i32) {
  crate::pieces::observe_link(property);
}

/// # Safety
/// The module address must point at length initialized bytes.
#[cfg(feature = "pieces")]
#[unsafe(no_mangle)]
unsafe extern "C" fn text_inspect(_: usize, _: usize, module: *const u8, length: usize) -> *mut u8 {
  // SAFETY: the caller provides the complete module buffer.
  answer(crate::pieces::inspect(unsafe {
    std::slice::from_raw_parts(module, length)
  }))
}
