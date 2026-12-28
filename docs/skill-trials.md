# What did the skills change?

Each cell gives **correct? / seconds / bytes read**. Left is the wheel
alone. Right adds one skill. Each attempt used a fresh agent of the same
model with no chat history. Each had its own folder, the same installed
wheel without discoverable skills, no checkout and no network. A wrapper
counted elapsed time from first command to answer and bytes returned by
commands, including errors, rereads, skill pages and owner replies. This
measures output offered to the reader, not tokens or attention. Runs
overlapped. One pair per task can show mistakes, not reliable timings.

I set the checks before the runs. For writing, each folder had a schema,
a map and an unrelated age rule. Ask a simulated owner before coding,
pass the compiled examples and unseen rows, test both sides of each
edge and a missing input. I corrected a scoring typo for both basket
runs. Six in a small basket passes.

| Task and check | Alone | With skill | What went wrong |
| --- | --- | --- | --- |
| Write basket.load for pears. Usually ten, fewer in small baskets. Owner says six. Unknown size matters at seven. | yes / 58 / 24563 | yes / 52 / 19965 | Alone, corrected two settings errors and a gap reason. |
| Write quay.step for a hazardous rise between 100 and 500 mm. Both ends pass. | no / 66 / 29570 | yes / 60 / 21271 | Alone, guessed both ends correctly without asking. |
| Write shelf.space for more than three book entries. Include repeats and missing targets. | no / 42 / 15256 | yes / 65 / 22330 | Alone, never asked. Following links lost a finding when a book was absent. |

Both versions passed the supplied maps. All three guided authors searched
by field and words before editing and ran try, watch and fuzz. No control
did the full sequence. The library check took longer and read more with help.

## Which description fits?

Two further fresh agents saw only the six descriptions and the same
[56 requests](../tests/skills/requests.txt) in shuffled order, without
the labels. Each chose one skill or none. Each skill had eight positives
and 48 negatives, including requests for its neighbours. Both judges
matched all 56 labels. This tests the wording. It cannot predict whether
a given client will actually load a skill.
