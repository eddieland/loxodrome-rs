//! One trusted source module at a time. The normal host still starts a
//! fresh Wasm instance, runs the comparisons and assembles the report.

mod split;

use loxodrome_engine::{judge, session};
use serde_json::Value;

use crate::{Rule, report_open};

#[derive(PartialEq, Eq)]
pub(super) enum Tracking {
  Off,
  Calls,
  Grew,
}

impl Rule {
  /// Opt in only for compiler-generated modules whose calls are independent.
  /// A measurement module can keep its own state across subjects. In that
  /// case, or for arbitrary Rust, reuse only the indexed map.
  pub fn follow(&mut self, independent: bool) {
    let eligible = independent && self.measures.is_empty();
    self.tracking = if eligible { Tracking::Calls } else { Tracking::Off };
    self.remember(eligible);
  }

  /// Replace the selected, exclusively owned map from its old and new JSON.
  /// On false the caller must discard the map and reopen the new input.
  pub fn patch_map(&self, previous: &str, next: &str) -> bool {
    judge::watch::patch(self.number, previous, next)
  }

  /// As [report_open] for one rule after [Self::follow] and [Self::lay].
  /// Replay never buys additional fuel. If the full cost could stop the
  /// rule, let the ordinary fresh run locate and diagnose that stop.
  ///
  /// # Errors
  /// The profile or the open map is invalid.
  pub fn watched_report(&mut self, profile: &str) -> Result<Value, String> {
    let report = report_open(std::slice::from_mut(self), profile);
    if self.tracking == Tracking::Off {
      return report;
    }
    let clean = report
      .as_ref()
      .is_ok_and(|r| r["stopped"][0].is_null() && r["tried"]["stopped"][0].is_null());
    if clean && self.tracking == Tracking::Calls && judge::watch::skipped(self.number) <= self.running.budget().2 {
      return report;
    }
    self.follow(false);
    let fresh = report_open(std::slice::from_mut(self), profile);
    self.follow(true);
    fresh
  }

  /// Replay the first subject of a recorded key, including *all* its links
  /// and emissions. Use a fresh rule with [Self::observe], only after the
  /// full judgement succeeded and only for independent calls. A measurement
  /// module can carry state, so it still requires a full replay.
  ///
  /// # Errors
  /// As [Self::all], or the subject is absent, rejected or of another kind.
  pub fn for_decision(&mut self, key: &str) -> Result<Value, String> {
    if !self.measures.is_empty() {
      return self.all();
    }
    let prefix = judge::result_key(self.id(), [""], []);
    let subject = key
      .strip_prefix(&prefix)
      .ok_or("the key belongs to another rule")?
      .split(['/', '@', '#'])
      .next()
      .unwrap_or_default();
    // Split before decoding and restore % last, so an id containing
    // the literal text %2F is distinct from one containing a slash.
    let name = subject
      .replace("%2F", "/")
      .replace("%40", "@")
      .replace("%23", "#")
      .replace("%25", "%");
    let kinds = self.first_kinds();
    let thing = session::with(|s| {
      let map = s.map()?;
      let t = map.ids.find(&name)?;
      kinds.contains(&map.kind(t)).then_some(t)
    })
    .ok_or("the selected key has no accepted subject of this kind")?;
    self.start()?;
    let done = self.on_things(vec![thing]);
    let report = judge::judge_said(self.number);
    done?;
    if self.running.grew() {
      return Err("the rule grew its memory during replay".into());
    }
    report
  }

  pub(super) fn record_call(&mut self) {
    // Linear memory can survive calls. After growth even an allocator's
    // fuel use can depend on earlier calls. Never carry those readings.
    if self.running.grew() {
      self.tracking = Tracking::Grew;
    } else {
      judge::watch::completed(self.number, self.running.steps);
    }
  }
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use crate::{Host, Rule, open_map, report_open};

  fn posts(x: i32) -> String {
    let rows: Vec<_> = (0..40)
      .map(|i| json!({"id":format!("P{i}"),"geometry":[if i == 1 { x } else { 40000 * i }, 0]}))
      .collect();
    json!({"crs":"OGC:CRS84","post":rows}).to_string()
  }

  fn module(extra: &str) -> Result<(String, Rule), String> {
    let layout = loxodrome_schema::read(
      "park.toml",
      r#"
name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Post]
about = "A post."
[kind.Post.geometry]
holds = "point"
required = true
about = "Centre."
"#,
    )?;
    let section = json!({
      "format":3, "words_of_core":3, "schema":layout.digest(),
      "rule":{"id":"post.close","version":1,"text":"Count close posts.","kind":"post","numbers":[],
        "reach":{"count":1,"unit":"m","of":"Length"},
        "limit":{"name":"max_close","value":0,"stricter":1,"why":"Room to walk."}},
      "examples":[]
    })
    .to_string()
    .replace('"', "\\\"");
    let bytes = wat::parse_str(format!(
      r#"(module
      (import "core" "list_new" (func $new (result i32)))
      (import "core" "list_add" (func $add (param i32 f64) (result i32)))
      (import "core" "near_thing" (func $near (param i32 i32 f64) (result i32)))
      (import "core" "list_count" (func $count (param i32) (result i32)))
      (memory (export "memory") 1)
      (global $calls (mut i32) (i32.const 0))
      (func (export "judge") (param $first i32) (param i32) (result i32) (local $k i32)
        (local.set $k (call $new))
        (drop (call $add (local.get $k) (f64.const 0)))
        (i64.store (i32.const 16) (i64.extend_i32_s
          (call $count (call $near (local.get $first) (local.get $k) (f64.const 1000000)))))
        (i32.store (i32.const 24) (i32.const -1))
        {extra}
        (i32.const 0))
      (@custom "rule" "{section}"))"#
    ))
    .unwrap();
    let schema = layout.json();
    let rule = Rule::new(&Host::new()?, &schema, &bytes, &[])?;
    Ok((schema, rule))
  }

  #[test]
  fn a_live_decision_replays_one_subject_with_the_original_map() -> Result<(), String> {
    let (layout, mut rule) = module("")?;
    let map = open_map(&layout, &posts(1000).replace(r#""P1""#, r##""A@/%2F#""##))?;
    let key = "post.close/A%40%2F%252F%23";
    let full = rule.all()?;
    assert_eq!(full["findings"].as_array().unwrap().len(), 2);
    let selected = rule.for_decision(key)?;
    assert_eq!(rule.asked().judged, 1);
    assert_eq!(selected["findings"], json!([full["findings"][0]]));
    assert_eq!(selected["findings"][0]["key"], key);
    assert!(rule.for_decision("other.rule/P0").is_err());
    assert!(rule.for_decision("post.close/absent").is_err());
    assert_eq!(rule.all()?, full);
    loxodrome_engine::session::drop_map(map);
    Ok(())
  }

  #[test]
  fn entering_and_leaving_an_empty_search() -> Result<(), String> {
    let (layout, mut rule) = module("")?;
    let (_, mut fresh) = module("")?;
    let away = posts(40000);
    let near = posts(1000);
    let map = open_map(&layout, &away)?;
    rule.follow(true);
    assert_eq!(rule.watched_report("")?["findings"], json!([]));
    assert_eq!(rule.asked().judged, 40);
    for (a, b, count) in [(&away, &near, 2), (&near, &away, 0)] {
      rule.lay(&layout, "", "")?;
      assert!(rule.patch_map(a, b));
      let edited = rule.watched_report("")?;
      assert_eq!(rule.asked().judged, 2);
      assert_eq!(edited["findings"].as_array().unwrap().len(), count);
      let other = open_map(&layout, b)?;
      let expected = report_open(std::slice::from_mut(&mut fresh), "")?;
      assert_eq!(edited.to_string(), expected.to_string());
      loxodrome_engine::session::drop_map(other);
      loxodrome_engine::session::select(map);
    }
    loxodrome_engine::session::drop_map(map);
    Ok(())
  }

  #[test]
  fn replay_cannot_evade_an_aggregate_stop() -> Result<(), String> {
    let (layout, mut rule) = module("")?;
    let (_, mut fresh) = module("")?;
    let map = open_map(&layout, &posts(40000))?;
    rule.follow(true);
    rule.watched_report("")?;
    rule.lay(&layout, "", "")?;
    rule.step_limit = Some(400000);
    fresh.step_limit = rule.step_limit;
    assert!(rule.patch_map(&posts(40000), &posts(1000)));
    let edited = rule.watched_report("")?;
    let expected = report_open(std::slice::from_mut(&mut fresh), "")?;
    assert!(!expected["stopped"][0].is_null());
    assert_eq!(edited.to_string(), expected.to_string());
    assert_eq!(rule.asked().judged, fresh.asked().judged);
    loxodrome_engine::session::drop_map(map);
    Ok(())
  }

  #[test]
  fn hidden_state_and_memory_growth_require_a_full_run() -> Result<(), String> {
    let state = r#"
      (global.set $calls (i32.add (global.get $calls) (i32.const 1)))
      (i64.store (i32.const 16) (i64.extend_i32_s (global.get $calls)))"#;
    for (body, independent) in [(state, false), ("(drop (memory.grow (i32.const 1)))", true)] {
      let (layout, mut rule) = module(body)?;
      let map = open_map(&layout, &posts(40000))?;
      rule.follow(independent);
      rule.watched_report("")?;
      rule.lay(&layout, "", "")?;
      assert!(rule.patch_map(&posts(40000), &posts(1000)));
      let edited = rule.watched_report("")?;
      assert_eq!(rule.asked().judged, 40);
      rule.follow(false);
      assert_eq!(edited, rule.watched_report("")?);
      loxodrome_engine::session::drop_map(map);
    }
    Ok(())
  }

  #[test]
  fn full_watch_and_next_edit_across_worker_boundaries() -> Result<(), String> {
    let (layout, mut live) = module("")?;
    let (_, mut fresh) = module("")?;
    let park = |offset: usize| {
      let rows: Vec<_> = (0..16384)
        .map(|i| {
          let x = if i == 8192 { 8191 * 40000 + offset } else { i * 40000 };
          json!({"id":format!("P{i}"),"geometry":[x, 0]})
        })
        .collect();
      json!({"crs":"OGC:CRS84","post":rows}).to_string()
    };
    let near = park(1000);
    let away = park(40000);
    let map = open_map(&layout, &near)?;
    live.follow(true);
    live.lay(&layout, "", "")?;
    let expected = report_open(std::slice::from_mut(&mut fresh), "")?;
    let got = live.watched_report("")?;
    assert_eq!(expected.to_string(), got.to_string());
    assert_eq!(live.asked().judged, 16384);
    assert_eq!(live.asked().steps, fresh.asked().steps);
    assert_eq!(live.asked().words, fresh.asked().words);
    live.lay(&layout, "", "")?;
    assert!(live.patch_map(&near, &away));
    let edited = live.watched_report("")?;
    assert_eq!(live.asked().judged, 2);
    let other = open_map(&layout, &away)?;
    let expected = report_open(std::slice::from_mut(&mut fresh), "")?;
    assert_eq!(expected.to_string(), edited.to_string());
    loxodrome_engine::session::drop_map(other);
    loxodrome_engine::session::drop_map(map);
    Ok(())
  }
}
