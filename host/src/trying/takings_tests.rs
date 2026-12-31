//! How much work an example is. Each value that is taken away needs the whole
//! example again, so their number must not grow with it.

use super::*;

/// An example with so many things, of which so many are expected to fail.
fn example(things: usize, failing: usize) -> Value {
  let thing = |at: usize| json!({"kind": "pit", "id": format!("P{at}"), "values": {"depth": 1, "geometry": []}});
  let finding = |at: usize| json!({"on": format!("P{at}"), "value": 1, "at": null});
  json!({
    "name": "crowd",
    "things": (0..things).map(thing).collect::<Vec<_>>(),
    "expect": (0..failing).map(finding).collect::<Vec<_>>(),
  })
}

#[test]
fn a_crowd_needs_no_more_tries_than_a_few_things() {
  // For each of the two values: eight that fail, eight others, and the rest of
  // both at once.
  for (things, failing, tries) in [(1, 1, 2), (8, 8, 16), (9, 9, 18), (40, 20, 36), (4000, 2000, 36)] {
    assert_eq!(takings(&example(things, failing)).len(), tries, "{things}, {failing}");
  }
}

#[test]
fn everything_is_taken_away_at_least_once() {
  let all = takings(&example(40, 20));
  let of = |column: &str| {
    let from = all.iter().filter(|(name, ..)| name == column);
    from.flat_map(|(.., from)| from.clone()).collect::<HashSet<_>>().len()
  };
  assert_eq!((of("pit.depth"), of("pit.geometry")), (40, 40));
}

#[test]
fn only_the_first_findings_and_its_own_are_left_out_for_a_thing() {
  let crowd = example(40, 20);
  let findings: Vec<_> = (0..20).collect();
  let first: Vec<_> = (0..8).collect();
  assert_eq!(left_out(&crowd, &findings, &[3]), first);
  assert_eq!(left_out(&crowd, &findings, &[15]), [&first[..], &[15]].concat());
  assert_eq!(left_out(&crowd, &findings, &[30]), first);
  // Of several things at once, no finding is their own.
  assert_eq!(left_out(&crowd, &findings, &[15, 16]), first);
}
