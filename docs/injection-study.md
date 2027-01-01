# What a rule can ask for in its signature

1. **Keep today's way.** The thing judged, a pair, both ends of a link, limits and settings can already stand in the signature.
2. Fetching is a small part of a rule: 13 of 98 lines in 12 park rules. 40 lines say the rule, 28 measure, 17 guard.
3. Unknown values need almost no guards. Most of the 17 lines ask whether something is there at all, which is part of the rule.
4. The weak spot is the messages: three different mistakes get one sentence, and asking for a linked pit gets no help.
5. mypy and pyrefly see 4 of 10 likely mistakes in a signature. `lox check` refuses all 10.
6. A value can be written once today (`[measure.…]`), but no value is computed once for several rules.
7. I built that as a throwaway. With a dear value in ten rules it saves 88%, with a length or a linked depth nothing.
8. Our test park would gain 2% (7 of 351 ms), the camp nothing: their rules measure different things.
9. Computing once needs no new signature. Filling a value in before the rule starts turns skips into gaps.
10. Order: mend five messages, show `each=Chute.into` in the guide, count repeated measuring in real sets. Then decide.

State of `2ba517ab`. Everything was run on copies. The prototype is not on this branch.

## 1. What we have

| Parameter in Python | Recognised by | TypeScript | Rust |
| --- | --- | --- | --- |
| The thing: `post: Post` | First, no default, the kind as its type | `each: Post`, then `judge(post)` | the type in `judge(post: Post)` |
| Both ends of a link: `frame: Frame, post: Post` | `each=Frame.posts`, and the order | `each: Frame.posts` | `.each(Frame::POSTS)` |
| A pair: `post: Post, other: Post` | `each=pairs(Post, within=m(2))` | none | none |
| A limit: `max_run_mm: AtMost[Length] = limit(…)` | Type, default and unit in the name | `limit: atMost("max_run_mm", Length)`, in the object | `AtMost("max_run_mm")` in `RULE` |
| A setting: `min_run_mm: Length = setting(…)` | The same, with a plain type | `input(…)`, then `setting("min_run_mm", Length)` | `input(…)`, then `RULE.setting("min_run_mm")` |

Position says what is judged, and the default says what is a number. The name carries the unit, and the settings file finds a number by it. Old rules that return `Measured` have only the subjects there. In TypeScript and Rust the body asks for a setting by a text, so a wrong name shows later.

**The signature is read three times.** `plain.py` reads the source before the import. The compiler reads it again (`plain.rs`, `declare.rs`). `rule.py` binds the values by name for the Python run. `lox check`, `lox try` and the examples go through all three. `settings.py` prints the numbers of the signature as TOML for the engine. Reports, `explain`, `find` and `fuzz` take the facts from the compiled module and read no signature.

**Can they disagree?** I tried 13 unusual spellings. None gave two different answers. One was read by the first and refused by the second: `mm(0x5dc)`. A digest of the source and a comparison of both declarations stand between them.

Ten likely mistakes, in a rule about posts:

| Written | `lox check` says | mypy, pyrefly |
| --- | --- | --- |
| `post` | give each subject its kind directly, such as chute: Chute | both |
| `posts: list[Post]` | the same | neither |
| `post: Post \| None` | the same | both, in the body |
| `post: Pots` | the type of `post` is a kind by its own name, such as `slide: Slide` | both |
| `chute: Chute, pit: Pit` | the function takes other things than `each=` says | neither |
| `slide: Slide, length: Length` | length is a Length, so its name has to end in the unit that reports show, one of _um, _mm, … | neither |
| `max_tether_mm: AtMost[Length]` | max_tether_mm has no number. Write max_tether_mm: AtMost[Length] = limit(mm(…), round_to=mm(1), why="…") | neither |
| `max_tether_mm: Length = limit(…)` | max_tether_mm is a plain Length. If check(…) compares with it, its type is AtMost[Length], … | both |
| `post: Post, *, max_…` | write the subjects and numbers as ordinary parameters | neither |
| `passage_mm: Length = setting()` | passage_mm has no number, here or in a .toml file. Take number and why from the old rule or its file in version control … | neither |

The messages about numbers are good. Those about subjects are not: the fifth does not name `each=Chute.into`, and the sixth asks for a unit where the answer is "measure it in the rule". With quotes, `"AtMost[Length]"`, the author even reads "its type is AtMost[None]". An editor sees ordinary annotations, so it completes `post.`, but cannot know what loxodrome will fill in.

## 2. What a rule fetches by itself

Lines of the body, without docstring, comments and blank lines, each in one class, by hand. Each cell: fetch, guard, measure, say the rule.

| | | | |
| --- | --- | --- | --- |
| chute.ends 3, 2, 1, 5 | chute.drops 1, 2, 2, 1 | chute.enters 1, 2, 6, 5 | post.clear 2, 0, 0, 7 |
| post.room 1, 2, 0, 5 | post.load 1, 0, 0, 5 | post.passage 1, 0, 1, 3 | post.rope 0, 2, 1, 1 |
| slide.gap 2, 0, 7, 3 | walk.middle 1, 5, 4, 1 | chute.grade 0, 2, 3, 1 | chute.run 0, 0, 3, 3 |

**Together 98 lines: 13 fetch, 17 guard, 28 measure, 40 say the rule.**

* **Neighbours.** `near(Frame, post, meters(2))` is one line and says the reach. A signature would not make it shorter.
* **A linked thing that must be there.** `pit = chute.into` gives a gap by itself if the pit is missing. `each=Chute.into` with `chute: Chute, pit: Pit` works today. The key of a finding then changes from `C` to `C/P`.
* **A repeated measurement.** A Python helper or a `[measure.…]` is written once. If it searches, each rule must repeat its `reach`. Without that the message is misleading: "near needs a place from this judgement".
* **A shared setting.** `[shared]` in the schema holds `passage_mm` for two park rules. It needs a `.toml` beside each rule, and then no number of that rule can stay in the signature.
* **Rows of another kind.** Only by link or `near`. None of the 12 wants a whole table.

## 3. Other designs

| | pytest fixture | `Annotated[Length, Depends(f)]` | A marked default (today) | A computed property, `post.frame_gap` |
| --- | --- | --- | --- | --- |
| First reading | Where does it come from? Search for the name | Says it all, but long | Says it all | Reads like a surveyed value, though it is none |
| Type checkers | Do not connect name and value | Do not check that `f` gives a Length | Check the default against the type | Check it fully through `kinds.py` |
| A wrong name | Known only when it runs | An ordinary Python error | An ordinary Python error | An ordinary Python error |
| WebAssembly, and the same answer in Python | Both must find names across files | Both readers must learn `Annotated` | Done, and compared | Schema compiler and three languages |
| Where a number came from | Hidden | Visible | Visible, in the report too | Must be marked as computed |
| Unknown values | Before the rule starts | Before the rule starts | Numbers are never unknown | When read, as today |

**The last row decides.** A chute ends beside its pit, and nobody has measured the sand. Today the rule skips it, as the sand does not matter there. I moved `depth = pit.depth` above the question, which is what filling in does. The example then got a gap (`missing_value`). That is no false pass, but somebody is sent to measure for nothing.

## 4. Three designs

Before, shortened. All three pass their examples today:

```python
@rule("chute.ends", version=1, severity="error")
def chute_ends(chute: Chute, max_fall_mm: AtMost[Length] = limit(mm(300), …)) -> Result:
    pit = chute.into
    …

@rule("post.clear", version=6, reach=meters(2), horizon=meters(2))  # post_clear.toml: min_room_mm = "passage_mm"
def post_clear(post: Post, min_room_mm: AtLeast[Length] = limit(round_to=mm(1))) -> Result:
    …

@rule("post.passage", version=2, severity="warning")
def post_passage(post: Post, min_gap_mm: AtLeast[Length] = limit(mm(1000), …)) -> Result:
    frames = post.carries
    if len(frames) != 2:
        return Skip("not two frames")
    least = nearest_gap(frames[0], frames[1]).min()
    return check(least.value >= min_gap_mm, at=least.at, beside=least.beside)
```

**A. Only messages and the guide.** post.clear and post.passage stay. chute.ends may take both ends, one line less:

```python
@rule("chute.ends", version=2, each=Chute.into, severity="error")
def chute_ends(chute: Chute, pit: Pit, max_fall_mm: AtMost[Length] = limit(mm(300), …)) -> Result:
```

**B. A shared number in the signature.** As A, and post.clear needs no file. Both readers learn one word. The number stays in the schema, so one edit still serves all rules:

```python
def post_clear(post: Post, min_room_mm: AtLeast[Length] = limit(shared="passage_mm", round_to=mm(1))) -> Result:
```

**C. A measurement that is kept for each thing.** As B, and the schema says `keep = true` on `[measure.frame_gap]`. The rule calls it as it calls any measurement now:

```python
def post_passage(post: Post, min_gap_mm: AtLeast[Length] = limit(mm(1000), …)) -> Result:
    gap = frame_gap(post)
    if gap is None:
        return Skip("not two frames")
    return check(gap >= min_gap_mm)
```

One line less, but **the finding loses its two places**: a measurement gives one value, and a place lasts for one judgement only. I would not go on to `gap: Length | None = given(frame_gap)`. It saves one more line, computes nothing less, and brings the early gaps of part 3.

### What computing once saves

The prototype is a copy of the native host that keeps the number of a measurement for each thing during one run. Real compiled rules, the large bench map (6,144 things), 4 CPUs, medians of 9 runs in alternating order, in ms. Each cell: every rule computes, then kept.

| Value | 1 rule | 3 rules | 10 rules | 30 rules | Saved at 10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Length of a slide | 5.2 / 5.5 | 13.0 / 12.4 | 35.4 / 36.2 | 100 / 101 | nothing |
| Depth of the pit of a chute | 2.3 / 2.3 | 5.1 / 5.3 | 16.7 / 15.4 | 40.2 / 40.3 | within noise |
| Nearest other post within 2 m | 6.8 / 4.7 | 12.5 / 10.1 | 39.9 / 26.1 | 110 / 67.3 | 35% |
| Narrowest gap of two frames | 61.7 / 61.9 | 176 / 61.4 | 590 / 69.8 | 1,774 / 92.2 | 88% |

One rule alone should gain nothing, so 6.8 against 4.7 shows the noise of small times. Keeping takes 8 bytes for each thing and value. Findings and gaps were the same with and without it, also on a map with missing depths and links. An unknown value was asked again, so each gap had its own cause. Where all values were unknown, the narrowest gap took 209 ms as a shared measurement and 58 ms inside the rule. I do not know why.

**Do our sets repeat dear values?** I counted each question by its content, over whole sets, with a clock around it:

| Set | Whole | Measuring | Of it, asked before by another rule |
| --- | ---: | ---: | ---: |
| Park, 40 Python rules | 351 ms | 199 ms | **7.1 ms, 2% of the whole** |
| Camp, 25 rules, 24,796 things | not timed | 14 ms | **none** |

Three of the park's dearest rules (post.passage, post.rope, post.strip) look at the same frames and ask three different things. What does repeat are searches with another reach: 11 ms in the park, and 11% of the camp in [the earlier study](study-set-statistics.md). A named value would not join 2 m and 2.1 m.

**What the prototype leaves out:** the page, the Python run, edits (a kept value must bring back what it read), `explain`, fuel, and places. The branch `rules/measure-once` found cheap unique widths 24% slower with reuse. Both sets are invented, so they do not show what real sets do.

## 5. What I would do

1. **Mend five messages.** For two kinds without `each=`: "For each chute with its pit write `each=Chute.into`". For `length: Length`: "loxodrome does not fill in length. Measure it in the rule". One sentence each for a list, for `| None` and for a missing type. Also the two smaller faults above, `AtMost[None]` and the missing `reach`.
2. **Show `each=Chute.into` in the guide**, with the changed key.
3. **Let `lox profile FOLDER` count repeated measuring**, as it counts searches. That is the missing number.
4. **B, if somebody asks.** Three park rules share a number.
5. **C only after step 3**, and called in the body.

Leave alone: how things are matched, one default for each number, refusing `Annotated`, and `near` in the body.

**What would change my mind.** For C, a real set where another rule has asked for a fifth of the time before. For values in the signature, authors who often forget to measure first, or a way to fill in only when the rule reads the value. For the three readers, one pair of different answers: then the compiler should be the only reader.

## The engine session

It has the same problem, but for other people. `near(Post, post, …)` does not say that it needs an open map, and neither do most of the 126 public functions in the engine's `session` and `judge` modules. They find one session for each thread, which holds the map chosen last. For rules that is right: a module sees one map, and an import has no place to say more. For the host it is a hidden input. A missing map is known only when it runs, choosing another map ends all places, and a judge inside a judge must put the outer one aside and restore it. The profiler's own comment tells its caller to choose the old map again. I found no wrong answer from this. I would pass `&mut Session` inside the engine, as `rows::edit` already takes its map, and keep the global only where WebAssembly and Python come in. That is a clean-up in small steps, and no reason to touch a rule.
