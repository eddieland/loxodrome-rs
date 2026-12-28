With a valid centre and reach, a negative radius gives an empty list.
At zero, only touching or overlapping drawings qualify. A missing table
can leave a gap. Allow 0.5 µm when comparing the requested radius
to whole-micrometre reach. See [the check](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/session/geometry.rs).

The engine builds a spatial index on demand. Count or collect only
when needed. Taking the first hit can require less evidence than
proving the whole list complete. See [coverage](https://github.com/eddieland/loxodrome-rs/blob/main/docs/coverage.md).

```no_run
# use loxodrome_rules::{AtMost, Judged, Rule, Thing, measured, meters, near};
// The host supplies the map and kind numbers to the WebAssembly rule.
const RULE: Rule<i64> = Rule::new("post.neighbours", 1, AtMost("max_posts")).reach(meters(2.0));
fn count<Post: Thing>(post: Post) -> Judged<i64> {
  Ok(measured(near::<Post>(post, meters(2.0))?.len() as i64))
}
```
