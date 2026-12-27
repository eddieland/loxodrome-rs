//! A net was tested with enough.

use loxodrome_rules::{AtLeast, Drawn, Example, Judged, Rule, example, measured};

use crate::kinds::{Corner, Frame, FrameAgeGroup, Net, Weight};

pub const RULE: Rule<Weight> = Rule::new(
  "net.tested",
  1,
  AtLeast("min_weight_kg"),
);

pub fn judge(net: Net) -> Judged<Weight> {
  Ok(measured(net.tested_with()?))
}

pub fn examples() -> Vec<Example> {
  let kg = |count: f64| Weight::new(count, "kg");
  let net = || -> Drawn {
    Net::draw("N", &[(0.0, 0.0), (4.0, 0.0)])
      .with(Frame::CORNER, None)
      .with(Frame::AGE_GROUP, FrameAgeGroup::All)
  };
  let tested = |weight: Weight| net().with(Net::TESTED_WITH, weight);
  let corners = |net: Drawn| {
    let old = Corner::draw("old", &[]).with(Corner::PART_OF, None);
    let new = Corner::draw("new", &[]).with(Corner::PART_OF, Some("old".into()));
    [old, new, net]
  };
  let origin = (0.0, 0.0);
  vec![
    example("Enough", [tested(Weight::new(199_500.0, "g"))]),
    example("Not enough", [tested(kg(199.0))]).fails("N", kg(199.0), origin),
    example(
      "Toddlers weigh less",
      [tested(kg(50.0)).with(Frame::AGE_GROUP, FrameAgeGroup::Toddlers)],
    ),
    example(
      "Nobody looks in the old corner",
      corners(tested(kg(1.0)).with(Frame::CORNER, Some("old".into()))),
    ),
    example(
      "But in the new one in it",
      corners(tested(kg(80.0)).with(Frame::CORNER, Some("new".into()))),
    ),
    example(
      "Where both hold, theirs holds",
      corners(
        tested(kg(19.0))
          .with(Frame::CORNER, Some("new".into()))
          .with(Frame::AGE_GROUP, FrameAgeGroup::Toddlers),
      ),
    )
    .fails("N", kg(19.0), origin),
    example(
      "The corner is not on the map",
      [tested(kg(80.0)).with(Frame::CORNER, Some("new".into()))],
    ).no_verdict("N", "schema"),
    example("Nobody tested it", [net()]).no_verdict("N", "missing_value"),
  ]
}
