//! Private results of consecutive independent calls. The host checks the
//! combined budget before giving any of these to the reporting thread.

use std::collections::BTreeMap;

use serde_json::Value;

use super::super::{on, reuse, with};

/// Unsorted answers and their dependencies for consecutive subjects.
pub struct Batch {
  cache: reuse::Cache,
  findings: Vec<Value>,
  gaps: Vec<Value>,
  missing: BTreeMap<String, u32>,
}

/// Only for a whole new run without cross-subject observations or selectors.
pub fn ready(number: i32) -> bool {
  on(number, |rule| {
    Ok(
      rule.settings.exceptions.is_empty()
        && rule.trace.is_none()
        && rule.passed.is_none()
        && rule.reads.is_none()
        && rule
          .cache
          .as_ref()
          .is_some_and(|c| c.readings.is_empty() || c.map != with(|s| s.map_stamp())),
    )
  })
  .unwrap_or(false)
}

/// Finish a worker's last call, retaining the original unsorted order.
/// Any error requires rerunning the entire rule on one thread.
pub fn take(number: i32) -> Option<Batch> {
  on(number, |rule| {
    rule.finish();
    if rule.wrong.is_some() {
      return Ok(None);
    }
    Ok(rule.cache.take().map(|cache| Batch {
      cache,
      findings: std::mem::take(&mut rule.findings),
      gaps: std::mem::take(&mut rule.gaps),
      missing: std::mem::take(&mut rule.not_in_data),
    }))
  })
  .ok()
  .flatten()
}

/// Join in subject order before the ordinary report sort. Supply only
/// complete batches from this same rule, settings and shared snapshot.
pub fn join(number: i32, batches: Vec<Batch>) -> bool {
  on(number, |rule| {
    let mut cache = reuse::Cache {
      map: with(|s| s.map_stamp()),
      ..Default::default()
    };
    cache
      .readings
      .reserve(batches.iter().map(|b| b.cache.readings.len()).sum());
    for batch in batches {
      rule.findings.extend(batch.findings);
      rule.gaps.extend(batch.gaps);
      for (name, n) in batch.missing {
        *rule.not_in_data.entry(name).or_default() += n;
      }
      cache.skipped = cache.skipped.saturating_add(batch.cache.skipped);
      cache.readings.extend(batch.cache.readings);
    }
    rule.cache = Some(cache);
    Ok(true)
  })
  .unwrap_or(false)
}
