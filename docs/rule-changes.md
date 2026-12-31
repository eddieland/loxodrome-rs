# Changes to rules

Append one line when a stable promise changes. Use the form below. Include a
command for every edit that can be automated. Keep the old entries.

Run `lox upgrade FOLDER` to see a diff. Only `--write` edits files.
It repairs what examples expect. To bring a rule from 0.1.1 to plain checks
by hand, see [old and new side by side](rewrite-0.2.md).
It reads source without importing it. Check the drawing before applying a
change. A rule may give a reason on purpose.

On a copy of `76193ee`, this repaired all six files for `chute_ends` and
`post_near`. They built again and passed their examples. A second preview
was empty. We still had to identify the new gap in `net_tested` by hand.
See [the measurements](rule-history.md).

## What CI checks

Run `make test-frozen` to rebuild [the fixed sources](../tests/frozen).
Each language has the same twelve rules. The three maps cover complete
data, unknown fields with broken links, and a missing table. The test
compares keys with repeats, subjects, values, units, limits, severity,
positions, passes and gaps. It checks the upper end of the band against
the shared clearance and the extra positions against the map coordinates.
It also runs the Python commands on a copy.
All three sets use the same native judge. This test covers the checkout.
It cannot establish that separately packaged hosts agree.
Some examples reach experimental features. Keep them under review too.

Change the living park freely. For edits under `tests/frozen`, CI compares
the proposed tree with the target branch. Append a line below, including
the words `because` and `Update`. Explain any judgement that a command
cannot make. To check a committed change locally, run
`python3 tests/guard_frozen.py origin/main`.

## Changes

- Missing targets in complete drawings now give `schema` because validation can name the bad link. Update literal `missing_thing` in `no_verdict` or `noVerdict` with `lox upgrade FOLDER --write` after review. Add any newly required gap by hand.
- A search can no longer pass silently with undrawn neighbours because their distance is unknown. Update only rules meant to consider the drawn subset, by choosing `near_drawn` or `nearDrawn` by hand. [Old modules get the correction too](rule-stability.md#repaired-wrong-pass-in-011).
- Update hosts before rebuilding rules for 0.2.0 because 0.1.1 sets a format 4 module aside with `Rule format 4 is unsupported, rebuild for format 3.` On a kept run with such a module, 0.1.1 replay reports a different answer and exits 1. Its `explain` says `Unknown rule` and exits 0. This is no pass. If the run recorded skips, 0.1.1 refuses the kept settings and exits 2. A new host can still replay format 3.
- Rebuild every pair rule in format 4, including numeric checks. The 0.1.1 host cannot load the `near_pair` import or the `distance_limits` declaration. The new host still reads and replays format 3 rules from 0.1.1.
- A rule that returns `Result` never rounds a recorded number to whole base units because a rounded number could pass an exact limit, while a rule written for 0.1.1 keeps its rounding and its verdicts when you build it again.
- Update report readers to check for `"measured" in finding` before reading `finding["measured"]` because a decision without a number omits that key. Display `finding["reason"]` for the failed decision.
- The next build of a module of measurements, and of a Rust rule, changes its bytes once because they held the path of Cargo's build folder and an order that followed the version of the crates. Update each rule that calls a measurement by building it again after the measurements. Otherwise the host stops it with `was built with another edition of the measurement`. Modules already built keep working together, and no verdict changes. From then on neither that version nor the folder changes what `make` and `lox --make` build. An edit, the library or the toolchain still can.
