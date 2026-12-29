"""Two views of the same decision. Neither runs a rule or compares readings."""

from __future__ import annotations

import base64
import hashlib
import json
from decimal import Decimal
from html import escape
from typing import Any

from loxodrome.rules.brand import FAVICON, palette
from loxodrome.rules.explain.page import _plan
from loxodrome.rules.explain.text import STATUS, amount, condition

Record = dict[str, Any]
_SIDES = ("before", "after")
_TITLES = {"different": "First difference", "same": "Same result", "cannot tell": "Cannot tell"}


def terminal(data: Record) -> str:
    """Show the deciding source lines, the evidence and the rows left after replay."""
    out = [f"{_TITLES[data['status']]}   {data['key']}", data["reason"]]
    if data["status"] == "different":
        first = data["first"]
        step = data["steps"][first]
        out.append(f"Step {first + 1} of {len(data['steps'])} · {step['kind']}")
        for side in _SIDES:
            run = data[side]
            out.extend([f"{side.title()} · v{run['version']} · {STATUS[run['status']]}", "  " + run["summary"]])
            event = step[side]
            if event:
                out.append("  " + event["label"])
                if site := _site(event, _files(run)):
                    file, line, lines = site
                    out.extend([f"  {file}:{line}", "  > " + lines[line - 1].strip()])
                else:
                    out.append("  Source line uncertain.")
            else:
                out.append("  No matching step.")
            if hint := _hint(run):
                out.append("  " + hint)
            for label, values in _rows(run["map"]):
                out.append(f"  {label} · {values}")
        out.append(_reduction(data))
    # Even a row id from a saved map can contain a terminal control sequence.
    return "\n".join("".join(c if c.isprintable() else ascii(c)[1:-1] for c in line) for line in out)


def page(data: Record) -> str:
    """Return a self-contained page. Only the fixed viewer script and stylesheet may run."""
    style = palette(automatic=True) + _STYLE
    key = escape(data["key"])
    title = _TITLES[data["status"]]
    body = _comparison(data) if data["status"] == "different" else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none';
img-src data:; style-src 'sha256-{_hash(style)}'; script-src 'sha256-{_hash(_SCRIPT)}'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {key}</title>{FAVICON}<style>{style}</style></head>
<body><main><header><h1>{title}</h1><code>{key}</code></header>
<p class="reason">{escape(data["reason"])}</p>{body}</main><script>{_SCRIPT}</script></body></html>
"""


def _hash(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def _reduction(data: Record) -> str:
    r = data["reduction"]
    size = f"{r['remaining']} of {r['original']} rows retained · {r['checks']} checks"
    if r["checks"] == 1:
        size = size.removesuffix("s")
    if r.get("minimum"):
        return size + " · Smallest set of row IDs preserving this key and decision."
    return size + (" · No single row can be dropped." if r["minimal"] else " · More rows may be removable.")


def _hint(side: Record) -> str:
    answer = side["occurrence"]
    changes = answer.get("changes", [])
    if side["status"] != "finding" or answer.get("bound") or len(changes) != 1:
        return ""
    change = changes[0]
    target = amount(change["to"], change["unit"], True)
    name = " for " + change["name"] if len(answer.get("readings", [])) > 1 else ""
    return f"A reading of {target}{name} would pass. Only the reading was varied."


def _files(side: Record) -> dict[str, list[str]]:
    return {name: text.split("\n") for name, text in side["sources"].items()}


def _site(event: Record, files: dict[str, list[str]]) -> tuple[str, int, list[str]] | None:
    at = event.get("code") or {}
    lines = files.get(at.get("file", ""))
    line = at.get("line")
    if lines and isinstance(line, int) and 0 < line <= len(lines) and lines[line - 1].strip():
        return at["file"], line, lines
    return None


def _snippet(event: Record | None, files: dict[str, list[str]]) -> str:
    if not event:
        return "<p>No matching step.</p>"
    label = f'<p class="event">{escape(event["label"])}</p>'
    if not (site := _site(event, files)):
        return label + '<p class="muted">Source line uncertain.</p>'
    file, line, lines = site
    out = [label, f'<code class="path">{escape(file)}:{line}</code><pre>']
    for i in range(max(line - 2, 1), min(line + 2, len(lines)) + 1):
        tag = "mark" if i == line else "span"
        text = lines[i - 1]
        # Keep large literals in the full file, not in every step of a loop.
        excerpt = text if len(text) <= 300 else text[:300] + "…"
        out.append(f'<{tag}><b aria-hidden="true">{i}</b><code>{escape(excerpt)}</code></{tag}>')
    return "".join(out) + "</pre>"


def _comparison(data: Record) -> str:
    first, steps = data["first"], data["steps"]
    files = {side: _files(data[side]) for side in _SIDES}
    out = ['<div class="pair">']
    for side in _SIDES:
        run = data[side]
        status = run["status"]
        tone = {"pass": "good", "finding": "bad"}.get(status, "unknown")
        hint = f'<p class="muted">{escape(_hint(run))}</p>' if _hint(run) else ""
        out.append(
            f"<section><h2>{side.title()} <small>v{escape(str(run['version']))}</small>"
            f' <strong class="{tone}">{escape(STATUS[status])}</strong></h2>'
            f"<p>{escape(run['summary'])}</p>{hint}</section>"
        )
    out.append(
        f'</div><nav aria-label="Decisions"><button id="prev" aria-label="Previous step">←</button>'
        f'<select id="position" aria-label="Decision" data-first="{first}">'
    )
    for index, step in enumerate(steps):
        chosen = " selected" if index == first else ""
        name = escape(step["kind"].replace("_", " ").capitalize())
        out.append(f"<option{chosen}>{index + 1} / {len(steps)} · {name}</option>")
    out.append(
        '</select><button id="next" aria-label="Next step">→</button><button id="jump">Deciding step</button>'
        '<small>Use ← and → to step through</small></nav><div aria-live="polite">'
    )
    scales = [_scales(step) for step in steps]
    fallback = scales[data.get("scale") or first] or next((s for s in scales if s), "")
    for i, step in enumerate(steps):
        hidden = "" if i == first else " hidden"
        out.append(f'<div class="step"{hidden}><div class="pair">')
        for side in _SIDES:
            out.append(f"<article><h3>{side.title()}</h3>{_snippet(step[side], files[side])}</article>")
        out.append("</div>" + (scales[i] or fallback) + "</div>")
    out.append(f'</div><footer><h2>Map</h2><p class="muted">{escape(_reduction(data))}</p></footer>')
    drawings = [_drawing(data[side]) for side in _SIDES]
    if drawings[0] == drawings[1]:
        out.append('<div class="shared">' + drawings[0] + "</div>")
    else:
        out.append('<div class="pair">')
        for side, drawing in zip(_SIDES, drawings):
            out.append(f"<section><h3>{side.title()}</h3>{drawing}</section>")
        out.append("</div>")
    out.append('<details><summary>Full source files</summary><div class="pair">')
    for side in _SIDES:
        out.append(f"<section><h3>{side.title()}</h3>")
        for path, text in data[side]["sources"].items():
            out.append(f"<details><summary>{escape(path)}</summary><pre>{escape(text)}</pre></details>")
        out.append("</section>")
    return "".join(out) + "</div></details>"


def _rows(data: Record) -> list[tuple[str, str]]:
    rows = []
    for name, table in data.items():
        if not isinstance(table, list):
            continue
        for row in table:
            if not isinstance(row, dict) or "id" not in row:
                continue
            values = [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in row.items() if k != "id"]
            text = " · ".join(values)
            rows.append((f"{name} {row['id']}", text if len(text) <= 180 else text[:180] + "…"))
    return rows


def _drawing(side: Record) -> str:
    occurrence = side["occurrence"]
    plan = _plan(occurrence) if occurrence.get("things") else "<p>No accepted drawing for this key.</p>"
    rows = json.dumps(side["map"], ensure_ascii=False, indent=2)
    cells = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in _rows(side["map"]))
    return (
        plan + f"<div><dl>{cells}</dl>"
        f"<details><summary>Map rows · JSON</summary><pre>{escape(rows)}</pre></details></div>"
    )


def _scales(step: Record) -> str:
    # Compare like units on a shared axis. Zoom to the two readings and
    # their limits so even a fraction of a millimetre can be seen.
    groups: dict[str, list[Decimal]] = {}
    for side in _SIDES:
        event = step[side] or {}
        if event.get("measured") is None or event.get("limit") is None:
            continue
        values = groups.setdefault(event["unit"], [])
        values.extend(Decimal(str(event[k])) for k in ("measured", "limit", "upper") if event.get(k) is not None)
    if not groups:
        return ""
    out = ['<div class="pair scales">']
    for side in _SIDES:
        event = step[side] or {}
        if event.get("measured") is None or event.get("limit") is None:
            out.append(f"<section>{side.title()} · No paired reading</section>")
            continue
        values = groups[event["unit"]]
        low, high = min(values), max(values)
        if low == high:
            low, high = low - 1, high + 1
        out.append(_gauge(side, event, low, high))
    return "".join(out) + "</div>"


def _gauge(side: str, event: Record, low: Decimal, high: Decimal) -> str:
    def x(key: str) -> str:
        return f"{8 + 384 * (Decimal(str(event[key])) - low) / (high - low):.6f}"

    unit = event["unit"]
    limit = {"value": event["limit"]}
    if event.get("upper") is not None:
        limit["upper"] = {"value": event["upper"]}
    reading = amount(event["measured"], unit, True)
    if bound := event.get("bound"):
        reading += f" ({bound['direction']} bound)"
    rule = condition(event, limit)
    ticks = "".join(f"M{x(k)} 3v24" for k in ("limit", "upper") if event.get(k) is not None)
    return f"""<section><h3>{side.title()}</h3>
<p><b>●</b> {escape(reading)} <span>│ Limit · {escape(rule)}</span></p>
<svg viewBox="0 0 400 30" aria-hidden="true"><path d="M8 15H392"/>
<path class="tick" d="{ticks}"/><circle cx="{x("measured")}" cy="15" r="5"/></svg>
<small><span>{escape(str(low))}</span><span>{escape(str(high))}</span></small></section>"""


_SCRIPT = """
const position = document.querySelector('#position');
if (position) {
  const steps = document.querySelectorAll('.step');
  const prev = document.querySelector('#prev'), next = document.querySelector('#next');
  const jump = document.querySelector('#jump'), first = Number(position.dataset.first);
  function show(n) {
    if (n < 0 || n >= steps.length) return;
    position.selectedIndex = n;
    steps.forEach((s, i) => s.hidden = i !== n);
    prev.disabled = n === 0;
    next.disabled = n === steps.length - 1;
    jump.disabled = n === first;
  }
  position.onchange = () => show(position.selectedIndex);
  prev.onclick = () => show(position.selectedIndex - 1);
  next.onclick = () => show(position.selectedIndex + 1);
  jump.onclick = () => show(first);
  document.addEventListener('keydown', e => {
    if (e.metaKey || e.altKey || e.ctrlKey || e.shiftKey || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    e.preventDefault();
    show(position.selectedIndex + (e.key === 'ArrowLeft' ? -1 : 1));
  });
  show(first);
}
"""

_STYLE = """
*{box-sizing:border-box}
body{margin:auto;max-width:1160px;padding:0 4vw 4rem;background:var(--paper);color:var(--ink);overflow-wrap:anywhere}
header,nav,footer,h2{display:flex;align-items:center;gap:.75rem;flex-wrap:wrap}
header{padding:1.5rem 0 1rem;border-bottom:1px solid var(--line)}
h1,h2,h3,p,pre,figure{margin:0}
h1,h2{font-size:1.2rem;letter-spacing:-.02em;font-weight:600}
h3,small,.muted,figcaption{color:var(--sub);font-size:.93rem;font-weight:400}
pre,code{font:13px/1.55 var(--mono)}
header code{margin-left:auto;font-size:1rem}
.reason{font-size:clamp(1.22rem,2.2vw,1.75rem);letter-spacing:-.025em;line-height:1.32;
  margin:1.5rem 0;max-width:52em;font-weight:550}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.6rem}
section,article{min-width:0}
h2{gap:.45rem}
h2 small{letter-spacing:0}
h2 strong{font-weight:600;border-left:1px solid var(--line);padding-left:.65rem;margin-left:.3rem}
h2+p{margin-top:.35rem}
p+p{margin-top:.25rem}
.good{color:var(--pick)}.bad{color:var(--error)}.unknown{color:var(--warning)}
nav{margin:1.45rem 0 .9rem;border-top:1px solid var(--line);padding-top:1rem;gap:.4rem}
button,select{background:var(--paper);color:var(--ink);border:1px solid var(--edge);font:inherit;
  font-weight:500;padding:.4rem .7rem;min-height:2.65rem;cursor:pointer;border-radius:.35rem}
select{min-width:0;max-width:48%}
#prev,#next{font-size:1.3rem;padding:.2rem .7rem}
button:disabled{cursor:default;color:var(--sub);border-color:var(--line)}
button:hover:enabled,select:hover{background:var(--faint)}
:focus-visible{outline:2px solid var(--pick);outline-offset:2px}
#jump{color:var(--pick);margin-left:.35rem}
#jump:disabled{background:var(--tint);border:1px solid transparent}
nav small{margin-left:auto}
.step h3{display:none}
article{display:grid;grid-template-rows:subgrid;grid-row:span 3;row-gap:0}
.event{font-size:1.05rem;font-weight:550;padding-bottom:.65rem}
.path{display:block;color:var(--sub);padding-bottom:.35rem}
pre{tab-size:4;white-space:pre-wrap;background:var(--faint)}
article pre{padding:.5rem 0}
pre>span,mark{display:flex;align-items:baseline;min-height:1.55em;padding:.08rem .7rem .08rem 0;
  border-left:3px solid transparent}
pre b{flex:none;width:3.2em;color:var(--sub);padding-right:.9em;text-align:right;font-weight:400;user-select:none}
mark{color:var(--ink);background:var(--tint);border-color:var(--pick)}
mark b{color:var(--pick);font-weight:700}
.scales{margin-top:1rem}
.scales p{font-size:1rem;font-weight:600}
.scales b{color:var(--pick)}
.scales p span{color:var(--sub);font-weight:400}
svg{display:block;width:100%;stroke-linejoin:round;stroke-linecap:round;fill:none}
.scales svg{stroke:var(--edge);stroke-width:1.5}
.tick{stroke:var(--ink);stroke-width:2}
.scales circle{fill:var(--pick);stroke:var(--paper);stroke-width:1}
.scales small{display:flex;justify-content:space-between;font:12px var(--mono)}
footer{margin:1.4rem 0 1rem;border-top:1px solid var(--line);padding-top:1rem}
footer p{margin:0}
.shared{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.6rem;align-items:start}
.shared details{margin:0}
dl{margin:.45rem 0 0}
dt{font-weight:600}
dd{margin:.25rem 0 1rem;color:var(--sub);font:13px/1.5 var(--mono)}
figure+p,figcaption,figure small{display:block;margin-top:.4rem}
.plan{max-width:440px;margin:.45rem auto 0;background:var(--faint);stroke-width:2.5}
.plan text{font:600 14px var(--mono);fill:var(--ink);stroke:var(--faint);stroke-width:5;
  paint-order:stroke;text-anchor:middle}
.subject,.against,.north{stroke:var(--ink)}
path.area{fill:var(--edge);fill-rule:evenodd;fill-opacity:.24}
.coverage{stroke:var(--edge);fill:var(--tint);fill-opacity:.8;stroke-width:2}
circle.search,.route{stroke:var(--warning);stroke-dasharray:6 5;fill:none}
.distance,.pin{stroke:var(--pick);stroke-width:3}
.distance{stroke-dasharray:6 5}
.plan circle.contact{fill:var(--pick);stroke:var(--paper);stroke-width:2}
.plan circle{fill:var(--paper)}.north{stroke-width:1.7}
details{margin-top:1rem;border-top:1px solid var(--line)}
details pre{padding:1rem;max-height:36rem;overflow:auto}
summary{cursor:pointer;padding:.85rem 0;font-weight:550}
@media(max-width:730px){
  .pair,.shared{display:block}
  .step h3{display:block}
  article,section+section,.shared details{margin-top:1rem}
  nav{position:sticky;top:0;z-index:1;background:var(--paper);padding:.5rem 0;margin-bottom:0}
  nav small{display:none}
  button,select{font-size:.92rem;padding:.2rem .4rem;min-height:3rem}
  #jump{margin-left:auto}
  select{max-width:calc(100% - 15rem)}
  .reason{margin:1rem 0}
  .plan{margin-left:0}
  article{display:block}
}
@media(max-width:410px){
  #prev,#next{padding:.2rem .45rem}
  #jump{max-width:5.5rem;line-height:1.15}
  nav{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;gap:.22rem}
  #jump{margin:0}
  select{max-width:none;width:100%;padding:.2rem .1rem}
}
@media print{
  nav{display:none}
  figure,article,section{break-inside:avoid}
  mark{border:1px solid}
}
"""
