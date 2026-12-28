Replace the list. Use distinct names. Declaration order breaks ties
between equally decisive additional breaches.

```
use loxodrome_rules::{AtMost, Length, Rule, input};
const POSTS: Rule<i64> = Rule::new("path.posts", 1, AtMost("max_posts")).numbers(&[
  input::<Length>("ahead_mm"),
  AtMost::<Length>("max_step_mm").number(),
]);
```
