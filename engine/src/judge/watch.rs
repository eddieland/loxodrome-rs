//! Retain readings only while their dependencies remain valid. For the
//! native watch host and modules whose calls are independent.

pub mod split;

use super::{on, with};
use crate::rows;

/// After one successful guest call, remember its fuel and the rows it read.
/// An unusually wide walk still supports limit edits on the same map.
pub fn completed(number: i32, steps: u64) {
  let _ = on(number, |rule| {
    if let (Some(cache), Some(key)) = (&mut rule.cache, rule.now)
      && let Some(job) = cache.readings.get_mut(&key)
    {
      job.steps = steps;
      with(|s| {
        if !s.call.interpolated_search {
          let inputs = s.touched();
          if inputs.len() <= 64 {
            job.inputs = inputs.into();
          }
        }
      });
    }
    Ok(())
  });
}

/// Fuel for calls avoided since the last change of settings, including
/// repeated links. The host must still have this many steps available.
pub fn skipped(number: i32) -> u64 {
  on(number, |rule| Ok(rule.cache.as_ref().map_or(0, |cache| cache.skipped))).unwrap_or(u64::MAX)
}

/// Try replacing the selected JSON snapshot. The caller owns the exclusive
/// map and must supply its previous complete input. On false discard the map
/// and load the new snapshot in full, including for a possible refusal.
pub fn patch(number: i32, previous: &str, next: &str) -> bool {
  on(number, |rule| {
    Ok(with(|s| {
      let before = s.map_stamp();
      let Some(map) = s.map_mut() else { return false };
      let Some(changed) = rows::patch::replace(map, previous, next) else {
        return false;
      };
      let Some(cache) = rule.cache.as_mut().filter(|c| c.map == before) else {
        return true;
      };
      if cache.readings.is_empty() || changed.len() > map.ids.count() / 5 {
        cache.readings.clear();
        return true;
      }

      // Reads include both subjects, link owners and every hit of each
      // search. That covers a departure. For arrivals, mark search origins
      // even when the search found nothing before. A whole drawing's box
      // also encloses each vertex. Pad the reverse query beyond the half
      // micrometre allowed on reach, including floating-point expansion.
      let mut dirty = vec![false; map.ids.count()];
      let mut remaining = dirty.len().saturating_mul(8);
      for thing in changed {
        dirty[thing as usize] = true;
        if let Some(reach) = rule.reach {
          let origins = map.tree().around(map.ecef(thing), reach / 1e6 + 0.001);
          if origins.len() > remaining {
            cache.readings.clear();
            return true;
          }
          remaining -= origins.len();
          for origin in origins {
            dirty[origin as usize] = true;
          }
        }
      }
      cache
        .readings
        .retain(|_, job| !job.inputs.is_empty() && job.inputs.iter().all(|&t| dirty.get(t as usize) == Some(&false)));
      cache.map = s.map_stamp();
      true
    }))
  })
  .unwrap_or(false)
}
