---
hide-toc: true
---

# loxodrome

```{image} ../brand/logo.svg
:class: salmon only-light
:alt: A salmon leaps over a wave
```
```{image} ../brand/logo-dark.svg
:class: salmon only-dark
:alt: A salmon leaps over a wave
```

Loxodrome checks map data against rules you write in Python, TypeScript or Rust.
This guide covers Python. Use it if you prepare map data or need to explain why a row failed a check.
It cannot tell you whether the map matches the ground.

[Find your first violation in ten minutes →](tutorial.md)

## Check a map

A Python function measures something. Its `@rule` decorator sets the limit.
A **finding** tells you where the limit broke.
A **gap** tells you what prevented a decision.

[Write a rule](write.md) · [Read a report](read.md) · [Look up a command](commands.rst)

## Measure a distance

[Install the wheel](install.md). Give latitude first, then longitude, in degrees.

```python
import loxodrome as lox

a = lox.Point(lat=0, lon=0)
b = lox.Point(lat=0, lon=1)
metres = lox.geodesic_distance(a, b)
print(round(metres))  # 111195
```

[Choose a distance](distances.md) or look up the [Python functions](geometry.rst).

```{toctree}
:hidden:
:caption: Start
:maxdepth: 1

First finding <tutorial>
install
```

```{toctree}
:hidden:
:caption: How to

write
test
judge
read
compare
tables
distances
```

```{toctree}
:hidden:
:caption: Python reference
:maxdepth: 1

geometry
rules
Python that compiles <subset>
kinds
maps
extras
```

```{toctree}
:hidden:
:caption: Command line
:maxdepth: 1

commands
```

```{toctree}
:hidden:
:caption: Explanations

gaps
rounding
promises
```
