"""A single offline explanation, using the palette and marks of the report study."""

from __future__ import annotations

import base64
import hashlib
import math
from html import escape
from typing import Any

from .text import STATUS, amount, condition, context, sections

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
<body class="{badge}"><header><b><svg viewBox="0 0 36 36" aria-hidden="true">
<path d="M4 12Q10 0 21 4T33 20Q30 33 17 32T4 12Z M9 15Q13 5 21 9T28 21Q24 29 16 27T9 15Z
M14 16Q17 10 21 14T22 22Q14 26 14 16Z"/></svg>Loxodrome</b><span>Rule explanation</span></header>
<main><div class="label"><strong>{status}</strong> <code>{key}</code></div>"""
    ]
    if title:
        out.append(f"<small>What the rule checks</small><h1>{escape(title)}</h1>")
    if more:
        out.append(f"<p>{escape(more)}</p>")
    for item in context(result):
        out.append(f"<p>{escape(item)}</p>")
    for i, a in enumerate(result.get("occurrences", []), 1):
        if len(result["occurrences"]) > 1:
            out.append(f"<h2>Occurrence {i} · {escape(STATUS[a['status']])}</h2>")
        out.append('<article><div class="visual">' + _plan(a) + _rulers(a) + "</div><div>")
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


def _rulers(a: Record) -> str:
    out = []
    for i, reading in enumerate(a.get("readings", [])):
        limits: list[Record] = []
        for end in a["ends"]:
            for case in end["cases"]:
                if not case.get("limits"):
                    continue
                limit = case["limits"][i]
                if condition(reading, limit) not in [condition(reading, item) for item in limits]:
                    limits.append(limit)
        if not limits:
            continue
        unit = reading["unit"]
        bound = a.get("bound", {}).get("direction") if i == 0 else None
        outcomes = {case["limits"][i].get("result") for end in a["ends"] for case in end["cases"] if case.get("limits")}
        certain = next(iter(outcomes)) if len(outcomes) == 1 else None
        if any(case.get("off") for end in a["ends"] for case in end["cases"]):
            certain = None
        prefix = {"lower": "At least ", "upper": "At most "}.get(str(bound), "")
        prefix = {"pass": "Pass · ", "finding": "Finding · "}.get(str(certain), "Reading · ") + prefix
        marks = []
        color = {"pass": "passed", "finding": "actual"}.get(str(certain), "uncertain")
        if "measured" in reading:
            value = reading["measured"]
            marks.append((prefix + amount(value, unit), value, value, color))
        for limit in limits:
            low = limit["value"]
            high = limit.get("upper", limit)["value"]
            marks.append(("Pass " + condition(reading, limit), low, high, "limit"))
        minimum = min(0, *(m[1] for m in marks))
        maximum = max(0, *(m[2] for m in marks))

        if reading["sense"] in ("band", "above", "at_least"):
            maximum += max(1, (maximum - minimum) * 0.15)

        def x(n: float) -> float:
            return 14 + 392 * (n - minimum) / max(maximum - minimum, 1)

        out.append(f"<figure><figcaption>{escape(reading['name'])}</figcaption>")
        for label, lo, hi, tone in marks:
            ranges = [(0, hi)]
            if tone == "limit":
                if reading["sense"] == "band":
                    ranges = [(minimum, lo), (hi, maximum)]
                elif reading["sense"] in ("above", "at_least"):
                    ranges = [(lo, maximum)]
                else:
                    ranges = [(minimum, lo)]
            path = " ".join(
                f"M{x(start):.3f} 11H{x(end):.3f} M{x(start):.3f} 5v12 M{x(end):.3f} 5v12" for start, end in ranges
            )
            out.append(
                f'<p class="{tone}">{escape(label)}</p>'
                f'<svg viewBox="0 0 420 22" aria-label="{escape(label)}" role="img">'
                f'<path class="track" d="M14 11H406"/><path class="{tone}" '
                f'd="{path}"/></svg>'
            )
        out.append("</figure>")
    return "".join(out)


def _xy(p: Record) -> XY:
    x, y = p["xy_um"]
    return x / 1000, y / 1000


def _plan(a: Record) -> str:
    things = [t for t in a["things"] if t["points"]]
    if not things:
        return "<p>No accepted drawing for this key.</p>"
    points = [_xy(p) for t in things for p in t["points"]]
    reads = a.get("reads", [])
    distances = [
        r
        for r in reads
        if r.get("at")
        and r.get("to")
        and (r["op"] == "place_distance" or (r["op"] == "reading_length" and r.get("field") in ("paired", "nearest")))
    ]
    pins = [p for p in [a.get("at") if a.get("explicit") else None, *a.get("shown", {}).values()] if p]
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
    for i, t in enumerate(things, 1):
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
    if len(distances) == 1:
        d = distances[0]
        x, y = xy(d["at"])
        u, v = xy(d["to"])
        out.append(f'<path class="distance" d="M{x:.3f} {y:.3f}L{u:.3f} {v:.3f}"/>')
        labels.insert(0, ((x + u) / 2, (y + v) / 2, amount(d["value"], d["unit"])))
    for pin in pins:
        x, y = xy(pin)
        out.append(f'<circle class="pin" cx="{x:.3f}" cy="{y:.3f}" r="7"/>')
    for x, y, name in labels:
        half = 5.3 * len(name) + 3
        for step in (-17, 27, -40, 49, -63, 71):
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
    if len(distances) == 1:
        out.append("<small>The dashed segment shows a recorded plan distance.</small>")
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
  --hatch: #e2eae1; --plot: #d4e9dd;
  font: 16px/1.55 system-ui, sans-serif;
}
@media screen and (prefers-color-scheme:dark) {
  :root {
    --page: #101c1b; --paper: #182826; --ink: #edf6ef; --muted: #adc1ba; --line: #354a44;
    --green: #89debf; --tint: #203e35; --blue: #a0c6ff; --red: #ff9f8f; --rose: #482d29;
    --ochre: #ffc775; --sand: #433521; --grid: #293e39; --plan: #11201e; --edge: #829a92;
    --hatch: #2a4139; --plot: #234f41;
  }
}
* {box-sizing:border-box}
body{max-width:1060px;margin:auto;padding:0 4vw 4rem;background:var(--page);color:var(--ink);overflow-wrap:anywhere}
.good{--alarm:var(--green);--tint2:var(--tint)}
.bad{--alarm:var(--red);--tint2:var(--rose)}
.unsure{--alarm:var(--ochre);--tint2:var(--sand)}
header,header b,.label{display:flex;align-items:center;gap:.7rem;flex-wrap:wrap}
header{min-height:72px;border-bottom:1px solid var(--line);color:var(--muted)}
header b{font-size:1.18rem;color:var(--ink)}
header svg{width:36px;stroke:var(--green);fill:none;stroke-width:2.2}
.label{margin:1.7rem 0 .7rem}
strong{color:var(--alarm);background:var(--tint2);padding:4px 10px;border-radius:7px}
code{font:.97rem ui-monospace,monospace;min-width:0}
h1{font:500 clamp(2rem,4vw,3.2rem)/1.1 Georgia,serif;letter-spacing:-.035em;max-width:28em;margin:.5rem 0}
h2{font-size:1.2rem;letter-spacing:-.02em;margin:0 0 .4rem}
p{margin:.26rem 0} small,main>p,figcaption{display:block;color:var(--muted)}
article{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:2rem;align-items:start;
background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:2rem;margin-top:1.4rem}
figure{margin:0 0 1rem} figcaption{font-size:.92rem;margin:.3rem 0}
section+section{margin-top:1rem;border-top:1px solid var(--line);padding-top:1rem}
section p,figure p{font-variant-numeric:tabular-nums;font-weight:550}
small{font-size:.9rem;margin-bottom:.45rem}
svg{display:block;width:100%;fill:none;stroke-linecap:round;stroke-linejoin:round}
.plan{border-radius:10px;border:1px solid var(--line);background-color:var(--plan);
background-image:linear-gradient(var(--grid) 1px,transparent 1px),
linear-gradient(90deg,var(--grid) 1px,transparent 1px);
background-size:10% 14.57%;stroke-width:4}
text{font:600 18px system-ui,sans-serif;fill:var(--ink);stroke:var(--plan);stroke-width:5;paint-order:stroke;
text-anchor:middle}
.subject{stroke:var(--green)}.against{stroke:var(--blue)}.area{fill:var(--plot);fill-rule:evenodd}
.coverage{stroke:var(--edge);fill:var(--plot);fill-opacity:.8;stroke-width:2}
circle.search{stroke:var(--ochre);stroke-dasharray:5 6;fill:none;stroke-width:3}
.distance,.pin{stroke:var(--alarm)}.distance{stroke-dasharray:6 6}
circle{fill:var(--paper)}.north{stroke:var(--ink);stroke-width:2.5}
.track{stroke:var(--line);stroke-width:3}.limit,.passed{color:var(--green)}
.actual{color:var(--red)}.uncertain{color:var(--ochre)}
path.limit,path.actual,path.passed,path.uncertain{stroke:currentColor;stroke-width:4}
@media(max-width:750px){article{display:block;padding:1rem}header{font-size:.9rem}}
@media print{article{display:block;border:0;padding:0}.visual{max-width:26rem}figure,section{break-inside:avoid}}
"""
