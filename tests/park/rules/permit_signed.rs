//! Has the inspector signed the permit?

use loxodrome_rules::{AtMost, Example, Judged, Rule, example, measured};

use crate::kinds::Permit;

pub const RULE: Rule<i64> = Rule::new("permit.signed", 1, AtMost("max_unsigned"));

pub fn judge(permit: Permit) -> Judged<i64> {
  Ok(measured(i64::from(!permit.signed()?)))
}

pub fn examples() -> Vec<Example> {
  let permit = || Permit::draw("P", &[]);
  vec![
    example("Signed", [permit().with(Permit::SIGNED, true)]),
    example("Unsigned", [permit().with(Permit::SIGNED, false)]).fails("P", 1, None),
    example("Unknown", [permit()]).no_verdict("P", "missing_value"),
  ]
}
