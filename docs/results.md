# What a rule may answer

A report reader can now visit both arrays with the same loop. For example, if a slide rests on P and Q and only Q lacks a height, the gap reads

```json
{"rule":"post.height","key":"post.height/S/Q","subjects":["S","Q"],"subject":"S","reason":"missing_height","about":"Q"}
```

Use `key` to follow an answer and `subjects` to find the things it concerns. The judged thing comes first, then the other end if known, then any additional names. An absent target with a known id still has a name. If the link itself is unknown, only the first thing can be named. Keep repeated occurrences of a link. Gaps keep `subject` as an alias for `subjects[0]` for one release. Older reports lack the other end, so readers can fall back to `[subject]` but cannot recover that link. Readers with closed schemas must allow the two new fields. The arrays, and the Arrow `status` column, still distinguish findings from gaps. An absent column still has its own count.

## One call, several measurements

Call `emit(other, measurement)` for each other thing and finish with the ordinary empty return. The engine tests each value independently against the limits on the judged thing or link. Each gets its own place, shown places and names. Its key adds the other id, as in `post.room/P/S`. Escape percent and slash in the components of these new keys. Reject a repeated other in one call and mixing emissions with a single return. A gap raised by the rule cancels the call's pending measurements. An uncertain comparison affects only that measurement. A broken rule still loses its whole report. Ordinary returns retain their layout and finding bytes.

Two alternatives would lose information. A list of bare values cannot say which thing or place to mark. Numbering answers by loop position makes a different neighbour inherit the key after an edit or a change of search order.

## When measurement fails

A checked division by zero or square root outside its domain gives an `arithmetic` gap. The author can give `cannot_measure` on a thing for another local reason. Both go through the existing no-verdict path. A pass has neither. Only identify arithmetic at a known operation. Bad indices, invalid answers, budget failures, panics and arbitrary traps can signal a broken program and still stop the rule. Rust authors use checked operations where ordinary operators can panic or produce a non-finite number.

## Keep the limit in the engine

There may be two ends, several possible exceptions, or an off switch. Giving the rule one number would guess which applies. A change of profile could then change the measurement, the things read and even which candidates exist. Instead emit the candidates and let the engine compare them. Search far enough for the full allowed range. A map edit replaces all results for the affected first thing using its recorded reads and reach. Changing a profile requires fresh judgements and piece plans. The live cache holds verdicts and dependencies, not a reusable list of all passing measurements.
