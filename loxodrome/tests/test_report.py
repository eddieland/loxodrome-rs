"""Exercise the installed command, including the CSS and scripts in the wheel."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import sys
import zlib
from collections import Counter
from html import unescape
from pathlib import Path
from typing import Any

import pytest

from loxodrome.rules import brand
from loxodrome.rules.report import page
from loxodrome.rules.report.data import KEEP, snapshot

HOSTILE = '</template></script><svg/onload=alert(1)>&"#/@%'
SCHEMA = """
crs = "OGC:CRS84"
name = "hydrophones"
version = 3
[kind.Station]
about = "A listening station moored to the seabed."
[kind.Station.anchor]
holds = "point"
required = true
about = "The surveyed position of the mooring."
[kind.Station.channels]
holds = "whole number"
about = "Number of live microphone channels."
"""
RULE = '''from loxodrome.rules import Above, Example, Measured, draw, fails, rule
from kinds import Station

@rule("station.signal", version=1, limit=Above("channels"))
def signal(station: Station) -> Measured:
    """A station needs two live channels."""
    return Measured(station.channels)

EXAMPLES = [
    Example("Stereo", [draw(Station, "A", [(0, 0)], channels=2)]),
    Example("Mono", [draw(Station, "B", [(0, 0)], channels=1)], fails("B", 1, at=(0, 0))),
]
'''


def survey(folder: Path) -> None:
    (folder / "rules").mkdir()
    (folder / "schema.toml").write_text(SCHEMA)
    (folder / "rules/signal.py").write_text(RULE)
    (folder / "rules/signal.toml").write_text('severity = "warning"\nchannels = 1\nwhy = "Triangulation"\n')
    rows = [
        {"id": HOSTILE, "anchor": [179999999000, 89999900000], "channels": 1},
        {"id": "__proto__", "anchor": [-179999999000, 89999900000], "channels": 2},
        {"id": "Unknown", "anchor": [170000000000, 89999900000]},
        {"id": "Rejected", "anchor": [0]},
    ]
    (folder / "map.json").write_text(json.dumps({"crs": "OGC:CRS84", "station": rows}))


def command(folder: Path, status: int, *args: str) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=folder, capture_output=True, text=True
    )
    assert proc.returncode == status, proc.stderr
    assert "Traceback" not in proc.stderr
    return proc


def read(raw: bytes) -> dict[str, Any]:
    html = raw.decode()
    [(packed, payload)] = re.findall(r'<template id="snapshot" data-packed="(.)">(.*?)</template>', html, re.S)
    data = json.loads(zlib.decompress(base64.b64decode(payload)) if int(packed) else unescape(payload))
    assert isinstance(data, dict)
    return data


def test_title_mark_and_favicon() -> None:
    approved = Path(__file__).resolve().parents[2] / "docs/brand"
    source = Path(brand.__file__).with_name("icon.svg").read_bytes()
    assert source == (approved / "icon.svg").read_bytes()
    assert source.replace(b'fill="none"', b'fill="#f7f1e6"') == (approved / "icon-dark.svg").read_bytes()
    [encoded] = re.findall(r'href="data:image/svg[+]xml;base64,([^"]+)"', brand.FAVICON)
    tab = base64.b64decode(encoded, validate=True)
    assert b"<rect " in tab and b'fill="#f7f1e6"' in tab
    paths = re.findall(rb"<path [^>]+>", source)
    assert len(paths) == 3
    for svg in (brand.TITLE_MARK_SVG.encode(), tab):
        assert re.findall(rb"<path [^>]+>", svg) == paths


def test_saved_survey(tmp_path: Path) -> None:
    survey(tmp_path)
    report = tmp_path / "report.html"
    args = ["--map", "map.json", "--record-passes"]
    saved = command(tmp_path, 4, "judge", "--json", *args).stdout
    (tmp_path / "run.json").write_text(saved)
    # Like judge, prefer the Python source even if a stale module sits beside it.
    (tmp_path / "rules/signal.wasm").write_bytes(b"old build")
    command(tmp_path, 4, "report", *args)
    original = report.read_bytes()
    command(tmp_path, 4, "report", "--report", "run.json")
    assert report.read_bytes() == original
    data = read(original)
    assert data["time"] == ""
    assert data["schema"]["name"] == "hydrophones"
    assert data["things"][HOSTILE]["points"] == [[179999999000, 89999900000]]
    assert data["things"]["__proto__"]["shape"] == "point"
    assert "Rejected" not in data["things"]
    assert data["fields"]["station"]["channels"] == "Number of live microphone channels."
    signal = data["rules"]["station.signal"]
    assert signal["text"] == "A station needs two live channels."
    assert signal["sense"] == {"channels": -1}
    run = data["run"]
    assert run["builds"] == json.loads(saved)["builds"]
    assert run["passed"] == ["station.signal/__proto__"]
    assert any(f.get("rejected") and f["row"] == 4 for f in run["findings"])
    assert any(f.get("limit") and f["limit"]["break_at"] for f in run["findings"])
    assert any(g["about"] == "channels" for g in run["gaps"])
    # A different position can have exactly the same verdicts and keys.
    rows = tmp_path / "map.json"
    rows.write_text(rows.read_text().replace("-179999999000", "-179999999001"))
    error = command(tmp_path, 2, "report", "--report", "run.json")
    assert "different map" in error.stderr
    survey_data = json.loads(saved)
    rows.write_text(rows.read_text().replace("-179999999001", "-179999999000"))
    survey_data["builds"]["station.signal"]["module"] = "0000000000000000"
    (tmp_path / "run.json").write_text(json.dumps(survey_data))
    error = command(tmp_path, 2, "report", "--report", "run.json")
    assert "different rule builds" in error.stderr
    assert report.read_bytes() == original


def test_detached_file(tmp_path: Path) -> None:
    survey(tmp_path)
    (tmp_path / "local.toml").write_text('["station.signal"]\nseverity = "info"\nwhy = "Advisory"\n')
    args = ["report", "--time", HOSTILE, "--profile", "local.toml", "--map", "map.json", "--out", "out.html"]
    command(tmp_path, 4, *args)
    out = tmp_path / "out.html"
    html = out.read_bytes()
    command(tmp_path, 4, *args)
    assert html == out.read_bytes()
    data = read(html)
    assert data["time"] == HOSTILE
    assert data["run"]["counts"]["findings"]["station.signal"] == {"info": 1}
    assert "passed" not in data["run"]
    assert b"default-src 'none'" in html
    assert html.count(b"'sha256-") == 2
    for tag in (b"style", b"script"):
        assert html.count(b"<" + tag) == 1
        [content] = re.findall(b"<" + tag + b">(.*?)</" + tag + b">", html, re.S)
        expected = base64.b64encode(hashlib.sha256(content).digest())
        assert tag + b"-src 'sha256-" + expected + b"'" in html
    assert b"img-src data:;" in html
    assert html.count(brand.FAVICON.encode()) == html.count(brand.TITLE_MARK_SVG.encode()) == 1
    html = html.replace(brand.FAVICON.encode(), b"").replace(brand.TITLE_MARK_SVG.encode(), b"")
    assert b"#ee3b20" not in html.lower()
    for token in (b"<img", b" src=", b" href=", b"url(", b"fetch(", b"localStorage", b"sessionStorage", b"eval("):
        assert token not in html
    assert b"&lt;/template&gt;" in html


def test_refusal_and_incomplete_coverage(tmp_path: Path) -> None:
    survey(tmp_path)
    rows = tmp_path / "map.json"
    out = tmp_path / "report.html"
    rows.write_text('{"crs":"wrong"}')
    command(tmp_path, 3, "report", "--map", "map.json")
    run = read(out.read_bytes())["run"]
    assert run["problems"][0]["fatal"] and not run["findings"]
    rows.write_text('{"crs":"OGC:CRS84"}')
    command(tmp_path, 0, "report", "--map", "map.json")
    assert read(out.read_bytes())["run"]["missing_tables"] == {"station": ["station.signal"]}
    (tmp_path / "rules/stopped.wasm").write_bytes(b"not a module")
    rows.write_text('{"crs":"OGC:CRS84","station":[{"id":"A","anchor":[0,0]}]}')
    command(tmp_path, 1, "report", "--map", "map.json")
    run = read(out.read_bytes())["run"]
    assert run["stopped"][0]["why"]
    assert run["gaps"][0]["reason"] == "missing_value"


@pytest.mark.parametrize("n", [3, 800, 100_000])
def test_full_counts_and_even_sample(n: int) -> None:
    def result(i: int) -> dict[str, Any]:
        rule = "last" if i == n - 1 else "common" if i < n * 0.8 else "other"
        return dict(rule=rule, key=f"{rule}/{i}", subjects=[str(i)], severity="warning" if i else "error")

    blank: dict[str, Any] = dict(stopped=[], gaps=[], not_in_data={}, findings=[])
    trial = dict(
        blank,
        not_in_data={"lead.length": 2},
        findings=[result(0)],
        passed=["r/A%23B"],
        stopped=[{"rule": "r2", "why": "stopped"}],
    )
    run: dict[str, Any] = dict(blank, findings=[result(i) for i in range(n)], tried=trial)
    schema = dict(name="acoustic", kinds=[], digest="1234", version=1)
    data = snapshot(run, schema, {}, {})
    raw = page(dict(data, name="Array"))
    assert len(raw) < 5_000_000
    said = read(raw)["run"]
    assert said["omitted"] == max(0, n - KEEP - 1)
    assert said["tried"]["not_in_data"] == {"lead.length": 2}
    assert said["tried"]["passed"] == ["r/A%23B"]
    assert said["tried"]["stopped"] == trial["stopped"]
    assert said["tried"]["findings"] == [result(0)]
    found = said["findings"]
    assert found[0] == result(0) and found[-1] == result(n - 1)
    if n < KEEP:
        assert found == run["findings"]
    else:
        assert said["counts"]["findings"]["common"] == {"warning": 79_999, "error": 1}
        counts = Counter(f["rule"] for f in found[1:])
        assert abs(counts["common"] - counts["other"]) <= 1
        for f in run["findings"]:
            f["severity"] = "error"
        raw = page(dict(snapshot(run, schema, {}, {}), name="Array"))
        assert len(raw) < 5_000_000
        assert b'data-packed="1"' in raw
        kept = read(raw)["run"]
        assert len(kept["findings"]) == n and kept["omitted"] == 0


def test_draw_only_the_evidence_and_anonymous_context(monkeypatch: pytest.MonkeyPatch) -> None:
    def kind(name: str, field: str, shape: str) -> dict[str, Any]:
        prop = dict(name=field, type=shape, link=False, about="A surveyed shape.")
        return {"name": name, "is": [], "about": name, "properties": [prop]}

    kinds = [
        kind("station", "anchor", "point"),
        kind("cable", "route", "line_maybe_z"),
        {"name": "lead", "is": ["cable"], "about": "A lead.", "properties": []},
        kind("zone", "boundary", "polygon"),
    ]
    schema = dict(name="sound", version=3, digest="1234", kinds=kinds)
    a, b, c = [179999999000, 89999900000], [-179999999000, 89999900000], [-179999999000, 89999910000]
    rows = {
        "station": [
            {"id": "A", "anchor": a, "owner": "private"},
            {"id": "neighbour", "anchor": b},
            {"id": "distant", "anchor": [0, 0]},
        ],
        "lead": [{"id": "L", "route": [[*a, 25], [*b, None]]}],
        "zone": [{"id": "Z", "boundary": {"shell": [a, b, c]}}],
    }
    blank: dict[str, Any] = dict(stopped=[], gaps=[], not_in_data={}, findings=[])
    live = dict(rule="schema.required", kind="station", row=1, severity="error", subjects=["A"])
    gap = dict(rule="signal", subjects=["A"], cause="schema.required/A@channels")
    trial = dict(blank, findings=[dict(rule="length", severity="info", subjects=["L"], shown={"end": b})])
    run = dict(blank, findings=[live], gaps=[gap], tried=trial, passed=["survey/Z"])
    data = snapshot(run, schema, rows, {})
    assert not data["run"]["findings"][0]["rejected"]
    assert data["things"]["A"]["points"] == [a]
    assert data["things"]["L"]["points"] == [a, b]
    assert data["things"]["Z"]["points"] == [a, b, c]
    assert data["context"] == [{"shape": "point", "points": [b]}]
    assert "private" not in json.dumps(data)
    monkeypatch.setattr("loxodrome.rules.report.data.VERTICES", 3)
    limited = snapshot(run, schema, rows, {})
    assert limited["omittedDrawings"] == 1
    assert limited["things"]["Z"] == {"kind": "zone", "row": 1}
    assert limited["run"] == data["run"]
    route = [{"lon_ndeg": x, "lat_ndeg": y} for x, y in [a, b, c, a]]
    made = dict(rule="lead.path", key="lead.path/W", subjects=["W"], severity="error", constructed=route)
    run["findings"] = [made]
    run["gaps"] = [dict(gap, constructed=route, shown={"middle": route[1]})]
    limited = snapshot(run, schema, rows, {})
    assert "constructed" not in limited["run"]["gaps"][0]
    assert limited["run"]["gaps"][0]["shown"] == {"middle": route[1]}
    assert "constructed" not in limited["run"]["findings"][0] and made["constructed"] == route
    monkeypatch.setattr("loxodrome.rules.report.data.VERTICES", 20)
    kept = snapshot(run, schema, rows, {})
    assert kept["run"]["findings"][0]["constructed"] == route and kept["context"]
    assert kept["run"]["gaps"][0]["constructed"] == route
