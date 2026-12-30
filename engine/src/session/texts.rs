//! Match borrowed, already validated UTF-8. Never copy or scan an
//! unbounded map value, even when the pattern also comes from the map.

use super::{Session, with};
use crate::judge::{ABSENT, on};

const LIMIT: usize = 4096;

/// Test for a literal substring. Pass −1 for bytes when both operands
/// are text numbers. Otherwise pass zero for part and a list of UTF-8
/// bytes for the pattern. Returns 1 or 0, or −1 on a failed read.
pub fn text_contains(text: i32, part: i32, bytes: i32) -> i32 {
  test(text, part, bytes, |s, p| s.contains(p))
}

/// As for [`text_contains`], anchored at the beginning.
pub fn text_starts_with(text: i32, part: i32, bytes: i32) -> i32 {
  test(text, part, bytes, |s, p| s.starts_with(p))
}

/// As for [`text_contains`], anchored at the end.
pub fn text_ends_with(text: i32, part: i32, bytes: i32) -> i32 {
  test(text, part, bytes, |s, p| s.ends_with(p))
}

fn test(text: i32, part: i32, bytes: i32, matches: fn(&str, &str) -> bool) -> i32 {
  with(|s| {
    let result = s.call.text_rule.and_then(|rule| {
      on(rule, |r| Ok(compare(s, &r.section.texts, text, part, bytes, matches)))
        .ok()
        .flatten()
    });
    result.unwrap_or_else(|| s.bad_answer("invalid text operand"))
  })
}

fn compare(
  s: &mut Session,
  literals: &[String],
  text: i32,
  part: i32,
  bytes: i32,
  matches: fn(&str, &str) -> bool,
) -> Option<i32> {
  // A Rust literal has no entry in the rule's text table. Its library
  // sends at most LIMIT + 1 bytes, enough to detect overflow.
  let mut buffer = [0_u8; LIMIT];
  let pattern = if bytes == -1 {
    None
  } else {
    if part != 0 {
      return None;
    }
    let list = s.full_list(bytes)?;
    if list.len() > LIMIT {
      return Some(too_long(s));
    }
    for (byte, &value) in buffer.iter_mut().zip(list) {
      *byte = value as u8;
      if f64::from(*byte) != value {
        return None;
      }
    }
    Some(std::str::from_utf8(&buffer[..list.len()]).ok()?)
  };
  let lookup = |n: i32| {
    if n >= 0 {
      s.map()?.texts.get(n as u32)
    } else {
      literals
        .get(usize::try_from(ABSENT.checked_sub(n)?).ok()?)
        .map(String::as_str)
    }
  };
  let whole = lookup(text)?;
  let needle = pattern.or_else(|| lookup(part))?;
  if whole.len() > LIMIT || needle.len() > LIMIT {
    return Some(too_long(s));
  }
  Some(i32::from(matches(whole, needle)))
}

fn too_long(s: &mut Session) -> i32 {
  s.block_read("cannot_measure", "text over 4096 UTF-8 bytes".into());
  -1
}
