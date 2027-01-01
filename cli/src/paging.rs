//! Which slice of its lists a call asks for.

use clap::ArgMatches;

use crate::commands;
use crate::format::{Format, Mode};

/// The slice of each list that the envelope gives, or everything.
pub(crate) fn page(name: &str, given: &ArgMatches, format: &Format) -> Result<Option<(usize, usize)>, String> {
  if !commands::PAGED.contains(&name) || format.mode == Mode::Plain {
    return Ok(None);
  }
  let offset = given.get_one::<i64>("offset").copied().unwrap_or_default();
  let limit = given.get_one::<i64>("limit").copied();
  let (full, spill) = (given.get_flag("full"), name == "judge" && given.contains_id("spill"));
  let limit = match (usize::try_from(offset), limit.map(usize::try_from)) {
    (Ok(_), None) => None,
    (Ok(_), Some(Ok(limit))) if limit > 0 => Some(limit),
    _ => return Err("Use a positive --limit and a nonnegative --offset.".into()),
  };
  if full && offset > 0 {
    return Err("Omit --offset to request the full result.".into());
  }
  let paging = full || offset > 0 || limit.is_some();
  if paging && format.mode == Mode::Text {
    return Err("Use --json for paging.".into());
  }
  let limit = if paging {
    limit.or((!full).then_some(10))
  } else {
    (format.is_automatic() && !spill).then_some(10)
  };
  if limit.is_some() && spill {
    return Err("Use --full with --spill to stream all results.".into());
  }
  Ok(limit.map(|limit| (usize::try_from(offset).unwrap_or_default(), limit)))
}
