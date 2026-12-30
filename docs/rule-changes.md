# Changes to rules

Append one line when a stable promise changes. Use the form below. Include a
command for every edit that can be automated. Keep the old entries.

Run `lox upgrade FOLDER` to see a diff. Only `--write` edits files.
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
- Reading an omitted optional drawing now gives `missing_value` because only an explicit null means known absence. Update by rebuilding the generated kinds, rules, measurements and hosts for core revision 4. Pass the owner to plan measurements. If another survey can answer the question, choose it by hand with `is_drawn` or `isDrawn`. Unlocated neighbours now prevent a search pass. Choose `near_drawn` or `nearDrawn` by hand only for rules about the drawn subset.
