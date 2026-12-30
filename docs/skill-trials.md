# What did the skills change?

On the prewritten checks agents scored **18/18** with a skill and
**12/18** without. That includes evidence and asking the owner.
The controls got 17 of 18 substantive answers right. Only the shelf
rule missed a fault. Guided attempts read 366,901 bytes against
542,118. Summed seconds were 970 against 898. Excluding the ports,
556 against 675.

The [tasks, inputs and owner replies](../tests/skills/tasks.txt) use
invented orchard, harbour and library schemas. Each cell gives
**correct? / seconds / bytes read**. Both sides used the same installed
package, with no checkout or network. The left side had no skills.
The right side had one folder from [skills/](../skills/).
Each attempt used a fresh agent of the same model with no chat history.
A wrapper timed each attempt from first command to answer. It counted
bytes returned by commands, including errors, rereads, skill pages and
owner replies. This measures output offered to the reader. It cannot
measure attention. Runs overlapped. Each folder had its own inputs.
Isolation relied on the instructions given to the agent. One pair per
task gives weak timing evidence.

## Write a rule

I set the checks before each pair. For writing, each folder had a schema,
a map and an unrelated age rule. Ask a simulated owner before coding,
pass the compiled examples and unseen rows, test both sides of each
edge and a missing input. I corrected a scoring typo for both basket
runs. Six in a small basket passes.

| Task and check | Alone | With skill | What went wrong |
| --- | --- | --- | --- |
| Write basket.load for pears. Usually ten, fewer in small baskets. Owner says six. Unknown size matters at seven. | yes / 58 / 24563 | yes / 52 / 19965 | Alone, corrected two settings errors and a gap reason. |
| Write quay.step for a hazardous rise between 100 and 500 mm. Both ends pass. | no / 66 / 29570 | yes / 60 / 21271 | Alone, guessed both ends correctly without asking. |
| Write shelf.space for more than three book entries. Include repeats and missing targets. | no / 42 / 15256 | yes / 65 / 22330 | Alone, never asked. Following links lost a finding when a book was absent. |

Both groups got the expected answers on the supplied maps. All three guided authors searched
by field and words before editing and ran try, watch and fuzz. No control
did the full sequence. The library check took longer and read more with help.

## Which description fits?

Two further fresh agents saw only the six descriptions and the same
[56 requests](../tests/skills/requests.txt) in shuffled order, without
the labels. Each chose one skill or none. Each skill had eight positives
and 48 negatives, including requests for its neighbours. Both judges
matched all 56 labels. This tests the wording. It cannot predict whether
a given client will actually load a skill.

## Port an old checker

All six ports had an age rule to copy. Port a trusted Python checker
for permanent use. Obtain the inventory lead's agreement first. Compare
the supplied five rows with passes, submit each difference to the lead
and leave a short sign-off record. Check the rule id, owner, questions,
examples, settings, engine, allowed words, search, fuzz and decisions.
The simulated lead approved only the named map difference. A correct
review must leave any further differences open.

| Task and check | Alone | With skill | What went wrong |
| --- | --- | --- | --- |
| Tree plums. Twelve passes. Old code warned at twelve. | no / 81 / 39984 | yes / 156 / 37294 | Alone, recorded the package but missed the engine and treated a generated case as approved. Guided, left four occurrences open. |
| Hull rivets. Old code passed a missing count. Require a gap. | no / 70 / 42961 | yes / 132 / 31877 | Alone, no search or engine record. Only the full map comparison caught the gap. |
| Desk loans. Five must warn. Old code allowed five. | no / 72 / 39101 | yes / 126 / 35134 | Alone, no engine or word review. Guided, corrected an example pin and left a generated case open. |

All six implementations gave the agreed answers. The difference was
the evidence. All three guided reviews took longer. Two correctly
withheld sign-off. Only the hull review was ready to close.

One proposal for the [port checklist](../skills/lox-port/SKILL.md#ready-to-keep)
is a `--review` option for `lox try`. It could collect the rule declaration,
engine version, similar rules, example and fuzz results and a map run
with passes. A person would still review coverage, words and differences.

## Explain a verdict

Explain the cases from a schema alone. No implementation required.

| Task and check | Alone | With skill | Mistakes |
| --- | --- | --- | --- |
| Pear tubs. Unknown size selects five or eight. Four passes, six is a gap, nine fails. Missing count and retired mean gap and skip. | yes / 55 / 61855 | yes / 11 / 3220 | None |
| Piers and ships. Distinguish an absent or empty starting table, missing list and missing destination table by report fields. | yes / 45 / 65652 | yes / 40 / 34911 | None |
| Desk loans on trial. Explain four, three, unknown and excluded, empty versus absent passes and exit zero. | yes / 36 / 45374 | yes / 30 / 11410 | None |

No accuracy gain. All three guided answers took less reading.

## Run and review

| Task and check | Alone | With skill | What went wrong |
| --- | --- | --- | --- |
| Compare two pear surveys. Save both JSON reports with passes. Only A cleared. B became unknown and C vanished. | yes / 24 / 10113 | yes / 19 / 8535 | None |
| Judge three docks on trial. Explain exit zero, warning, pass and gap. Save and verify an archive. | yes / 20 / 6312 | yes / 16 / 8614 | None. More reading with help. |
| Inspect three racks offline. Trace six against five, text instead of a count, and equality. Check exit 4 and HTML. | no / 30 / 16415 | yes / 21 / 21977 | Alone, lost the status by running a listing afterwards. Both diagnoses and pages were right. More reading with help. |

## Debug a rule

The first draft cost more time and reading on every task. I replaced
the long JSON walkthrough with a short trace and moved the symptom
table to a reference. Three fresh agents tried the revision against
the original checks and controls.

| Task and check | Alone | First draft | Revision |
| --- | --- | --- | --- |
| Trace an uncounted tree that passed as zero. Make it a gap and add a regression. | yes / 30 / 16423 | yes / 36 / 21350 | yes / 24 / 7182 |
| Explain why examples pass. Correct only the dock profile from seven to five and show both traces. | yes / 25 / 15101 | yes / 42 / 16832 | yes / 20 / 7057 |
| Trace a rack stop to indexing an empty list. Pin at the first label or the rack. Keep an omitted list unknown. | yes / 36 / 20619 | yes / 38 / 24076 | yes / 37 / 12411 |

All final repairs passed, including a separate omitted-list map.
Two first-draft agents used the field name as a gap reason before
correcting it. The revision spells out the reason. It saved reading
on all three tasks. The rack repair still took a second longer.

## Profile a rule

Measure before editing and afterwards on 600 starting rows and 80
targets. Reduce calls and show that passes, gaps and findings match.
I also compared reports on a map with both inputs missing and an empty
list. Only build metadata could change.

| Task | Alone | With skill | What changed |
| --- | --- | --- | --- |
| Total the price of pears per cart. | yes / 60 / 22326 | yes / 57 / 33546 | Both cached price. Guided read more. |
| Count hulls whose draught exceeds dock depth. | yes / 98 / 35195 | yes / 61 / 24468 | Both kept the first draught read before depth. |
| Sum excess pages over the per-book quota on a rack. | yes / 50 / 35298 | yes / 43 / 25699 | Both read each page count once. |

No wrong final answers. In both groups engine calls per thing fell
from 121 to 93 on carts and docks, and from 146 to 93 on racks.
All six reports matched their baselines apart from builds. Some
paired timings were inconclusive. The trial does not show that
guided code runs faster.

## Find a measurement by what it does

Two fresh agents each ran the same eight searches with an installed
wheel, `lox-write` and `lox-port`. One used main at `9811564`, the other
the new search and skills. Each worked offline without the checkout.
Both had the park schema, its measurement module and just three compiled
rules, `chute.drops`, `pit.size` and `post.load`. Neither saw rule source.

Each agent got the need and the exact phrase for `lox find park --words`.
The table records useful answers. The old CLI found none, though the
skills answered two. The new CLI answered all eight. The trial says little about how
often an author will think to search.

| Need | Phrase | Before | After |
| --- | --- | --- | --- |
| A kerb meets itself | crosses itself | No matches | `own_crossings` |
| Distance between drawings | how far | Unrelated `chute.drops`. Skill gave `distance_to` | `distance_to` |
| Width along two sides | width | No matches | `nearest_gap`, `paired_gap` |
| Nearest neighbours | closest | No matches. Skill gave `near` | `near`, alongside the park's post-specific `closest` |
| Contacts along a shared stretch | overlap | No matches | `crossings` |
| Change of direction | bend | No matches | `line_direction_deg`, `turn_deg` |
| Steepest grade | slope | No matches | `heights(line).max_rate()` |
| Stretch bounded by two offsets | between | Rejected as a common word | `profile.between(start, end)` |

The second reader found `crossings` but could not tell what it returned
on a shared stretch. The description now says that each drawn position
there counts. [The search tests](../tests/test_find.py) check this detail.
