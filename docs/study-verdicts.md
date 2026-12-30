# What does a rule return?

| Possible misreading | Today | Change the words | Typed parameters |
| --- | --- | --- | --- |
| [post.tether](../tests/park/rules/post_tether.py)<br>1500.3 mm passes | `Measured(d).at(p)` | `ForComparison(d).at(p)` | `reading(d).at_most(max_tether_mm)`<br>`.at(p)` |
| [chute.surveys](../tests/park/rules/chute_surveys.py)<br>1 means surveyed | `Measured(0 if known else 1).at(p)` | `ForComparison(0 if known else 1).at(p)` | `Pass() if known else Fail("survey missing").at(p)` |
| [post.load](../tests/park/rules/post_load.py)<br>two still fit | `Measured(n)` | `ForComparison(n)` | `reading(n).below(crowded_at)` |
| [chute.run](../tests/park/rules/chute_run.py)<br>two breaches give two findings | `Measured.nothing()` or<br>`also("max_end_mm", e)`<br>`Measured(s)` | `Skip("short ride")` or<br>`compare_also("max_end_mm", e)`<br>`ForComparison(s)` | `Skip("short ride")` or<br>`together(`<br>`reading(s).at_most(max_start_mm),`<br>`reading(e).at_most(max_end_mm))` |
| [post.pair](../tests/park/rules/post_pair.py)<br>`nothing()` loses pairs | `emit(b, Measured(d))`<br>`Measured.nothing()` | `emit(b, ForComparison(d))`<br>`FinishEmissions()` | `emit(b, reading(d)`<br>`.at_least(min_apart_mm))`<br>`FinishEmissions()` |
| [post.depth](../tests/park/rules/post_depth.py)<br>two known levels pass | `Measured(n)`<br>`.lower_bound(r, f)` | `ForComparison(n)`<br>`.known_minimum(r, f)` | `lower_bound(n, r, f)`<br>`.at_most(max_levels)` |
| [chute.grade](../tests/park/rules/chute_grade.py)<br>wet stops all checks | `raise NoVerdict(r, c)` | `return Gap(r, c)` | `return Gap(r, c)` |
| [post.passage](../tests/park/rules/post_passage.py)<br>two pins, two keys | `Measured(d).at(p)`<br>`.show(beside=q)` | `ForComparison(d).at(p)`<br>`.show(beside=q)` | `reading(d).at_least(min_gap_mm)`<br>`.at(p).show(beside=q)` |

Shortened returns. The engine compares both returned and emitted readings. Only the proposed survey rule decides for itself. The full tether distance passes at 1500 mm and fails at 1500.3. `at_most` and `at_least` allow equality. `below` and `above` exclude it. `max_start_mm.compare(s)` hides that distinction.

```python
@rule("chute.run", version=1)
def chute_run(
    chute: Chute,
    max_start_mm: Annotated[AtMost[Length], Nearest(mm(1))],
    min_run_mm: Annotated[Length, Input],
    max_end_mm: Annotated[AtMost[Length], Nearest(mm(1))],
) -> Result:
    """Both ends of a ride must be low enough."""
    if chute.geometry.length().rounded("mm") < min_run_mm:
        return Skip("short ride")
    end = chute.geometry.height_at(chute.end())
    start = chute.geometry.height_at(chute.start())
    return together(reading(start).at_most(max_start_mm), reading(end).at_most(max_end_mm))
```

Read the exit first so the same missing height interrupts the rule. With neither staff nor rail, 2001/301 mm gives **one** finding. Start wins by declaration order, end is listed as an alternative. At 1800/301 with both flags unknown the possible 450 mm allowance leaves a gap. A 999 mm ride leaves no passing key.

**Result** can carry a reading, a skip or a gap. `Skip(why)` leaves its reason in source. `FinishEmissions()` keeps the pairs. A returned `Gap(reason, about)` cancels them for that call. A callback gap affects one occurrence. With a maximum of two, a lower bound of two leaves a gap. Three proves failure. After an uncovered search, `search_lower_bound(n)` replaces `so_far()` and counts completed searches only.

[Three fresh agents](../bench/verdicts/trial.txt) each saw one spelling with settings, no docs or examples. Each got **0 of 8 outcomes wrong**. All hedged on missing flags. Only the third named the primary breach. Each wrote a correct two-limit pit check on the first try (**1/1 each**, by inspection). Human readability remains untested.

<div style="break-before: page"></div>

## What would it cost?

**I’d try typed parameters with rule authors.** The return pairs a reading with a direction and a settings key. Changing only the words is shorter, but the primary stays implicit and the second name unchecked. The trial yielded no winner on outcomes.

**Precision in 0.2.0.** Require a choice for every new quantity limit. In today’s syntax `exact=True` takes the full reading and `exact=False` rounds to the unit written in the key. The rename puts `compare=Full` or `compare=Nearest(mm(1))` on the constructor. The typed form puts `Full` or `Nearest(mm(1))` in `Annotated`. Half steps round away from zero. Steps other than one named unit need engine support. Counts and inputs need neither choice.

**[Strict mypy](../bench/verdicts/probes.py)** caught missing returns in all three spellings. It accepted unused limits in all three. Only the generics caught a length against a count. Check all measured paths for missing or repeated limits separately. `-> Annotated[Length, AtMost(...)]` checks Length, rejects Skip and hides the limit again. Even wrong metadata passed. In generated `Pit.depth`, `Annotated[Length | None, "mm"]` preserved optionality. Dropping `value(unit="mm")` broke schema loading.

**Settings.** The six-line signature grew to [eight](../bench/verdicts/trial.txt) with inline `Setting(value=…, range=…, why=…)`, eighteen including `@rule` with severity and three `When` exceptions. Keep shared defaults, reasons and exceptions in TOML. The [82c98b8 reader](https://github.com/eddieland/loxodrome-rs/blob/82c98b8ea97f7b608fcbbcc6ba1966a68f394853/loxodrome/src/loxodrome/rules/settings.py) rejected raw parameters. Translating literal annotations to constructor calls let it read all three exceptions without importing the rule. Retain its checks against dynamic expressions and two sources of defaults.

| Chute sketches | How to bind a limit | Same operation in the body |
| --- | --- | --- |
| TypeScript object | `max_start_mm: atMost(nearest(mm(1)))` | `reading(start).atMost(max_start_mm)` |
| Rust struct | `max_start_mm: AtMost(Mode::Nearest(mm(1.)))` | `reading(start).at_most(s.max_start_mm)` |

Both sketches passed type checks against park kinds. Guest compilation remains untested. Rust’s `Ok` means the call succeeded, even for a skip. Let `together` and `skip` wrap it and keep `?` for gaps.

### What needs engine support

* **Decisions.** On two crossings the probe returned Pass at `C@S#1` and Fail at `C@S#2`. Today’s numeric rule replayed with a warning, then an error under a profile. The engine refused a declaration without `limit`. For a new decision variant, record passing keys on request. Show “survey missing”, subjects, pin and severity without a reading or delta. Keep trial, severity and off controls. Reject threshold overrides. Compare repeated keys with their details. Report, watch and fuzz need changes. Preserve the reason in the module and replay the full report from the format 1 archive.
* **Computed cases.** A 1600 mm path passes within two steps of a fountain and fails farther away. Give each case its own range and setting, say `near_fountain_mm = 1800` and `elsewhere_mm = 1200`. Return `reading(width).at_most(near_fountain_mm)` on the first branch. A missing route leaves a gap here. Declare a choice of limits, save the selected name for replay and report it as `limit.name`. Both other spellings need two guarded rules. A joint check requires every reading.

[Format 3](../contract.md) covers the Python translation. Both proposals need new engine and host support. New tags rejected by old readers can extend format 3. Changing existing field meanings requires format 4. Keep old rules working without warnings. Skip text needs a new channel only if reports must show it.

**Migration at 954d37f.** `lox upgrade` offered zero edits in 100 sources. The [Python rehearsal](../bench/verdicts/park.py) kept 9/32 modules byte-identical, retaining the numeric survey. Explicit precision alone kept 17/34 in TypeScript and 16/33 in Rust. File 100, `slide_early.ts`, failed as designed. Changed modules matched on nine maps × three profile choices including passes and trials, excluding build identity. Suffixes misclassified two Rust counts ending in `_m`. Reading the declared type fixed both. Pinning rounding blocked a later exact override on `post.near`. Review skip reasons and 0/1 intent by hand. Full migration across languages remains unproven.
