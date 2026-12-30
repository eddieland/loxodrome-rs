# How fast is the compiler, and what could be won?

The assumption was that there is not much to do. For the compiler that is right: it needs 1.4 ms for a rule in Python,
and better machine code could save at most 3 % of judging a large map.
The waiting is around the compiler, and there it is wrong, in three places.
A Rust rule takes seven times as long to build as it has to, because of one option in the Makefile (14.4 s, then 2.1 s).
Every judgement compiles the same modules to machine code again, which is most of what the host does on a small map (147 ms, then 13 ms).
A folder of TypeScript rules builds every rule from scratch each time, even if nothing changed (24 s for 32 rules).

Measured on 30 December 2026 at `d157134f`. Medians, with the median distance from them after ±. Everything ran on
Linux with two processors, Python 3.10, Node 22 and Wasmtime 51.0.2, often with another program on one of the two.
**The pinned Rust could not be downloaded.** Rust and Cargo 1.97 of Ubuntu stood in, without `trim-paths`.
So compare the columns, and do not take the seconds of Rust for those of another machine.

## A. Where the time goes when rules are compiled

Milliseconds for one command. The rules are copies of 39 healthy Python rules of the park, each with an id of its own.

| Python | 1 rule | 32 | 100 | 1,000 |
| --- | ---: | ---: | ---: | ---: |
| `compile`, fresh checkout | 932 ± 12 | 1,190 ± 16 | 2,028 ± 32 | 13,426 ± 331 |
| `compile`, one rule edited | 288 ± 12 | 440 ± 12 | 884 ± 9 | 7,307 ± 50 |
| `compile`, nothing changed | 302 ± 17 | 427 ± 6 | 863 ± 28 | 7,935 ± 339 |
| `check`, nothing changed | 99 ± 3 | 471 ± 10 | 983 ± 25 | 7,588 ± 356 |
| `judge` a small map, one rule edited | 420 ± 7 | 832 ± 10 | 1,864 ± 44 | 16,302 ± 170 |
| `judge` a small map, nothing changed | 418 ± 8 | 772 ± 8 | 1,818 ± 39 | 15,447 ± 229 |

`lox try` of one edited file takes 489 ± 12. The same work by part, for `judge` with one rule edited:

| Part | 1 rule | 100 | 1,000 | What it is |
| --- | ---: | ---: | ---: | --- |
| Native host | 135 | 931 | 8,525 | Machine code, then examples. The map takes a few ms |
| mypy | 115 | 237 | 1,730 | A process for each 64 rules, with its cache. 745 without it |
| Start of Python, imports | 52 | 54 | 55 | `lox-rs` removes it where no Python rule is involved |
| Ruff, twice | 51 | 106 | 867 | Format, then lint. A process each |
| Rest of the command | 21 | 122 | 1,019 | Arguments, output, files |
| Digest of the extension | 25 | 27 | 45 | 30 MB, read for every command |
| Schema | 15 | 15 | 15 | Read four times for a folder, not for each rule |
| Parse the rule again | 2 | 138 | 1,405 | For the byte limit of text searches |
| Import the rule | 2 | 86 | 834 | |
| Declaration and examples as JSON | 1 | 73 | 696 | |
| Sources for the cache key | 0.5 | 55 | 512 | |
| **The compiler: parse, check, write WebAssembly** | **1.6** | **1.6** | **1.6** | Only for the edited rule. There is no `wasm-opt` |

After `lox-rs` the host remains, and for a Python rule all the rest too.

| One saved rule, `lox try --make` | TypeScript | Rust today | Rust with the changed option |
| --- | ---: | ---: | ---: |
| All | 1,521 ± 24 | 20,935 ± 303 | 8,092 ± 206 |
| Build the Wasm module | – | 17,342 | 4,394 |
| Declaration in native Rust | – | 2,701 | 2,620 |
| Node: types, declaration, reading | 263 | – | – |
| Six starts of Cargo for small tools | 500 | – | – |
| Clippy | – | 347 | 330 |
| Look whether the measurements are fresh | 164 | 197 | 163 |
| `lox`, make and the host | 574 | 430 | 644 |

These include about 20 ms for each program, because the clock is a small wrapper around it.
In the last two columns about 4.5 s are the engine, built again twice: Cargo 1.97 changes its mind about it whenever
`lox-schema` and the declaration of the park take turns. [An earlier study](https://github.com/eddieland/loxodrome-rs/blob/compiler/rust-save/bench/rust-save.md)
with the pinned Rust saw no such rebuild. Somebody with that toolchain should check once.

TypeScript and Rust have no cache for a folder. 32 TypeScript rules take 24.5 s, changed or not, so 100 take over a
minute. 41 Rust rules took ten minutes, and under two with
the changed option.

## B. The compiled result

| Module | From Python | From TypeScript | From Rust today | From Rust, changed option |
| --- | ---: | ---: | ---: | ---: |
| `post_clear`, bytes | 7,913 | 7,822 | 56,848 | 51,831 |
| `chute_steep`, bytes | 5,262 | 4,903 | 24,906 | 23,917 |
| `post_clear`, own steps for a post | 408 | 408 | 616 | 186 |
| `post_clear`, ms on 49,152 things | 246 | 239 | 241 | 239 |
| `chute_steep`, the same map | 53 | 51 | 53 | 57 |
| `post_room`, the same map | 360 | 357 | 359 | 356 |

rustc and LLVM do better in steps and win nothing on the clock. A timer that notes 250 times a second which instruction
runs says why. For 32 Python rules on that map (3.1 s of judging):

| Where the processor was | Share |
| --- | ---: |
| Code of the rules and of the park's measurement module | 2.5 % |
| Between rule and engine | 3.4 % |
| Engine and report: searches, distances, projection, sorting | 94.1 % |

The highest share of rule code in a rule that takes over 100 ms is 6.5 % (`post_rope`). In a whole run (4.3 s with
reading and writing) all rule code is under 2 %. **A perfect code generator would save less than 0.1 s.**

**The WebAssembly by hand** (`post_clear`, `chute_steep`, `pit_size`). There is waste:

- Each `near` builds the list of its kinds in the engine again, one call for each kind. In `post_clear` that is 7 of 18
  calls. All 18 together are under 2 % of the rule.
- Each entry of a list crosses as an `f64`, is checked for a whole number, then for its kind, though the search
  only gives these kinds. Then it is copied into a second list.
- Constants are written to a local and checked for infinity. I expect Cranelift to remove that and did not look.
- The module counts its own steps although this host counts too. A page has no other count, so it stays.
- `rule`, the declaration with its examples, is 40–60 % of a module. It costs 0.4 ms for each opening.

## C. Memory and processors

`compile` peaks at 105 MiB, and that is mypy. `judge` peaks at 59 MiB for 100 rules and 188 MiB for 1,000. Wall and
processor time are the same in every Python case above: **nothing runs in parallel**. `judge --jobs` spreads the judging of the map, not what comes before.

## Worth doing, best first

| | Change | Saves, by a probe | Who notices | Cost and risk | Can it change a verdict? |
| --- | --- | --- | --- | --- | --- |
| 1 | Build the Rust guest as a `cdylib` alone | 14.4 → 2.1 s for a rule, modules 9 % smaller | Everybody who saves a Rust rule, and CI | Two words in two recipes | Not on any map here. Other bytes and fewer steps, so a rule at its budget could stop at another place |
| 2 | Keep the machine code of a module | Host for 1 rule 147 → 13 ms, 100 rules 931 → 432, 1,000 rules 8.8 → 4.4 s | Every `judge` and `try` with a small map (measured), `replay` too | About 100 lines. The folder has to be trusted like the program | No, if the files are intact |
| 2b | Compile on all processors | 100 rules 931 → 718 ms, 1,000 rules 8.8 → 6.6 s, no file needed | The first run in CI | 25 of those lines | No |
| 3 | Reuse unchanged TypeScript and Rust rules in a folder, as for Python | 24 s → about 1 s for 32 (**a guess**, from Python) | Folders with more than a few of them | The key has to name all inputs. Python has the pattern | If the key forgets an input |
| 3b | Start the built `lox-schema`, not `cargo run` | 820 → 532 ms for each TypeScript rule | The same people | Few lines in the Makefile | No |
| 4 | Finish the fast watch (`compiler/instant-save`) | Python 0.87 → 0.12 s, by its own study | Somebody who edits all day | About 5,000 lines with its tests | It has its own proof |

**1.** The crate asks for a `cdylib` and an `rlib` together. Cargo then leaves out the LTO that the profile asks for, and
LLVM optimises every public function of all 41 rules. The probe is in the Makefile of this branch.

**2.** 126 of the 135 ms for one rule are the park's own measurement module, 81 KB from Rust, compiled even for a rule
that never calls it. A folder without measurements would save 5 ms with one rule. The code of 101 modules loads in
3.6 ms and compiles in 430. The probe is [`host/src/ready.rs`](../host/src/ready.rs), so `lox-rs` would gain too. It is
off unless `LOX_COMPILED` names a folder. An entry holds the whole module and is compared byte for byte. Wasmtime
[does not check such files for safety](https://docs.wasmtime.dev/examples-pre-compiling-wasm.html), so they belong
into `target/` and never into a package. Before it ships it needs a limit on its size: 1,000 rules keep 23 MB.

**How I checked.** All 41 Rust rules built both ways gave the same reports on 13 maps, with passes, stops and gaps. The
ways of the host gave reports of the same bytes for 1, 32, 100 and 1,000 rules. `make test-frozen` passed with both
probes, also with kept code. 100 Python modules have the same bytes before and after. Of the Python tests I ran the
197 in seven files, and in Rust the unit tests of the host.

## Dropped, with the number

| Idea | Number |
| --- | --- |
| Write hot parts of the compiler differently, compile rules in parallel | 1.4 ms for each rule. 1.4 of 13.4 s for 1,000 from cold |
| Share the parsed schema between rules | It is shared in Python. In the host at most 0.3 ms for each rule |
| Winch instead of Cranelift | 156 against 430 ms for 101 modules. It works with our step count. Kept code takes 4 ms, and a second code generator is a second place for a fault |
| Cranelift without optimisation, or for size | 354 and 535 ms against 430 |
| The cache that Wasmtime brings | The same gain as 2, but it compresses, adds packages, and [keeps files in the user's cache folder](https://docs.wasmtime.dev/cli-cache.html) |
| Batch calls to the engine, pass the kinds as one number | All crossing is 3.4 % of judging |
| Inline helpers, hoist loops, drop checks | All rule code is 2.5 % |
| Skip examples that cannot have changed | 2.8 ms for each rule, 0.28 s for 100. It would keep verdicts, and the folder cache promises never to do that |
| Reuse the memory of instances in examples | Under a third of those 2.8 ms, by the same timer |
| Skip the second parse where no text is searched | 0.7 of 1.4 ms for each rule. Seven lines, on this branch, exact. Take it or leave it |
| Digest and version of the extension | 25 and 14 ms a command. Too small to notice alone |
| A warm process without the rest of the fast watch | mypy, Ruff and imports are 218 of 420 ms, but keeping them right is what that branch is about |

## Where to stop

After 1, 2 and 3, stop. Then a Python save waits for mypy, Ruff and the start of Python, about 0.3 s, and only the fast
watch goes below. For large maps look into the engine: projecting every line again for each search is the largest
function of the engine in the samples. Look at code generation again only if rule code passes 20 % of a real run.

## Module format 4

**Nothing for speed.** Loading, linking and judging have no cost that another layout would remove. A new engine word
that takes the kinds as one number can come later without another rebuild, because old modules go on with the old
words. But take change 1 into 0.2.0: it needs no new format, it changes the bytes of every Rust module, and everybody
rebuilds at that moment anyway.

## Measure again

From the root after `make types measures`, in the project's Python environment:

```bash
python bench/compiler_speed/run.py target/python.json                          # table A, about ten minutes
python bench/compiler_speed/foreign.py tests/park/rules/post_clear.ts          # one saved rule, also .rs
sh bench/compiler_speed/guest.sh post_clear 3                                  # three ways to build one Rust rule
sh bench/compiler_speed/guests.sh                                              # all of them, both ways
cargo build --release -p loxodrome-host --features winch --bins --examples
python bench/compiler_speed/guests.py tests/park/{three,results,chutes}.json   # and compare their reports
Y=target/try/target/speed/yard_100                                             # run.py has built these
python bench/compiler_speed/host.py tests/park/three.json $Y                   # keep the code, or compile in parallel
target/release/examples/setup $Y/schema.json 9 tests/park/measures/*.wasm $Y/*.wasm
target/release/examples/inside $Y/schema.json MAP.json 9 tests/park/measures/*.wasm $Y/*.wasm
```

`inside` needs Linux on x86-64. For its map write `draw(42, 8192).rows` from [bench/maps.mjs](../bench/maps.mjs) as JSON.
