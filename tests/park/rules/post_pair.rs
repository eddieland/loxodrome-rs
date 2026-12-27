//! Leave room between posts. Report a close pair once.

use loxodrome_rules::{
  AtLeast, Example, Judged, Length, Point, Rule, Thing, example, measured, meters, mm, near, nothing,
};

use crate::kinds::Post;

const SEARCH: Length = meters(2.);
pub const RULE: Rule<Length> = Rule::new("post.pair", 1, AtLeast("min_apart_mm"))
  .reach(SEARCH)
  .horizon(SEARCH)
  .shows(&["other"]);

pub fn judge(post: Post) -> Judged<Length> {
  for other in near::<Post>(post, SEARCH)? {
    if post.precedes(other) {
      RULE.emit(
        other,
        measured(post.place().distance_to(other.place())).show("other", other.place()),
      );
    }
  }
  nothing()
}

pub fn examples() -> Vec<Example> {
  let post = |id, x| Post::draw(id, &[(x, 0.)]);
  vec![
    example("A meter apart", [post("A", 0.), post("B", 1.)]),
    example("Two partners", [post("C", -0.8), post("A", 0.), post("B", 0.999)])
      .fails("A@B", mm(999.), (0., 0.))
      .showing("other", (0.999, 0.))
      .fails("A@C", mm(800.), (0., 0.))
      .showing("other", (-0.8, 0.)),
  ]
}
