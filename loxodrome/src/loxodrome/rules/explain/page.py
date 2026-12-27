"""A single offline explanation, using the palette and marks of the report study."""

from __future__ import annotations

import base64
import hashlib
import math
from html import escape
from typing import Any

from .text import PLAN_DISTANCES, STATUS, amount, context, distance_label, sections

Record = dict[str, Any]
XY = tuple[float, float]


def page(result: Record) -> str:
    """Render only escaped text and numeric drawing primitives. No external resources."""
    style_hash = base64.b64encode(hashlib.sha256(_STYLE.encode()).digest()).decode()
    key = escape(result["key"])
    status = escape(STATUS[result["status"]])
    title, _, more = result.get("text", "").partition("\n\n")
    badge = {"pass": "good", "finding": "bad"}.get(result["status"], "unsure")
    out = [
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{style_hash}';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{status} · {key}</title><style>{_STYLE}</style></head>
<body class="{badge}"><main><div class="label"><strong>{status}</strong> <code>{key}</code></div>"""
    ]
    if title:
        out.append(f"<h1>{escape(title)}</h1>")
    if more:
        out.append(f"<p>{escape(more)}</p>")
    for item in context(result):
        out.append(f"<p>{escape(item)}</p>")
    for i, a in enumerate(result.get("occurrences", []), 1):
        if len(result["occurrences"]) > 1:
            out.append(f"<h2>Occurrence {i} · {escape(STATUS[a['status']])}</h2>")
        out.append('<article><div class="visual">' + _plan(a) + "</div><div>")
        for heading, items in sections(a):
            if not items:
                continue
            out.append(f"<section><h2>{escape(heading)}</h2>")
            for item in items:
                tag = "small" if item.startswith("  ") else "p"
                out.append(f"<{tag}>{escape(item)}</{tag}>")
            out.append("</section>")
        out.append("</div></article>")
    return "".join(out) + "</main></body></html>\n"


def _xy(p: Record) -> XY:
    x, y = p["xy_um"]
    return x / 1000, y / 1000


def _plan(a: Record) -> str:
    things = [t for t in a["things"] if t["points"]]
    if not things:
        return "<p>No accepted drawing for this key.</p>"
    points = [_xy(p) for t in things for p in t["points"]]
    reads = a.get("reads", [])
    routes = [r["points"] for r in reads if r["op"] == "own_crossings" and r.get("points")]
    points.extend(_xy(p) for route in routes for p in route)
    distances = [
        r
        for r in reads
        if r.get("at")
        and r.get("to")
        and (r["op"] in PLAN_DISTANCES or (r["op"] == "reading_length" and r.get("field") in ("paired", "nearest")))
    ]
    pins = [p for p in [a.get("at") if a.get("explicit") else None, *a.get("shown", {}).values()] if p]
    if routes:
        # Keep distances along the route in the text. Drawing them again
        # would cover the very edges whose contacts the rule marks.
        edges = {frozenset((_xy(p), _xy(q))) for route in routes for p, q in zip(route, route[1:])}
        distances = [d for d in distances if {_xy(d["at"]), _xy(d["to"])} not in edges]
    if len(distances) > 1 and len(pins) == 2:
        marked = {_xy(p) for p in pins}
        matches = [r for r in distances if {_xy(r["at"]), _xy(r["to"])} == marked]
        if len(matches) == 1:
            distances = matches
    heights = [r for r in reads if r["op"] in ("geometry_height", "vertex_height") and r.get("at")]
    searches = [r for r in reads if r.get("within_mm") and r.get("at") and r.get("known") is False]
    for read in searches:
        x, y = _xy(read["at"])
        radius = read["within_mm"]
        points.extend([(x - radius, y - radius), (x + radius, y + radius)])
    for read in distances:
        points.extend((_xy(read["at"]), _xy(read["to"])))
    if not pins:
        pins = [r["at"] for r in reads if r.get("at") and r.get("known") is False]
    points.extend(_xy(p) for p in pins)
    xs, ys = zip(*points)
    center = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)
    scale = min(296 / max(1, max(xs) - min(xs)), 156 / max(1, max(ys) - min(ys)), 0.5)

    def xy(p: Record) -> XY:
        x, y = _xy(p)
        return 220 + (x - center[0]) * scale, 145 - (y - center[1]) * scale

    title = "Local plan · " + ", ".join(t["id"] for t in things)
    out = [
        f'<figure><svg viewBox="0 0 440 302" role="img" class="plan"><title>{escape(title)}</title>',
        '<path class="north" d="M403 62V30l-7 14 7-3 7 3-7-14"/><text x="403" y="23">N</text>',
    ]
    labels = []
    if a.get("window"):
        border = "M" + " L".join(f"{u:.3f} {v:.3f}" for u, v in map(xy, a["window"]))
        out.append(f'<path class="coverage" d="{border}Z"/>')
    for read in searches:
        x, y = xy(read["at"])
        radius = read["within_mm"] * scale
        out.append(f'<circle class="search" cx="{x:.3f}" cy="{y:.3f}" r="{radius:.3f}"/>')
        labels.append((x, y - radius, amount(read["within_mm"], "mm") + " radius"))
    # The surveyed sides cover the dashes, leaving the joins visible.
    for route in routes:
        d = "M" + " L".join(f"{u:.3f} {v:.3f}" for u, v in map(xy, route))
        out.append(f'<path class="route" d="{d}"/>')
    # Keep a point or line inside a filled area visible.
    for i, t in sorted(enumerate(things, 1), key=lambda item: item[1]["shape"] != "polygon"):
        tone = "subject" if i == 1 else "against"
        coords = list(map(xy, t["points"]))
        x, y = coords[0]
        if len(coords) > 1:
            d = "M" + " L".join(f"{u:.3f} {v:.3f}" for u, v in coords)
            if t["shape"] == "polygon":
                d += " Z"
                tone += " area"
            out.append(f'<path class="{tone}" d="{d}"/>')
        for u, v in coords:
            out.append(f'<circle class="{tone}" cx="{u:.3f}" cy="{v:.3f}" r="4.5"/>')
        name = t["id"] if 0 < len(t["id"]) <= 10 else f"[{i}]"
        labels.append((x, y, name))
    used: list[tuple[float, float, float]] = []
    if len(heights) == 2 and _xy(heights[0]["at"]) != _xy(heights[1]["at"]):
        for height in heights:
            x, y = xy(height["at"])
            value = amount(height["value"], "mm") if height["known"] else "Unknown"
            labels.insert(0, (x, y, value))
    lengths = {r["id"]: r for r in reads if r["op"] in ("line_length", "geometry_length") and r.get("at") and "id" in r}
    if not distances:
        for thing in things:
            length = lengths.get(thing["id"])
            if length and len(thing["points"]) == 2:
                x, y = xy(length["at"])
                u, v = xy(length["to"])
                labels.append(((x + u) / 2, (y + v) / 2, amount(length["value"], length["unit"])))
    below: set[XY] = set()
    beside: set[XY] = set()
    for distance in distances:
        x, y = xy(distance["at"])
        u, v = xy(distance["to"])
        if distance["value"] == 0:
            out.append(f'<circle class="contact" cx="{x:.3f}" cy="{y:.3f}" r="7"/>')
            pins = [p for p in pins if _xy(p) != _xy(distance["at"])]
        else:
            out.append(f'<path class="distance" d="M{x:.3f} {y:.3f}L{u:.3f} {v:.3f}"/>')
        middle = (x + u) / 2, (y + v) / 2
        labels.insert(0, (*middle, amount(distance["value"], distance["unit"])))
        # Keep the length and the lower endpoint's name off a steep segment.
        if abs(y - v) > abs(x - u):
            beside.add(middle)
            below.add((x, y) if y > v else (u, v))
    for pin in pins:
        x, y = xy(pin)
        out.append(f'<circle class="pin" cx="{x:.3f}" cy="{y:.3f}" r="7"/>')
    for x, y, name in labels:
        half = 5.3 * len(name) + 3
        steps: tuple[int, ...] = (27, -17) if (x, y) in below else (-17, 27)
        if (x, y) in beside:
            x += math.copysign(half + 14, 220 - x)
            steps = (6, *steps)
        for step in (*steps, -40, 49, -63, 71):
            v = y + step
            u = min(max(x, half + 6), 430 - half)
            if 24 < v < 256 and not any(abs(u - a1) < half + w and abs(v - a2) < 21 for a1, a2, w in used):
                out.append(f'<text x="{u:.2f}" y="{v:.2f}">{escape(name)}</text>')
                used.append((u, v, half))
                break
    power = 10 ** math.floor(math.log10(112 / scale))
    bar = max(n * power for n in (1, 2, 5) if n * power * scale <= 112.00001)
    label = f"{bar / 1000:g} m" if bar >= 1000 else f"{bar:g} mm"
    out.append(
        f'<path class="north" d="M22 277h{bar * scale:.3f} M22 271v12 M{22 + bar * scale:.3f} 271v12"/>'
        f'<text x="{70 + bar * scale:.3f}" y="283">{label}</text></svg>'
    )
    legend = " · ".join(f"[{i}] {t['kind']} {t['id']}" for i, t in enumerate(things, 1))
    out.append(f"<figcaption>{escape(legend)}</figcaption>")
    if routes:
        out.append("<small>Dashes show where the rule joins drawn places to test for crossings.</small>")
    if len(distances) == 1:
        distance = distances[0]
        mark = "Dot" if distance["value"] == 0 else "Dashed segment"
        out.append(f"<small>{mark} · {escape(distance_label(distance))}</small>")
    elif distances:
        out.append("<small>The plan shows the recorded distances. A dot marks zero distance.</small>")
    if a.get("window"):
        out.append(
            "<small>Shading shows verified coverage. The dashed outline shows the search where recorded.</small>"
        )
    if len(heights) == 2 and _xy(heights[0]["at"]) == _xy(heights[1]["at"]):
        values = [f"{h['id']} " + (amount(h["value"], "mm") if h["known"] else "unknown") for h in heights]
        out.append("<small>Heights at the crossing · " + escape(" and ".join(values)) + "</small>")
    out.append("</figure>")
    return "".join(out)


_STYLE = """
:root {
  color-scheme: light dark;
  --page: #f7f8f4; --paper: #fff; --ink: #192f2b; --muted: #536962; --line: #dce3dc;
  --green: #12634f; --tint: #e4efe7; --blue: #426ba1; --red: #b1382a; --rose: #fcece6;
  --ochre: #955309; --sand: #fcf1d9; --grid: #dce7df; --plan: #f2f6f1; --edge: #869e93;
  --plot: #d4e9dd;
  font: 16px/1.55 system-ui, sans-serif;
}
@media screen and (prefers-color-scheme:dark) {
  :root {
    --page: #101c1b; --paper: #182826; --ink: #edf6ef; --muted: #adc1ba; --line: #354a44;
    --green: #89debf; --tint: #203e35; --blue: #a0c6ff; --red: #ff9f8f; --rose: #482d29;
    --ochre: #ffc775; --sand: #433521; --grid: #293e39; --plan: #11201e; --edge: #829a92;
    --plot: #234f41;
  }
}
* {box-sizing:border-box}
body{max-width:1060px;margin:auto;padding:0 4vw 4rem;background:var(--page);color:var(--ink);overflow-wrap:anywhere}
.good{--alarm:var(--green);--tint2:var(--tint)}
.bad{--alarm:var(--red);--tint2:var(--rose)}
.unsure{--alarm:var(--ochre);--tint2:var(--sand)}
.label{display:flex;align-items:baseline;gap:.7rem;flex-wrap:wrap;margin:1.5rem 0 .6rem}
strong{color:var(--alarm);background:var(--tint2);padding:4px 10px;border-radius:7px}
code{font:.97rem ui-monospace,monospace;min-width:0}
h1{font:500 clamp(1.6rem,3.6vw,2.55rem)/1.15 Georgia,serif;letter-spacing:-.035em;max-width:28em;margin:.5rem 0}
h2{font-size:1.2rem;letter-spacing:-.02em;margin:0 0 .4rem}
p{margin:.26rem 0} small,main>p,figcaption{display:block;color:var(--muted)}
article{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:2rem;align-items:start;
border-top:1px solid var(--line);padding-top:1.3rem;margin-top:1.3rem}
figure{margin:0 0 1rem} figcaption{font-size:.92rem;margin:.3rem 0}
section+section{margin-top:1rem;border-top:1px solid var(--line);padding-top:1rem}
section p{font-variant-numeric:tabular-nums} section small{padding-left:1rem}
small{font-size:.9rem;margin-bottom:.45rem}
svg{display:block;width:100%;fill:none;stroke-linecap:round;stroke-linejoin:round}
.plan{border:1px solid var(--line);background-color:var(--plan);
background-image:linear-gradient(var(--grid) 1px,transparent 1px),
linear-gradient(90deg,var(--grid) 1px,transparent 1px);
background-size:10% 14.57%;stroke-width:4}
text{font:600 18px system-ui,sans-serif;fill:var(--ink);stroke:var(--plan);stroke-width:5;paint-order:stroke;
text-anchor:middle}
.subject{stroke:var(--green)}.against{stroke:var(--blue)}.area{fill:var(--plot);fill-rule:evenodd}
.coverage{stroke:var(--edge);fill:var(--plot);fill-opacity:.8;stroke-width:2}
circle.search{stroke:var(--ochre);stroke-dasharray:5 6;fill:none;stroke-width:3}
.route{stroke:var(--ochre);stroke-dasharray:6 5;stroke-width:3}
.distance,.pin{stroke:var(--alarm)}.distance{stroke-dasharray:6 6}
circle.contact{fill:var(--alarm);stroke:var(--paper);stroke-width:2}
circle{fill:var(--paper)}.north{stroke:var(--ink);stroke-width:2.5}
@media(max-width:750px){article{display:block}.visual{margin:0 auto 1.2rem;max-width:30rem}}
@media print{article{display:block;border:0;padding:0}.visual{max-width:26rem}figure,section{break-inside:avoid}}
"""
