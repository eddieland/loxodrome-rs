# Six lox commands for a person and an agent

Bare `lox` used to exit 2. It now shows how to start. The other five
commands below give a person the same output as the released wheel.
For an agent, a failed check now names the file and line, and a finding
comes with the exact command to explain it.

Each cell shows **exit code / characters across both streams**, including
newlines. The released wheel gave both readers the same answers.

| Command | 0.1.0, both | Now, terminal | Now, agent |
| --- | ---: | ---: | ---: |
| `lox` | 2 / 221 | 0 / 480 | 0 / 607 |
| `lox check .` | 1 / 109 | 1 / 109 | 1 / 413 |
| `lox find . Bin.level` | 0 / 109 | 0 / 109 | 0 / 783 |
| `lox try rules/bin_fill.py --map map.json` | 0 / 975 | 0 / 975 | 0 / 870 |
| `lox judge . --map map.json` | 4 / 422 | 4 / 422 | 4 / 871 |
| `lox explain bin.fill/B --map map.json` | 0 / 703 | 0 / 703 | 0 / 1,493 |
| **Total characters** | **2,539** | **2,798** | **5,037** |

On this small map the agent reads more characters to get structured
evidence. The saving comes on large runs. The first ten of 500 findings
took 3,188 characters on stdout, compared with 128,195 for all 500.
[See the walkthroughs](cli-trials.md) for the longer task, including mistakes.

## How to read the captures

These are actual runs of the released 0.1.0 wheel and the review build
based on `1f73d2a`. Both report package version 0.1.0. Each run started
in a fresh copy of the [bin example](../skills/lox-write/references/bin.md).
The terminal had a pseudo-terminal on stdout. The agent run simulated OpenCode with captured
streams and `OPENCODE=1`. Neither supplied a format flag. The inputs
are the same in all four runs, including the deliberate mistake in step 2.

The blocks preserve each stream separately. Identical captures share one
block. Expand an agent response to see the exact JSON line and any stderr.
See [the command guide](command.md) for the explicit formats.

## 1. `lox`

The old usage error goes to stderr. The new opening tells each reader which format won and why.

**Before, both readers · exit 2**

`stdout` was empty.

`stderr`

```text
usage: lox [-h]
           {upgrade,check,said,describe,types,layout,schema-change,replay,compile,try,watch,explain,judge,report,profile,find,fuzz}
           ...
lox: error: the following arguments are required: command
```

**After, terminal · exit 0**

`stdout`

```text
Output: text (terminal)
Run map checks with lox COMMAND [OPTIONS].
Empty folder? lox init   Then lox check .   Then lox judge . --map map.json
Use trusted sources. Builds import rules and may edit them.

  Start    init describe find said
  Write    check try watch fuzz profile
  Inspect  judge explain report replay
  Build    compile types layout schema-change upgrade
  Shell    completion

lox help COMMAND for examples and exits. Override with --text, --json or LOX_OUTPUT.
```

`stderr` was empty.

<details>
<summary>After, agent · exit 0 · 607 characters</summary>

`stdout`

```json
{"cli":{"command":"lox","version":"0.1.0","ok":true,"exit":0,"problems":[],"next":"lox init"},"output":"Output: json (OPENCODE=1)","help":"Run map checks with lox COMMAND [OPTIONS].\nEmpty folder? lox init   Then lox check .   Then lox judge . --map map.json\nUse trusted sources. Builds import rules and may edit them.\n\n  Start    init describe find said\n  Write    check try watch fuzz profile\n  Inspect  judge explain report replay\n  Build    compile types layout schema-change upgrade\n  Shell    completion\n\nlox help COMMAND for examples and exits. Override with --text, --json or LOX_OUTPUT."}
```

`stderr` was empty.

</details>

## 2. `lox check .`

Change the expected depth in Over from 801 to 802 mm. The agent receives `rules/bin_fill.py`, line 14, rule `bin.fill` and a repair. Restore 801 before continuing.

**Before, both readers · After, terminal · exit 1**

`stdout`

```text
schema mill 1: 1 kinds, 3 properties
FAILS bin.fill: 6 examples
      Over: B: 801 mm measured, 802 expected
```

`stderr` was empty.

<details>
<summary>After, agent · exit 1 · 413 characters</summary>

`stdout`

```json
{"cli":{"command":"check","version":"0.1.0","ok":false,"exit":1,"problems":[{"message":"Over: B: 801 mm measured, 802 expected","file":"rules/bin_fill.py","line":14,"rule":"bin.fill","action":"Check the expected measurement and rerun lox check ."}],"next":"lox check ."},"schema":{"name":"mill","version":1,"kinds":1,"properties":3},"rules":[{"id":"bin.fill","file":"rules/bin_fill.py","examples":6,"ok":false}]}
```

`stderr` was empty.

</details>

## 3. `lox find . Bin.level`

The hit points to line 9. The agent sees the matching read of `Bin.level` once. Omitting the full `uses` list cuts this hit from 2,694 characters in the first review to 783. Add `--full` to get the inventory.

**Before, both readers · After, terminal · exit 0**

`stdout`

```text
RULE      WHY                             OPEN
bin.fill  can read Bin -> level (always)  rules/bin_fill.py:9
```

`stderr` was empty.

<details>
<summary>After, agent · exit 0 · 783 characters</summary>

`stdout`

```json
{"cli":{"command":"find","version":"0.1.0","ok":true,"exit":0,"problems":[],"next":"lox check .","page":{"offset":0,"limit":10,"totals":{"rules":1,"measurements":0,"unused":0,"cli.problems":0},"omitted":["rules[].uses"],"full":"--json --full"}},"format":1,"rules":[{"id":"bin.fill","title":"Is the bin too full?","file":"rules/bin_fill.py","line":9,"reason":"can read Bin -> level (always)","score":null,"similarity":null,"excerpt":null,"matches":[{"type":"field","name":"Bin.level","when":"always","path":["Bin","level"],"via":"judge","file":"rules/bin_fill.py","line":9,"direction":"","target":"","on":"Bin","datum":""}]}],"measurements":[],"unused":[],"limitations":"Possible uses include computed operands, drawing pins and ambiguous paths. No map or external profile was run."}
```

`stderr` was empty.

</details>

## 4. `lox try rules/bin_fill.py --map map.json`

The rule passes its six examples. The preview map has a finding and a gap. They do not change the exit code of try.

**Before, both readers · After, terminal · exit 0**

`stdout`

```text
bin.fill 1: 6 examples
  examples reached 5/12 branch sides
    missed rules/bin_fill.py:7 +281 taken
    missed rules/bin_fill.py:9 +347 taken
    missed rules/bin_fill.py:9 +404 taken
    missed rules/bin_fill.py:9 +414 taken
    missed rules/bin_fill.py:9 +414 fallthrough
    2 more missed branch sides, use --json for the full list
map: 3 judged, 1 findings, 1 no verdict, 0 with nothing to measure
  fails: B with 801 mm, the limit is 800 mm (max_level_mm)
  passes, the next to fail: A with 800 mm, the limit is 800 mm
  no verdict: 1 times missing_value (open_top)
cost: 87.0 steps of its own and 1.0 questions to the engine for each thing. Where they go, and how long that takes on a large map: lox profile FILE --map FILE
nothing is wrong that a machine can see
```

`stderr`

```text
Ruff may rewrite rules/bin_fill.py to format it and apply lint fixes, including removing unused imports.
map.json: while judging bin row 3 (id "F"), check open_top. Supply the value only if it is known.
```

<details>
<summary>After, agent · exit 0 · 870 characters</summary>

`stdout`

```json
{"cli":{"command":"try","version":"0.1.0","ok":true,"exit":0,"problems":[],"next":"lox judge . --map map.json"},"rule":{"id":"bin.fill","version":1,"examples":6},"branches":{"total":12,"missing":["rules/bin_fill.py:7 +281 taken","rules/bin_fill.py:9 +347 taken","rules/bin_fill.py:9 +404 taken","rules/bin_fill.py:9 +414 taken","rules/bin_fill.py:9 +414 fallthrough","rules/bin_fill.py:9 +437 taken","rules/bin_fill.py:9 +437 fallthrough"],"incomplete":0},"map":{"judged":3,"findings":1,"no_verdict":1,"nothing_to_measure":0,"lowest":null,"highest":null,"fail":[["B","801 mm","800 mm (max_level_mm)"]],"nearly_fail":[["A","800 mm","800 mm"]],"why_no_verdict":{"missing_value (open_top)":1},"not_in_data":{},"steps_each":5087},"cost":{"steps":87.0,"questions":1.0}}
```

`stderr`

```text
Ruff may rewrite rules/bin_fill.py to format it and apply lint fixes, including removing unused imports.
```

</details>

## 5. `lox judge . --map map.json`

Judge returns 4. B is over the limit. F has no verdict because the lid flag is unknown. The agent can follow `cli.next`. A person can add `--text` for the first key and a notice when a rule measured nothing.

**Before, both readers · After, terminal · exit 4**

`stdout`

```text
warning: bin.fill: B: longitude 0.000010000°, latitude 0.000000000°: 801 mm, the limit is 800 mm (max_level_mm)
no verdict: bin.fill: F: missing_value (open_top)
findings: 1, without a verdict: 1, rules that stopped: 0
```

`stderr`

```text
Ruff may rewrite rules/bin_fill.py to format it and apply lint fixes, including removing unused imports.
map.json: while judging bin row 3 (id "F"), check open_top. Supply the value only if it is known.
```

<details>
<summary>After, agent · exit 4 · 871 characters</summary>

`stdout`

```json
{"cli":{"command":"judge","version":"0.1.0","ok":false,"exit":4,"problems":[],"next":"lox explain bin.fill/B . --map map.json","status":"findings"},"findings":[{"key":"bin.fill/B","rule":"bin.fill","version":1,"subjects":["B"],"at":{"lat_ndeg":0,"lon_ndeg":10000},"measured":801,"unit":"mm","severity":"warning","limit":{"name":"max_level_mm","certain":true,"alternatives":[],"value":800,"where":{}},"shown":{}}],"gaps":[{"rule":"bin.fill","key":"bin.fill/F","subjects":["F"],"reason":"missing_value","about":"open_top"}],"stopped":[],"not_in_data":{},"builds":{"bin.fill":{"module":"7ec8636aa5500bc9","version":1,"source":"8daf8e8cbe517b09"}},"problems":[],"tried":{"findings":[],"gaps":[],"stopped":[],"not_in_data":{}},"notes":[],"map_digest":"70fc37c652917755"}
```

`stderr`

```text
Ruff may rewrite rules/bin_fill.py to format it and apply lint fixes, including removing unused imports.
```

</details>

## 6. `lox explain bin.fill/B --map map.json`

The comparison fails by 1 mm. Explain succeeds because it found the evidence for the requested key.

**Before, both readers · After, terminal · exit 0**

`stdout`

```text
Finding   bin.fill/B
Rule · Is the bin too full?
Map map.json
Measurement
  Warning · reported against max_level_mm
  Measured 801 mm against max_level_mm
  Default map pin (first position only) (10000, 0) (longitude, latitude in nanodegrees)
Limits here
  B · Requires at most 800 mm. 801 mm fails.
    max_level_mm · rule rules/bin_fill.toml:2 · Leave room to shut the lid.
What would change the answer
  To pass, decrease the rounded measurement by 1 mm, to 800 mm.
  The exact map edit is unknown. Recheck the comparison and its limits after any edit.
What the rule read
  B · bin row 2
    open_top = false (selector)
    level = 801 mm · rules/bin_fill.py:9
Answer formed at
  rules/bin_fill.py:9
```

`stderr` was empty.

<details>
<summary>After, agent · exit 0 · 1,493 characters</summary>

`stdout`

```json
{"cli":{"command":"explain","version":"0.1.0","ok":true,"exit":0,"problems":[],"next":"lox try ."},"rule":"bin.fill","text":"Is the bin too full?","version":1,"link":null,"trial":false,"status":"finding","occurrences":[{"status":"finding","subjects":["B"],"at":{"lat_ndeg":0,"lon_ndeg":10000,"xy_um":[0,0]},"explicit":false,"shown":{},"readings":[{"name":"max_level_mm","unit":"mm","sense":"at_most","measured":801}],"ends":[{"id":"B","cases":[{"when":{"open_top":[false]},"limits":[{"name":"max_level_mm","value":800,"source":{"file":"rules/bin_fill.toml","line":2,"layer":"rule","why":"Leave room to shut the lid."},"result":"finding"}],"result":"finding"}]}],"changes":[{"name":"max_level_mm","to":800,"delta":-1,"unit":"mm"}],"reads":[{"op":"selector","id":"B","property":"open_top","values":[false],"known":true},{"id":"B","property":"level","known":true,"unit":"mm","value":801,"op":"number_of","code":{"file":"rules/bin_fill.py","line":9}}],"code":{"file":"rules/bin_fill.py","line":9},"finding":{"key":"bin.fill/B","rule":"bin.fill","version":1,"subjects":["B"],"at":{"lat_ndeg":0,"lon_ndeg":10000},"measured":801,"unit":"mm","severity":"warning","limit":{"name":"max_level_mm","certain":true,"alternatives":[],"value":800,"where":{}},"shown":{}},"origin":{"lat_ndeg":0,"lon_ndeg":10000},"things":[{"id":"B","kind":"bin","shape":"point","points":[{"lat_ndeg":0,"lon_ndeg":10000,"xy_um":[0,0]}],"row":2}],"map_edit":null}],"format":1,"key":"bin.fill/B","map":"map.json","profile":null}
```

`stderr` was empty.

</details>
