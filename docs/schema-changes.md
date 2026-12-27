# Would yesterday’s rule still be right?

[Proposed policy](expectations.md) for a compiled rule with complete expectations and **no unbound layout numbers**. Today a different layout digest still stops the rule. Read down the table for each edit. A refusal wins over a note. Examples must still pass. Where the effect is unclear, refuse. Review the assumption before building again.

**Right** means the old code still judges the intended things by the intended test on data for the new schema. The map needs its own migration and validation. A rejected row, a new schema finding or a different reason for a gap can change a report even if the rule still fits. “Used” includes reads by the engine, helpers, measurements and settings. A name being absent can matter too. Edits outside all these dependencies fit unless an example breaks.

## Names and populations

| Change | What the old rule sees | Still right? | Decision and message |
| --- | --- | --- | --- |
| Add an ordinary unread property, even on a judged kind | Perhaps new slot numbers. No new input. | Yes | **Fits** |
| Add a property where an exception used to find no field on that end | Another value or unknown can decide the limit. | Unclear | **Refuse** · This rule now tests age_group on the post too. |
| Remove, rename or move an unused property | No read changes. An example may still supply it. | Yes if examples load | **Fits** |
| Remove a used property | No slot. This differs from an unknown value on one row. | No | **Refuse** · This rule needs net.tested_with. |
| Rename a used property | A similar name cannot establish identity. | Unclear | **Refuse** · This rule still asks for frame.posts. |
| Move a used property to a parent | Inherited values may agree, but the declaring owner changes. A reverse link may collect siblings. | Sometimes | **Refuse** · This rule expects net.tested_with on Net and now Frame declares it. |
| Reorder properties or kinds | Slots and masks move. Named imports bind again. | Yes unless an order below matters | **Fits** |
| Add an unrelated kind | No new subjects, neighbours or targets. | Yes | **Fits** |
| Remove or rename an unrelated kind, or move it under an unrelated parent | No reachable set changes. | Yes | **Fits** |
| Remove a used kind | A job, target or whole search population disappears. | No | **Refuse** · This rule needs the missing kind Post. |
| Rename a used kind | Its old table name has gone. | Unclear | **Refuse** · This rule still searches for Post. |
| Put a used kind under a different parent | Ancestry, inherited fields or membership changes. | Unclear | **Refuse** · Slide no longer belongs to Frame. |
| Add a kind under a parent judged, searched or followed | More jobs, candidates or reverse links. A missing new table can also withhold a verdict. | Unclear even if every field matches | **Refuse** · Frame now includes Swing. Check whether the rule applies to swings. |
| Give a concrete kind its first child, or remove the last child | A table becomes a parent or a parent becomes a table. | Unclear | **Refuse** · This rule expects rows of Post itself. |

## Values and drawings

| Change to a used input | What the old rule sees | Still right? | Decision and message |
| --- | --- | --- | --- |
| Add a choice | An old `else` runs, an exception misses or a Rust enum has no variant. Even an unknown may now admit the default limit. | Unclear | **Refuse** · frame.age_group now allows teens. Check the one-post exception. |
| Remove a choice | A branch dies. The set of possible limits for an unknown may shrink. | Sometimes | **Refuse** · This rule was written with toddlers among the choices. |
| Rename a choice | Old comparisons miss. | No guarantee | **Refuse** · This rule expects toddlers and the schema offers infants instead. |
| Reorder choices | Text still selects the same case after binding by spelling. | Yes | **Fits** |
| Turn a choice into free text or change the value type | An open set or a different operation, even for two numbers. | No guarantee | **Refuse** · This rule expects a whole number of seats. |
| Change a quantity property’s declared unit | Rows name their own units. Author defaults, examples and conversions can still assume the old scale. | Possibly | **Refuse** · This rule expects net.tested_with in kg. |
| Remove or rename a used unit, or change a base or factor | A compiled constant or rounded limit can now mean a different amount. | No guarantee | **Refuse** · This rule expects a kilogram to count as 1000 grams. |
| Add a genuinely unused unit or quantity | Same factors and unambiguous limit suffixes. | Yes | **Fits** |
| Allow explicit none where a value was expected | A new answer distinct from missing evidence. | No guarantee | **Refuse** · This rule has no case for a null age_group. |
| Forbid explicit none | One branch disappears. Omission still means unknown. | Usually on valid rows | **Refuse** · This rule treats null depth as no sand. |
| Optional to required drawing or whole number | An absent plan can reject the row. A missing required count blocks its read with a schema finding. | On complete rows | **Refuse** · This rule expects the drawing to be optional. |
| Required to optional | A direct read can now lack a drawing or a promised count. | No | **Refuse** · This rule needs a drawing on every frame. |
| Point, line or polygon exchanged, or the named drawing moved | Pins, distances or containment can change. | No | **Refuse** · This rule expects post.geometry to be a point. |
| `line` → `line_z` or `line_maybe_z` | Plan lengths could agree. A named view checks the exact survey tag. | Only some plan operations | **Refuse** · This rule expects a plain line and now gets a surveyed line. |
| `line_z` → `line_maybe_z` | A vertex can return null where a height was promised. | No | **Refuse** · This rule needs every vertex height. |
| `line_maybe_z` → `line_z` | Null becomes a survey defect and the view tag changes. | Unclear even with a null branch | **Refuse** · This rule expects nullable heights. |
| Either survey → `line` | The survey disappears. | No for height reads | **Refuse** · This rule needs a surveyed line. |
| Change survey unit or vertical datum | The same integer can denote a different height or zero. | No guarantee, even when a difference cancels an offset | **Refuse** · This rule expects heights in mm above park-bench-1. |
| Change validation severity or height severity alone | Same evidence and blocked reads. Reporting policy changes. | Yes | **Fits with a note** · Missing heights now give a warning. |

## Links, limits and meaning

| Change | What the old rule sees | Still right? | Decision and message |
| --- | --- | --- | --- |
| Widen a link target | An unfamiliar target can reach code written for a subtype. | No guarantee | **Refuse** · This rule expects a Net and could now get a Slide. |
| Narrow a link target | Remaining objects have the old fields. Former links or jobs can disappear. | Only on survivors | **Refuse** · This rule counts all frames and the link now admits only nets. |
| Change one to many or back, turn a link around or change its source | Different multiplicity, order, endpoints or evidence for an empty list. | No | **Refuse** · post.carries must still reverse frame.posts. |
| Raise `at_least` | Old code may count a short list that should give no verdict. | No | **Refuse** · This rule accepts one post and the schema now needs two. |
| Lower `at_least` | An old guard can still give a gap on a legal list. | No | **Refuse** · This rule requires two posts and the schema now allows one. |
| Add a name to `limits_by` that no active exception uses | The engine filters it out. | Yes | **Fits** |
| Drop or reorder used selectors | An exception disappears or a different one wins. | No guarantee | **Refuse** · This rule expects corner to take priority over age_group. |
| Add, reorder or remove a link that changes the path to enclosing places | The judge follows the first eligible self-link. The outer limit can change. | Unclear | **Refuse** · This rule expects to find the enclosing corner through part_of. |
| Change an exception or profile, including rule severity | Different settings can deliberately change verdicts or reporting. | Only under reviewed settings | **Fits with a note** · This run changes the rule’s settings. |
| Introduce a selector outside the recorded expectations | A new field can decide a limit. | Unclear | **Refuse** · This rule has no expectations for the new selector. |
| Edit the `about` of a used kind or property, including a plausible new meaning | The numbers can agree exactly. Text is the only signal. | Unknowable, even for a typo | **Refuse** · frame.age_group used to describe intended riders and now records who rode it. Check its meaning. |
| Change meaning without changing any declared fact | Identical input to the loader. | Unknowable | **Fits** mechanically. The publisher must rename it or change its declared meaning before release. |
| Edit unused prose, schema version or display name alone | Same facts. | Yes | **Fits** |
| Change a used helper or measurement edition, signature or units | The computation or interpretation could differ. | Unclear | **Refuse** · This rule needs the edition of sand it was tested with. |
| Add an unrelated measurement or helper file | No dependency on it. | Yes | **Fits** |
| Change coordinates, supply an invalid schema or leave a dependency unresolved | No reliable interpretation. | Unclear | **Refuse** · This rule needs a valid CRS84 layout and complete bindings. |

The distinctions come from [row validation](bad-rows.md), [survey views](../engine/src/session/views.rs), [link reads](../rust/src/map.rs), [exception ordering](../engine/src/settings.rs) and [the judge’s treatment of unknowns](../engine/src/judge.rs). Reordering ordinary slots is safe only after checking any order that picks a parent link or resolves a limit.
