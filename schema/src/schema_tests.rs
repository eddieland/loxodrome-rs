//! Tests of the schema of a yard: what is refused and in which line, how the
//! data numbers it, and what is printed for each language.

mod layout;
mod printing;
mod refusals;

use crate::layout::Layout;

const YARD: &str = r#"
name = "yard"
version = 3
crs = "OGC:CRS84"
limits_by = ["made_of"]

[quantity.Weight]
units = { kg = 1000, g = 1 }

[kind.Frame]
about = "What a rope hangs from."

[kind.Frame.drawing]
about = "Its top beam."
holds = "line"
required = true

[kind.Frame.posts]
about = "What it stands on."
links = "Post"
at_least = 2

[kind.Slide]
is = "Frame"
about = "A frame to slide from."

[kind.Slide.height]
about = "Of its platform."
holds = "Length"
unit = "mm"

[kind.Post]
about = "It holds a frame."

[kind.Post.spot]
about = "Its middle."
holds = "point"

[kind.Post.steps]
about = "Steps on it."
holds = "whole number"

[kind.Post.load]
about = "What it bears."
holds = "Weight"
unit = "kg"
may_be_none = true

[kind.Post.made_of]
about = "Its \"stuff\"."
choice = ["wood", "hard steel", "2x4"]

[kind.Post.next_post]
about = "Its neighbour."
link = "Post"
may_be_none = true

[kind.Post.carries]
about = "The frames on it."
links = "Frame"
reverse = "posts"

[measure.sag]
about = "How far a frame hangs down."
takes = { frame = "Frame", loads = { list = "Weight" }, times = "whole number" }
gives = "Length"
may_be_none = true
"#;

fn yard() -> Layout {
  crate::read("yard.toml", YARD).unwrap()
}
