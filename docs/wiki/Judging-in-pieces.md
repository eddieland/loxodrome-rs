# Judging in pieces

Cut the [[tour map|A tour]] just north of P. If each worker sees only its own side, the south loses N. It could report T at 1.4 m instead. Even the right number of findings can hide a wrong answer.

![The job for P belongs to the south. Its search reaches N across the cut. S extends beyond the margin but travels whole.](https://raw.githubusercontent.com/eddieland/loxodrome-rs/main/docs/wiki-images/pieces.svg)

Giving both workers the border rows helps. Now both might judge P. Removing duplicate keys afterwards would lose real findings. In [post.near](https://github.com/eddieland/loxodrome-rs/blob/main/tests/park/rules/post_near.py), “Twice linked” expects **two** findings with the same key.

## When the snapshot has bad rows

The source rejects every claimant to a repeated id and lists each occurrence in `report.findings`. The plan retains the job for each rejected first id and the known link occurrences. A gap made at the source survives even a lost piece. Every manifest carries the omitted kinds, ids, usable positions and known links. Workers use them to check actual link reads, reverse counts and nearby searches, even across a cut. They cannot read a rejected row as data. Sending the same worker row twice remains a delivery error. The opaque row carries its original table position, covered by the row digest. Workers restore row order for `incoming` even if delivery is shuffled. Rebuild plans when updating workers.

## Give the job one owner

A job is one rule and one first id. All occurrences of its judged link belong together. The **first drawn position** picks the owner, even for a long line. A position on a cut goes north or east. A row without positions goes to piece (0, 0). The host can override either default for selected first ids with `owners`. For a gate drawn by two linked posts, give its id the cell of one post. This moves every job on the gate. Its inputs, searches and report order stay the same. Another piece can read that row without owning the job.

```mermaid
flowchart LR
  S[Snapshot] --> C[cut]
  C -->|Keep plan| J[join]
  C -->|Piece and rows| W[work]
  W -->|Receipt| J
  J --> A[Jobs and report]
```

Start with one snapshot and the **compiled** rules, even in Python. A survey window belongs to the **source**. Every worker receives that same `covers` header. A worker boundary is just a delivery choice. See [[Missing values]] for the difference between a window, an empty table and an absent one. [[Hosts]] gives the three APIs. Workers and source must agree on layout, modules, settings and budgets. These are trusted participants. No receipt can show that the source knew about every row.

1. **Cut.** [The planner](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces.rs) asks the spatial index for candidates around the whole shape within the declared reach plus 1 mm. The search can return extras. That margin affects delivery only. P still asks for 2 m. Keep all of S, even the far end.
2. **Follow the links.** A nearby thing can lead outside the margin. Follow the links the rule or a measurement could use until there are no new ids. Include parents needed for exceptions. For a list with no position, search around reachable shapes. Check the forward lists that establish reverse links. This can plan rows even on a branch the rule never takes.
3. **Work.** Keep the plan at the source. Send each manifest (its jobs and expected inputs) with its own row strings. The worker checks revisions and reads. It returns a receipt, including evidence for notes.
4. **Join.** Send back one receipt per owner, in any order. [The merger](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces/replies.rs) checks the plan and receipts, restores source order even for equal keys, and merges observations before writing profile notes. Repeated or stale deliveries are errors. After an edit cut again, even if the old search was empty.

## Read both answers

`written` counts entries on the source alone. Taking the length after following the links requires the destination rows. A job lists ids already absent at the source in `absent`. Only a read that needs one gives a gap. The first `required` rows in `need` cover the start, the ends of `each` and spatial searches. A missing row there blocks the job. For other links the worker checks delivery when the job resolves a list. The manifest identifies reverse sources, so a lost source cannot silently lower a count.

With `precedes` the earlier end owns a symmetric pair. Workers belong to a whole sweep, so processing a single job creates no selection gap. If the earlier end was supplied, its job owns the pair even when the host moves it to another worker. An uncovered search gives a gap on the searching end before it can identify partners.

With complete evidence, well-behaved rules and successful execution in both modes, expect the same report bytes in that host. Read `jobs` too. A job can be `passed`, `findings` or `no_verdict`. A gap on one occurrence wins over a finding on another in the job status. `said` keeps that finding. A stopped rule loses its partial findings and passes across workers in the report.

For comparison keys, enable `record_passes=True` in Python, `recordPasses: true` in JavaScript or `pieces.record_passes(true)` in Rust on every participant. Read `report.passed` and `report.tried.passed` after joining. A successful job can have zero keys for an empty search or several for links and emitted targets.

| What happened | What to inspect |
| --- | --- |
| A worker never returned | Omit its receipt. Look for `missing_piece`. A source gap survives the loss. |
| A row or answer was lost | `missing_rows` lists absent inputs. `missing_reply` signals a missing answer with inputs accounted for. |
| A first row was rejected | Check `schema` or `missing_thing` and match the id to `report.findings`. |
| Expansion could not finish | `input_budget` names the id that exceeded the budget. |
| A search or link could leave the survey | `outside_coverage` names the table. Extend the survey or, for reverse reads, provide a justified link bound. Moving the job cannot add evidence. |
| The map lacks evidence | `missing_table` names the absent list. For `unknown_incoming`, the manifest identifies a source whose destinations are unknown even outside this piece. The worker checks when the rule reads the reverse list. |

## Five jobs that change the answer

Native fuel counts steps. One whole run shares an allowance across the rule's jobs. **Each piece gets a fresh aggregate allowance.** In the [budget probe](https://github.com/eddieland/loxodrome-rs/blob/main/host/tests/piece_search.rs) the whole run stops and suppresses all findings. Five separate pieces can report all five. The per-call cap still applies. Run whole when the map-wide stop matters.

```bash
cargo test -p loxodrome-host --test piece_search -- --ignored --nocapture
```

This also runs a second counterexample. Treating a local handle as a value changes the answer when rows move. Keep handles opaque and rules independent of call order.

Cutting pays for planning, copies, new indices and verification. A row cap per job cannot bound the whole plan. In the [measurements](https://github.com/eddieland/loxodrome-rs/blob/main/bench/pieces/README.md) 1,000,000 rows for the point-search rule were faster whole. Four workers were faster for some maps with repeated walks.

Tests to change first are `a_line_through_ten_pieces_meets_another_far_from_every_endpoint` in [planner tests](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/judge/pieces/tests.rs) and `walk_both_sides_and_keep_repeated_findings_in_order` in the budget probe's file. See also the [protocol](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md#checked-pieces).
