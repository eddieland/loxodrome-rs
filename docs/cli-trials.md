# Two first uses of lox

The task starts in an empty folder. Write a rule for grain depth in a bin
with a lid, at most 800 mm. Change the expected measurement in Over from
801 to 802. Check the failure, repair it, find the rule using Bin.level,
judge the sample map and explain the first finding.

| Reader | Steps | Mistakes | Characters sent to the reader |
| --- | ---: | ---: | ---: |
| [Terminal, released wheel](cli-trials/before-person.txt) | 9 | 2 | 3,416 |
| [Terminal, this branch](cli-trials/after-person.txt) | 8 | 0 | 2,207 |
| [Agent, released wheel](cli-trials/before-agent.txt) | 11 | 3 | 11,326 |
| [Agent, this branch](cli-trials/after-agent.txt) | 10 | 1 | 8,599 |

These are walkthroughs by coding agents, including the terminal role.
They are small usability probes. They cannot measure how long people take
or how many tokens their tools spend. The first two were scripted from
the installed 0.1.0 wheel before editing the CLI. Help showed no starter.
The four files from [the bin example](../skills/lox-write/references/bin.md)
were supplied as task inputs. Two pairs of fresh readers without the original
transcripts used the checkout installation. One in each pair saw ordinary
text. The other ran with OPENCODE=1 and captured output. Both could edit
the project files. Neither was given a command sequence.

The first pair of independent readers both got stuck on hyphens in the
working directory. Only the components of an import need the naming check.
Both readers recovered by moving their files. The [terminal reader](cli-trials/first-person.txt)
needed 12 invocations and 5,442 characters, and the [agent](cli-trials/first-agent.txt)
needed 11 and 9,363. Each saw one unexpected failure. Their questions also
led to a visible finding key, an explicit status for exit 4 and examples
after init. The last pair used the four-part revision. The terminal recorder gave
stdout a pseudo-terminal. The agent read ordinary captured streams. After merging main at `c3efaf3`,
we replayed both final transcripts in new folders. Every exit and both
output streams matched, including the diagnostic for the mistaken find.

A step is one invocation, including help. A mistake is an unexpected
nonzero exit. The broken example (1) and map finding (4) are intentional.
Characters count stdout and stderr including newlines. Prompts, status
labels, input files and edit notes are excluded. This counts all output
whether skimmed or read. The released help accepted a request for JSON
but printed text, so that surprise costs characters and no mistake.

The final terminal reader followed the starter prompts through to B's
801 mm measurement and the 800 mm limit. The final agent tried
`lox find Bin.level` and learned from help to supply the folder first.
Those two commands cost 1,869 characters. Keeping an explicit folder
avoids treating a misspelled source directory as permission to load
code from the current one. The complete evidence in find still accounted
for 2,694 characters for one rule.

## A larger answer

Use the starter and repeat row B 500 times with ids 0 to 499. With a fresh
build, judge returns 4 for both formats. Automatic mode sends 3,188
characters on stdout with ten findings and a total. Explicit JSON sends
128,195 with all 500. Each also sent a 105-character warning to stderr.
On the same map, try sent 1,222 characters for the first ten failed
comparisons and 21,069 for the full result. The follow-up is `--limit 10 --offset 10`. See
[the command guide](command.md) for full results and harness evidence.

## Review on main at `1f73d2a`

The transcripts above preserve the first readings. In the revision the agent
receives 783 characters for `find . Bin.level`, down from 2,694. The matching
read is still present. Use `--full` to include every other use of this rule.
A folder try now gives a command for each rule with more failed comparisons.

The strict byte comparison with the published wheel now reports three
stdout differences in 45 calls. The measurement search merged to main in
`f313b0d` updates the root and find help and adds `measurements` to local
find JSON. All previous fields in that sample still match. All 45 exit
codes and stderr streams match. To compare just the CLI changes, pass the
executable from a separate installation of `1f73d2a` to the benchmark.

## Compatibility with the wheel on the earlier base

[The compatibility check](../bench/cli_compatibility.py) compared the 0.1.0
wheel and the original stack on `c3efaf3` in separate folders, with matching inputs and the same
Python interpreter version. All 45 sample calls matched on exit status and
both streams, byte for byte. They cover all 18 old help pages, successful
and broken checks, local JSON, a kept run and the first watch event. This
is a sample. It excludes variable results such as profiling times.

The new starting screen uses a previously invalid invocation, bare `lox`.
Mistyped commands and options get new suggestions. Paths that used to fail
from a subfolder can now resolve against the enclosing schema.
For the revised guides use `lox help COMMAND`. For the first finding key
and rules without measurements use `lox judge --text`. Existing judge calls
without a format override keep the old display, including the absence of
a notice on a completely unmeasured rule. Scripts requesting the new CLI
metadata put `--json` before the command.

## Time to first line

[The benchmark](../bench/console.py) starts a fresh process, combines the
two output streams, waits for the first line and checks that the process
succeeds. In the same Linux workspace, discard one warm-up, then take the
median of eleven processes for each wheel. Use the same one-rule bin
project. Time includes interpreter startup. For Bash, start a clean shell,
source the generated script, complete a common prefix across 300 source
files and count the returned ids. This measures the completion function
including shell startup, without interactive terminal rendering.

Both installations used CPython 3.12.14. Times are in milliseconds.

| Invocation | 0.1.0 median | Branch median | 0.1.0 max | Branch max |
| --- | ---: | ---: | ---: | ---: |
| `lox --help` | 128.4 | 128.4 | 174.8 | 960.1 |
| `lox check .` | 145.3 | 118.0 | 1,315.6 | 455.0 |
| `lox` | — | 46.5 | — | 55.5 |
| Bash Tab, 300 ids | — | 38.1 | — | 68.6 |

Median help time was unchanged, with a slower outlier. Median check time
fell by 27.3 ms. The new starting screen skips the rule parser. All eleven
measured Tabs returned all 300 ids within 100 ms. These are local samples.
The benchmark does not predict disk latency on a network mount.
