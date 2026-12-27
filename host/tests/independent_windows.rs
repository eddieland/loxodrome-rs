//! Independent paired parks. An exhaustive scan of the uncut park predicts
//! each value and key before either host runs. Compare all definite answers,
//! including those at the edge. Measure abstentions separately, in particular
//! when the required footprint fits with ten metres to spare.
#[path = "independent_windows/park.rs"]
mod park;
#[path = "independent_windows/rules.rs"]
mod rules;

use std::collections::BTreeMap;

use loxodrome_host::pieces::{Pieces, Status};
use loxodrome_host::{Host, Rule, report_recording};
use serde_json::{Value, json};

#[derive(Default, Debug)]
struct Counts {
  passed: usize,
  findings: usize,
  gaps: usize,
  wrong: usize,
  unsupported: usize,
  covered: usize,
  uncertain_border: usize,
  cropped_flips: usize,
  covered_gaps: usize,
  deep: usize,
  deep_gaps: usize,
}

impl Counts {
  fn check(&mut self, index: usize, jobs: &[park::Job], window: bool, report: &Value) {
    assert_eq!(report["stopped"], json!([]), "park {index}: {report}");
    assert_eq!(report["problems"], json!([]), "park {index}: {report}");
    assert_eq!(report["not_in_data"], json!({}));
    let mut answers = BTreeMap::new();
    for list in ["passed", "findings", "gaps"] {
      for one in report[list].as_array().unwrap() {
        let key = one.as_str().or_else(|| one["key"].as_str()).unwrap();
        assert!(
          answers.insert(key, (list, one)).is_none(),
          "park {index}: duplicate {key}"
        );
      }
    }
    for job in jobs.iter().filter(|job| !window || job.retained) {
      let key = job.key.as_str();
      let (list, one) = answers
        .remove(key)
        .unwrap_or_else(|| panic!("park {index}: missing {key}, got {report}"));
      let covered = !window || job.margin_m > park::GUARD_M;
      let outside = window && job.margin_m < -park::GUARD_M;
      self.uncertain_border += usize::from(!covered && !outside);
      self.cropped_flips += usize::from(window && job.cropped <= job.limit && job.measured > job.limit);
      if window && covered {
        assert_eq!(job.cropped, job.measured, "park {index}: incomplete input for {key}");
      }
      self.covered += usize::from(covered);
      self.deep += usize::from(window && job.deep);
      let wrong = match list {
        "gaps" => {
          self.gaps += 1;
          self.covered_gaps += usize::from(covered);
          self.deep_gaps += usize::from(window && job.deep);
          assert_eq!(one["rule"], job.rule);
          assert_eq!(one["reason"], "outside_coverage", "park {index}: {one}");
          assert_eq!(one["about"], if job.rule == "kiosk.load" { "seat" } else { "tree" });
          continue;
        }
        "passed" => {
          self.passed += 1;
          job.measured > job.limit
        }
        "findings" => {
          self.findings += 1;
          job.measured <= job.limit
            || one["rule"] != job.rule
            || one["measured"] != job.measured
            || one["limit"]["value"] != job.limit
            || one["limit"]["certain"] != true
            || one["at"]["lon_ndeg"] != job.at[0]
            || one["at"]["lat_ndeg"] != job.at[1]
        }
        _ => unreachable!(),
      };
      if (wrong || outside) && self.wrong + self.unsupported < 3 {
        eprintln!(
          "park {index}, {key}: {} against {}, covered={covered}, got {one}",
          job.measured, job.limit
        );
      }
      self.wrong += usize::from(wrong);
      // A lucky guess beyond the promised region is still a failure.
      self.unsupported += usize::from(outside);
    }
    assert!(answers.is_empty(), "park {index}: unexpected {answers:?}");
  }
}

fn compare(parks: usize) {
  let (schema, bytes) = rules::modules();
  let modules: Vec<_> = bytes.iter().map(Vec::as_slice).collect();
  let mut pieces = Pieces::new(&schema, &modules, "", &Default::default(), &Default::default()).unwrap();
  pieces.record_passes(true);
  let host = Host::new().unwrap();
  let mut rules: Vec<_> = modules
    .iter()
    .map(|b| Rule::new(&host, &schema, b, &[]).unwrap())
    .collect();
  let mut totals: [[Counts; 2]; 2] = Default::default();
  let mut per_rule = BTreeMap::new();
  for index in 0..parks {
    let park = park::generate(index);
    for job in park.jobs.iter().filter(|j| j.retained && j.deep) {
      *per_rule.entry(job.rule).or_insert(0) += 1;
    }
    for (i, data) in [&park.complete, &park.window].into_iter().enumerate() {
      let whole = report_recording(&schema, data, &mut rules, "", true).unwrap();
      totals[i][0].check(index, &park.jobs, i == 1, &whole);
      let cut = pieces.cut(data, &park.cuts, usize::MAX).unwrap();
      assert!(cut.plan.pieces.len() > 1);
      let replies = cut
        .plan
        .pieces
        .iter()
        .zip(&cut.rows)
        .rev()
        .map(|(piece, rows)| pieces.work(piece, rows).unwrap())
        .collect();
      let joined = pieces.join(&cut.plan, replies).unwrap();
      totals[i][1].check(index, &park.jobs, i == 1, &joined.report);
      assert_eq!(joined.report.to_string(), whole.to_string(), "park {index}");
      assert_eq!(
        joined.jobs.len(),
        park.jobs.iter().filter(|j| i == 0 || j.retained).count()
      );
      for job in joined.jobs {
        let said = job.said.as_ref().unwrap();
        let status = if !said["gaps"][0].is_null() {
          Status::NoVerdict
        } else if !said["findings"][0].is_null() {
          Status::Findings
        } else {
          assert!(said["passed"][0].is_string());
          Status::Passed
        };
        assert_eq!(job.status, status);
      }
    }
  }
  eprintln!("{parks} parks. Deep, certain jobs by rule: {per_rule:?}");
  for (scope, counts) in ["complete", "window"].into_iter().zip(&totals) {
    for (host, tally) in ["whole", "pieces"].into_iter().zip(counts) {
      eprintln!("{scope}, {host}: {tally:?}");
    }
  }
  for tally in totals.iter().flatten() {
    assert_eq!(tally.wrong, 0);
    assert_eq!(tally.unsupported, 0);
    assert_eq!(tally.deep_gaps, 0);
    assert_eq!(tally.covered_gaps, 0);
  }
}

#[test]
fn small_sample() {
  compare(8);
}

#[test]
#[ignore = "1,000 complete parks, their windows and both sets of checked pieces"]
fn thousand_parks() {
  compare(1000);
}
