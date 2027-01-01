"""One printable comparison. Disclosure widgets work without scripts or a connection."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from loxodrome.rules.brand import FAVICON, TITLE_MARK_SVG, palette
from loxodrome.rules.report import _hash

from .compare import Record
from .display import WORDS, labels, notices


def page(result: Record, name: str, status: int) -> str:
    """Use the same observations, and coverage warnings as the terminal."""
    style = palette(automatic=True) + Path(__file__).with_name("page.css").read_text(encoding="utf-8")
    title = escape(name)
    body = [
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none';
img-src data:; style-src {_hash(style)}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Shadow</title>{FAVICON}<style>{style}</style></head>
<body><main><header><h1>{TITLE_MARK_SVG}Shadow · {title}</h1>
<code>{escape(result["map_digest"])}</code><strong>Shadow exit {status}</strong></header>
<p>Only the active judgement counts. Both folders read the same map.
Each side runs its own package, and takes all other imports from the environment as judge does, even a file that lies
beside the other folder.</p>"""
    ]
    if result["incomplete"]:
        body.append('<p class="warning"><b>Comparison incomplete.</b> Check coverage and unresolved keys below.</p>')
    body.append('<div class="sides">')
    for role in ("active", "candidate"):
        report = result[role]
        body.append(f"<section><h2>{role.title()} <small>Judge exit {report['cli']['exit']}</small></h2>")
        counts = " · ".join(f"{field.title()} {len(report[field])}" for field in ("findings", "gaps", "stopped"))
        body.append(f"<p>{counts}</p>")
        for line in notices(role, report):
            body.append(f'<p class="issue">{escape(line)}</p>')
        body.append("</section>")
    body.append("</div>")
    if result["changes"]:
        body.append("""<div class="head">
        <span>Comparison key</span><span>Change</span><span>Active</span><span>Candidate</span></div>""")
        body.extend(_row(row) for row in result["changes"])
    else:
        body.append("<p>No keyed comparisons to list. Matching passes are omitted.</p>")
    body.append(f"<h2>What the words say</h2><pre>{escape(WORDS)}</pre>")
    body.append('<h2>Rule builds</h2><div class="sides">')
    for role in ("active", "candidate"):
        body.append(f"<section><h3>{role.title()}</h3>")
        for rule, build in sorted(result[role]["builds"].items()):
            body.append(f"<p><code>{escape(rule)}</code> · v{build['version']} · {escape(build['module'])}</p>")
        body.append("</section>")
    return "".join(body) + "</div></main></body></html>\n"


def _row(row: Record) -> str:
    change = escape(row["change"])
    trial = "Trial · " if row["trial"] else ""
    cells = ""
    evidence = ""
    for role, label in zip(("active", "candidate"), labels(row), strict=True):
        cells += f'<span data-role="{role.title()}">{escape(label)}</span>'
        raw = json.dumps(row[role], ensure_ascii=False, indent=2)
        evidence += f"<section><h3>{role.title()}</h3><pre>{escape(raw)}</pre></section>"
    return f"""<details><summary><code>{trial}{escape(row["key"])}</code>
    <b class="{change}">{change}</b>{cells}</summary><div class="sides">{evidence}</div></details>"""
