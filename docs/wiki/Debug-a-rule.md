# Debug a rule

Keep the failing input and write down the answer you expect by hand. Start with the smallest map that still surprises you. Check whether the rule **ran**, what it **measured**, and which **limit** applied, in that order.

Use [`lox fuzz`](https://github.com/eddieland/loxodrome-rs/blob/main/docs/fuzz.md) to find a small failing map or compare two versions of a rule. The search clock starts with the first map. Each rule gets a share of the remaining time. Read both answers when a rule that checks for missing data gets advice. A rename that moves only pins or displayed names gets one line of advice. The search continues after either. Fuzz draws maps around comparisons in Python, TypeScript and Rust. For example, a check on a chute's length in millimetres divided by ten against 80 gets drawings around 800 mm. Rebuild a Rust module with the rule source beside its settings. Fuzz can also show which numbers in Python and TypeScript your examples leave open. It rebuilds source constants together with the declaration. For a `window` failure, keep the JSON as well as the Example. The JSON includes the outline that justified a passing comparison. For a `selected` failure, keep the selected ID and replay that end alone on the complete map. The other end may own the pair, in which case look for `owner_not_selected`.

Read `cases` for the maps exercised and `refused` for generated maps skipped after schema findings. Use `first_refusal` to see why. If the schema refuses more than half the maps overall or for a check, a search without a failure exits 2 as incomplete. An ordinary search also needs to reach each exception. The text report shows up to five missed selectors. Read `exceptions.missing` in `--json` for the full list. Try the suggested `--cases` value or leave the limit out so fuzz can include later exceptions. A refusal after reversing rows or renaming IDs fails the check.

Run `lox explain KEY --report run.json` on the same map to compare builds. For a stop, read the failed row and follow the calls from the rule down to the helper.

For an outside reference use `--against 'cmd:python old.py'` for one process per map or `--against 'stream:python compare.py'` to start once. The [Python example](https://github.com/eddieland/loxodrome-rs/blob/main/example/reference.py) echoes the request ID on each reply. `--reference-seconds` limits each call within the search budget.

If the budget expires during judgement, the printed command saves the last map. The JSON report keeps it as `last.map` with the case in `last.index`. Even a walk that returns to its start can be tried again.

Compare the branch counts at the top of `lox try` (your examples) and `lox fuzz` (generated maps). Both show up to five missed sides with source locations, including helper files when available. Use `--json` for the full list in `branches.missing`.

## Move a pin without moving a point

Start with the map and compiled rule from [[A tour]]. Change just one link in a copy. N now hangs from P. S and N are both exempt, so T should be the first frame left. Use the same module to isolate the change.

```bash
sed '/"id":"N"/s/"Q"/"P"/' target/five.json > target/moved.json
cargo run -q --locked -p loxodrome-host --bin lox-judge -- \
  target/try/tests/park/schema.json target/moved.json target/try/tests/park/post_clear.wasm
```

The original and changed maps both give 4 for a finding. The judge commands return 2 for usage or setup errors, 3 for a refused map, 1 for a rule set aside,
4 for findings and 0 otherwise, in that order. Trial rules do not affect the status.
Check the JSON on stdout first. A fatal problem means that no rule judged the map. See [[Hosts]].

| Field | Original | Changed |
| --- | --- | --- |
| `key` | `post.clear/P` | `post.clear/P` |
| `subjects` | P, N | P, T |
| `measured` | 1000 mm | 1400 mm |
| `at` in nanodegrees | 9044, 0 | −12661, 0 |
| `limit.value` | 1500 mm | 1500 mm |

If the pin stayed on N, look at the copied row first. Then look at `posts`, the reverse `carries` and the rule's skip condition. If the subject changed but the pin stayed at P, check where the rule returns `at`. A named subject alone never moves the pin.

## Find the first difference

| Symptom | Check next |
| --- | --- |
| No result for a row | Look in `findings` for a rejected row. Check the kind, link and any `off` exception. Look in `tried` for trial rules. On a page check whether the result is current. |
| No verdict | Read `gaps`, including `key`, `subjects`, `reason` and `about`. Also check `not_in_data`. For a cut map inspect `jobs`. [[Missing values]] works through two different gaps. |
| The module stopped | Read `stopped`. Reduce to the first failing id. A source line can identify a bad index or a division. A fuel failure calls for checking loops. Rebuild after changes. |
| Wrong value | Check which rows were read, whether the word uses heights and which units the row supplies. Compare the measurement before rounding with the count in the report. |
| Right value, wrong verdict | Check `limit.name`, `limit.value`, `limit.where`, `limit.certain` and `limit.alternatives`. Look for a newer settings file beside the module, a profile and the report's top-level `notes`. Examples still use the built-in settings. |

## Make the example catch it

In the tour, the last lines include this warning.

```text
look: with a limit of 1350 mm in place of 1500 mm, every example still holds. Add one that fails just beyond it
```

The runner tried another limit and **the tests still passed**. A 1000 mm failure alone cannot pin down a 1500 mm minimum. Include a pass at 1500 and a failure at 1499. Move T out of the way first, or at 1400 it will win the search. Keep the expected answers independent of the implementation. Fix `wrong` before investigating `look`. See `examples_that_would_not_notice_another_limit` in [try.rs](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/try.rs).

For an intermediate value in a compiled rule, reduce the example to the branch you need. Temporarily return the quantity you want to inspect in the rule's units. Use a failing expectation with the expected place, then restore the real measurement and rerun the examples. Python can also step through the function in [run.py](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome/src/loxodrome/rules/run.py). For a real stopped example compare `frames[0]` in [Rust](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_stops.rs) with `carries[0]!` in [TypeScript](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_stops.ts). The list is empty. [native.mjs](https://github.com/eddieland/loxodrome-rs/blob/main/tests/native.mjs) checks both line numbers.

When the answer is correct but slow, go to [[Profiling]].
