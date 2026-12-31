# Measure a fall on a wet chute

Move the whole park uphill by 100 m. The wet chute still ends 200 mm
above the ground, with 200 mm of sand. The limit is 300 mm.

**Before**, [`chute.ends`](../tests/park/rules/chute_ends.py) doubles the
exit level measured from the survey datum. Its reading jumps from
200 mm (pass) to 200,200 mm (fail).

```python
height = chute.geometry.height_at(end)
if chute.is_wet:
    height = height * 2
return Measured(max(height - depth, mm(0))).at(end)
```

**After**, measure the fall first. In this park a surveyed kerb at the
exit marks the ground beneath the sand. Sand depth alone cannot give
that level. Both sites now read 200 mm and pass.

```python
@rule("chute.landing", version=1, severity="error", reach=m(1))
def landing(
    chute: Chute,
    max_fall_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), why="One step down"),
) -> Result:
    """Check the fall onto the sand at the exit."""
    end = chute.end()
    depth = chute.into.depth
    kerbs = near(Kerb, end, mm(1))
    if depth is None or not chute.into.holds(end) or len(kerbs) != 1:
        return Gap("cannot_measure", chute)
    kerb = kerbs[0]
    ground = height_at(kerb, kerb.nearest(end))
    fall = height_at(chute, end) - ground
    if chute.is_wet:
        fall = fall * 2
    return check(max(fall - depth, Length.zero()) <= max_fall_mm, at=end)
```

In a plain check, `height_at(line, place)` returns a `Height`. Compare
two heights, subtract them for a `Length`, or move a height up or down
by a length. Doubling a height, adding two heights, dividing them or
comparing one with a length gives this advice.

> Subtract two heights for a fall, or write height.above_datum() for the length above the datum.

**What changes in a working rule?** A difference of heights needs no edit.
For a ceiling above the datum, use `max_site_m: AtMost[Height] = limit(m(250), exact=True, why="Survey ceiling")`.
The settings file still gives `max_site_m = 250`. To keep an existing length
limit, add `.above_datum()` to the reading. Python wraps the survey reading
once. For a direct check of the exit against that ceiling, both spellings
and the old geometry method gave identical Wasm code (493 bytes).
Geometry methods and columns such as `post.height` keep their meaning, and so
does every rule written for 0.1.1. The function `height_at(line, place)` is
newer. A rule that returns `Measured` and takes its result for a length is
refused: write `chute.geometry.height_at(place)` there, or return `Result`.
In the module a height is a `Length`, so a host learns nothing new.
