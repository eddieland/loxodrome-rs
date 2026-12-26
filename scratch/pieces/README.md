# Can a piece prove it saw every neighbour?

**Give each job one owner and a list of required rows from the source.**
A piece alone cannot tell an empty search from a neighbour left behind.
Both give it identical data.

## Three ways to cut

1. **Bare cuts.** Send each row wherever its box overlaps a piece and join
   all findings. Cheap, no declarations. A line can count twice and a point
   can look alone.
2. **One margin and one owner.** Bring the largest declared reach plus 1 mm
   around every owned shape. Simple for writers, wasteful for short searches.
   A link can cross the map. Run linked rules on the whole map if it fits.
3. **Check each job's inputs.** I'd build this. It costs a source index and
   a list per job. Only jobs short of evidence lose their verdict. Of the
   [twelve rules](src/rules.rs), two need no extra declaration, eight add
   one step and two add two.

## What the machine checks

A job pairs a versioned rule with the id of the thing being judged.
For `each`, the source owns every occurrence of the link. Its first
position picks the piece. Ties go north or east. Lists without positions
go to piece (0, 0). When the rule judges A, names B and C
and points at C, A still owns the answer. Keep repeated links. Even
A → B/C and A/B → C share a printed key.

The [source](src/pieces.rs) lists all jobs before cutting. Start at the
first row. Apply each declared step to every candidate from the previous one.

- Search the named kind around the **whole shape**, including a line's far
  end. Use the engine's spatial tree with `reach_um` from `rule_facts` plus
  the [contract's millimetre](../../contract.md#what-it-says-about-itself).
  For a list, follow links first and search around each member.
- Follow a named link forward, backward, or until no new id appears.
  No width suffices. One unknown outgoing list can spoil every reverse count.

If the declarations cover all reads, each step starts with all possible
origins. A link step takes the full list. A search takes a superset of
the rows the engine can return. The next step therefore has all its
origins too. This assumes a rule uses map-local numbers only as handles.
Even a deterministic rule could change its answer by testing whether its
own number is even. Cover measurements and limit exceptions too, or give
**no verdict**.

The [negative control](src/tests.rs) drops the search declaration from
`Alone`. Two marks about 2.2 m apart lie across a cut. Each piece receives
exactly what the source asked for and wrongly reports an isolated mark.
Neither the receipts nor `judge_reads` expose this mistake. The source must
check declarations independently before relying on them.

Each piece returns the run id (map, cuts, schema and rules), piece id,
row ids and revisions received, and one answer per job, including passes.
Check against the source list before judging and again at merge. Reject
stale, repeated or misplaced replies. A missing row or reply gives the
affected job no verdict. Keep engine gaps. Keep only profile notes common to all pieces.

## What it cost

Run `cargo test --release --locked` and `cargo run --release --locked` here.
Seed 42 drew 200 small maps with random cuts, corner points, crossing lines,
areas and link cycles. All runs use the unchanged Rust engine.

| Run | Result | Seconds |
| --- | --- | ---: |
| Whole | 63,384 jobs, 28,503 findings, 1,351 gaps | 0.47 |
| Bare | Wrong on 200 maps. 16,538 missing, 2,776 extra copies, 4,220 unexpected | 0.52 |
| Checked | All answers identical across 1,622 pieces | 1.19 |

Times are medians of three serial runs including cutting and merging.
A changed finding counts as one missing and one unexpected. Withhold one
neighbour per map and 1,787 jobs give no verdict. All others still match.

The experiment compares per-job answers of these twelve functions,
including gaps and repeated findings. The bare comparison counts only
findings. No compiled modules, profile notes or stopped rules are tested.

After an edit, rebuild the lists. Keep each merged report with the plan
that verified it. Otherwise a finding from before a score changed could
be reused with the later plan. Drop retired jobs. Rerun new jobs and
those with changed owners, rows or revisions, even for formerly empty
searches. Across 200 edits, 3,876 of 63,582 jobs ran again. All matched
fresh runs. Old reads, changed reverse links and `judge_near` on the edited
map could narrow the search.

The model assumes complete tables in memory, correct declarations and
honest workers. It shipped 35,005 rows for 9,673 originals. If long walks routinely
copy most of a map, I'd run those rules once per connected component.
