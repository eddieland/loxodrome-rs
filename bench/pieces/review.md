# Review of checked pieces

Compared `bc4c9b2` with `43cd174`. The independent search in
`host/tests/piece_search.rs` builds its own WebAssembly rules and invented
snapshots. The ordinary native report and source rows determine the expected
jobs. The search checks each job's status and output, byte order in the report,
gaps, repeated findings and profile notes. Worker receipts travel in reverse
order. The sides extend across cuts, and a link to the same side occurs twice.
The search compared 6,966 graph jobs, 1,440 side jobs and 2,754 explicit
planning gaps.

| Case | What catches it |
| --- | --- |
| Reads reached by a branch, list length, loop or literal | Imports and property declarations give a conservative closure. A rule that takes an undeclared link is stopped when it actually takes it, including a count of zero. The examples test only their own paths. Workers need the source's answer about which declared text literals occur. |
| Reverse, cyclic and dangling links | The planner follows links to a fixed point, including incoming links. Incomplete incoming lists, missing targets and exhausted row budgets produce named gaps. A reverse link cannot be the rule's `each`. |
| Distance all along two sides | Candidates come from the entire shape. Rows retain positions and link order. Minimum, maximum and mean of the nearest profile and the mean of a trimmed paired profile are checked. |
| Count of the whole map or use of a row number as data | The rule ABI exposes counts of acquired lists. Numeric handles are local to each map. Example order can reveal misuse of handles or retained state. There is no general check for either. |
| Cuts on a border and empty pieces | A border tie goes north or east. The plan has only pieces that own jobs. |
| Two owners claim a job, stale plan, changed data or repeated reply | The source plan, row revisions and job ordinals are checked. One receipt for the same unchanged plan can arrive at any time before the host commits to a report. |
| Worker lost or stops | Omit its receipt and the merger reports jobs with missing evidence. A rule that stops loses its partial report. The host handles deadlines and retries. |
| Examples and manual checks | Checked Rust, Python and page hosts run the examples on opening. `make try` and the safeguard controls are separately invoked checks. None proves unseen paths, state independence, or worker execution. |
| TypeScript or WebAssembly host | The TypeScript adapter requires `page/pieces.wasm` and compiled rule bytes. A direct WebAssembly host must drive the protocol, run examples and wrap the link words. A plain page engine has no piece calls. |

The branch accepted a changed measured value, lost source gap information
when a worker died, changed an answer when a named text existed only outside
the piece, and classified a missing property differently from the whole map.
A rule also kept running on the piece after an observed undeclared link.
These have regressions and small fixes. Receipt digests detect transport
changes among trusted participants. They cannot prove that a worker ran a job.

The native budget probe uses five jobs. The whole run stopped at 5,499,000,000
charged steps and suppressed every finding. Five separate pieces
returned all five findings. A second probe uses the first thing's numeric
handle as a value and changes that value on a piece. Both probes are available
with `cargo test -p loxodrome-host --test piece_search -- --ignored --nocapture`.

## Cost

The branch measurements put 1,000,000 simple points at 4.42 s and 699 MiB
whole versus 15.33 s and 2,143 MiB cut. Planning alone took 8.40 s. The source
builds the map and tree, encodes rows, expands each job and builds and signs
the manifests. Workers check and decode rows, rebuild maps and indices, and
gather read evidence. Joining validates and orders all jobs and observations.
The planner now reuses expansion scratch space across jobs. The source still
retains the snapshot, encoded rows and planned evidence. The row cap bounds
each job after tree search. Total plan size and allocation of candidates in
one tree search are unbounded. For expensive repeated walks,
the branch's 9,216-row case took 3.64 s whole and 1.87 s cut, with 3.7 times
the memory. See [the benchmark table](README.md).

The rerun shared the machine with builds. Two fresh processes per mode on the Python rule
with 1,000,000 points took 9.48–10.14 s whole and 28.62–37.82 s cut, with
699 MiB whole and 2,201–2,213 MiB cut. Cut time included 15.50–21.96 s through
planning, 6.55–9.51 s on workers and 4.68–4.79 s joining. The 9,216-row walk
took 8.71 s whole and 6.22 s cut in one pair. Report digests agreed.
At 100,000 points, three alternating runs per revision put median planning
at 1.26 s on `bc4c9b2` and 1.18 s with the fixes. Total cut medians were
2.72 and 2.67 s, with overlapping runs. The allocation change leaves the
cost decision with the host. Keep cheap rules whole.

Whole-map native reports matched main byte for byte on 24 maps with two rule
sets, with matching page outputs and reports after edits. On the point rule,
paired median judge-time changes at 96, 768 and 6,144 rows were +0.116, +0.024
and +0.991 ms native, and +0.019, −0.466 and +0.439 ms in the page.
The three-rule run at 6,144 rows initially took an extra 15.46 ms native.
After builds finished, six alternating runs per revision on one of those
maps gave medians of 151.81 ms on main, 151.72 ms on `bc4c9b2` and 148.90 ms
with the fixes. The ranges overlapped. Small timing changes remain uncertain.
The ordinary page engine grew by 877 bytes.

`make lint whole`, the four `AGENTS.md` commands and all 32 safeguard controls
passed. A TypeScript page and a native worker exchanged receipts in both
directions.

## What needs a design

1. Treat a native rule's aggregate fuel limit as part of its whole-map answer.
2. Keep the original judgement order and allowance for every rule.
3. Record charge and stop evidence per occurrence across native workers.
4. Reconcile calls at the source before releasing findings.
5. Decide which mixed-host runs can carry equivalent fuel evidence.
6. Fall back to whole when aggregate evidence is unavailable.
7. Bound total planning and transport bytes as well as rows per job.
8. Share dense closures instead of storing the same row list for each owner.
9. Compare sampled whole work with planning, copies and active workers.
10. Give the host a measured whole-or-cut estimate with its assumptions.
