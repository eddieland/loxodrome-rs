//! Which function and line of the author a place in a module is from.

use std::borrow::Cow;

use addr2line::{Context, LookupResult};
use gimli::{EndianRcSlice, LittleEndian};
use wasmparser::{Parser, Payload};

use crate::stack::Named;

/// Index in the rule's file list and one-based line number.
pub type Site = (usize, u32);

/// What the build left in a module about that: `lox-compile --lines` and
/// `lox-schema finish-lines`.
#[derive(Default)]
pub struct Lines {
  context: Option<Context<EndianRcSlice<LittleEndian>>>,
  /// DWARF counts from here.
  code: usize,
  /// The files of the author, as the rule names them.
  files: Vec<String>,
}

impl Lines {
  /// # Errors
  /// It is no module, or its lines cannot be read.
  pub fn new(module: &[u8], files: Vec<String>) -> Result<Self, String> {
    let mut code = 0;
    for payload in Parser::new(0).parse_all(module) {
      let payload = payload.map_err(|error| error.to_string())?;
      if let Payload::CodeSectionStart { unchecked_range, .. } = payload {
        code = unchecked_range.start as usize;
      }
    }
    let dwarf = gimli::Dwarf::load(|id| {
      let data = loxodrome_digest::module::section(module, id.name()).unwrap_or_default();
      Ok::<_, gimli::Error>(EndianRcSlice::new(data.into(), LittleEndian))
    });
    let has_lines = loxodrome_digest::module::section(module, ".debug_line").is_some();
    let context = dwarf.and_then(Context::from_dwarf).map_err(|error| error.to_string())?;
    Ok(Self {
      context: has_lines.then_some(context),
      code,
      files,
    })
  }

  /// Without lines a profile can still say which words a rule asks.
  pub const fn are_there(&self) -> bool {
    self.context.is_some()
  }

  /// The innermost line of the rule at this instruction, including inlined
  /// calls.
  pub fn site(&self, offset: usize) -> Option<Site> {
    let named = self.at(offset).into_iter().find(|one| !one.file.is_empty())?;
    Some((self.files.iter().position(|file| *file == named.file)?, named.line))
  }

  pub fn source(&self, (file, line): Site) -> (&str, u32) {
    (&self.files[file], line)
  }

  /// The functions at this place of the module, the innermost first: more than
  /// one where a compiler has put one into the other.
  pub fn at(&self, place: usize) -> Vec<Named> {
    let Some(context) = &self.context else {
      return Vec::new();
    };
    let LookupResult::Output(Ok(mut frames)) = context.find_frames((place.saturating_sub(self.code)) as u64) else {
      return Vec::new();
    };
    let mut all = Vec::new();
    while let Ok(Some(frame)) = frames.next() {
      let name = frame.function.and_then(|one| one.demangle().map(Cow::into_owned).ok());
      let place = frame.location;
      let file = place.as_ref().and_then(|place| place.file).unwrap_or_default();
      let line = place.as_ref().and_then(|place| place.line).unwrap_or(0);
      all.push(Named {
        name: short(&name.unwrap_or_default()),
        // One that the author did not write counts as a part of the language.
        file: self.own(file).filter(|_| line > 0).unwrap_or_default().to_owned(),
        line,
      });
    }
    all
  }

  /// The file as the rule names it, if its author wrote it.
  pub fn own(&self, file: &str) -> Option<&str> {
    let is_it = |own: &&String| {
      let before = file.strip_suffix(own.as_str());
      before.is_some_and(|before| before.is_empty() || before.ends_with('/'))
    };
    self.files.iter().find(is_it).map(String::as_str)
  }
}

/// `park::rules::depth::{closure#0}` is `depth`, and inside of it.
fn short(name: &str) -> String {
  // Of `<A as B>::c` and `a::b::<C>::d` only the last word.
  let mut depth = 0;
  let mut flat = String::new();
  for (at, letter) in name.char_indices() {
    match letter {
      '<' => depth += 1,
      '>' if name[..at].ends_with('-') => {}
      '>' => depth -= 1,
      _ if depth == 0 => flat.push(letter),
      _ => {}
    }
  }
  let last = flat
    .split("::")
    .filter(|part| !part.is_empty() && !part.starts_with('{'));
  let last = last.last().unwrap_or(name).trim();
  // The reader of rules in TypeScript puts what is behind a `%`, to tell two of
  // one name apart.
  last.split('%').next().unwrap_or(last).to_owned()
}

#[cfg(test)]
mod tests {
  use super::short;

  #[test]
  fn a_function_is_called_by_its_own_name() {
    for (name, meant) in [
      ("swing_room", "swing_room"),
      ("park::rules::post_near::judge", "judge"),
      ("park::rules::post_near::judge::{closure#0}", "judge"),
      ("<alloc::vec::Vec<f64>>::push", "push"),
      ("max%%2", "max"),
      ("<core::iter::Map<A, fn(u8) -> u8> as Iterator>::fold::<f64>", "fold"),
    ] {
      assert_eq!(short(name), meant);
    }
  }
}
