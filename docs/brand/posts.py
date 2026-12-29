"""Draw the README's post spacing and incomplete search from the trial report."""

import json
from pathlib import Path

survey = json.loads(Path("data/rows.json").read_text())
report = json.loads(Path("run.json").read_text())
trial = report["tried"]
assert not report["problems"] and not report["stopped"] and not trial["stopped"]
[finding] = trial["findings"]
[gap] = trial["gaps"]
assert finding["unit"] == "mm" and finding["limit"]["value"] == 1000
assert gap["reason"] == "outside_coverage" and gap["about"] == "post"
first, second = finding["subjects"]
[third] = gap["subjects"]
points = {row["id"]: row["geometry"] for row in survey["post"]}
assert set(points) == {"A", "B", "C"}
for name, pin in [(first, finding["at"]), (second, finding["shown"]["other"])]:
    assert points[name] == [pin["lon_ndeg"], pin["lat_ndeg"]]


def x(lon: int) -> int:
    """Show a strip along the equator at 80 pixels per metre."""
    return 96 + round(lon * 111_319.49e-9 * 80)


assert all(lat == 0 for lon, lat in points.values())
a, b, c = (x(points[name][0]) for name in (first, second, third))
edge = x(max(lon for lon, lat in survey["covers"]["shell"]))
assert a < b < c < edge < c + 80
cm = finding["measured"] / 10


def chart(ink: str, ground: str, unknown: str, accent: str, boundary: str) -> str:
    """Mark both reported positions and the part of the search outside the survey."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 176"
  font-family="sans-serif" font-size="17" text-anchor="middle" fill="{ink}">
<title>{first} and {second} are {cm:g} cm apart. The survey ends within a metre of {third}.</title>
<defs>
  <pattern id="hatch" width="10" height="10" patternUnits="userSpaceOnUse">
    <path d="M0 10L10 0" stroke="{boundary}" opacity=".16"/>
  </pattern>
</defs>
<rect width="620" height="176" fill="{unknown}"/>
<rect width="{edge}" height="176" fill="{ground}"/>
<rect x="{edge}" width="{620 - edge}" height="176" fill="url(#hatch)"/>
<path d="M{edge} 0V176" stroke="{boundary}" stroke-width="2"/>
<circle cx="{c}" cy="88" r="80" fill="{boundary}" fill-opacity=".08"
  stroke="{boundary}" stroke-width="2" stroke-dasharray="6 4"/>
<path d="M{a} 88H{b}" stroke="{accent}" stroke-width="3"/>
<g fill="{accent}" font-weight="bold">
  <text x="{(a + b) // 2}" y="35">Too close</text>
  <text x="{(a + b) // 2}" y="62">{cm:g} cm</text>
  <circle cx="{a}" cy="88" r="9"/><circle cx="{b}" cy="88" r="9"/>
</g>
<circle cx="{c}" cy="88" r="9"/>
<g font-weight="bold">
  <text x="{a}" y="122">{first}</text><text x="{b}" y="122">{second}</text>
  <text x="{c}" y="122">{third}</text>
  <text x="{c - 16}" y="61">1 m radius</text>
  <text x="531" y="94">No verdict</text>
</g>
<path d="M{edge} 22h46" stroke="{boundary}" stroke-width="2"/>
<text x="{edge + 54}" y="28" text-anchor="start">Survey edge</text>
<text x="531" y="119">Unsurveyed</text>
</svg>
"""


folder = Path(__file__).parent
(folder / "posts.svg").write_text(chart("#02243d", "#edf6f4", "#fafafa", "#ac2a15", "#326673"))
(folder / "posts-dark.svg").write_text(chart("#f7f1e6", "#142d36", "#10181f", "#ff9073", "#91c8ce"))
