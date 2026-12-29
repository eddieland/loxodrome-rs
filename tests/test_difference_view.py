"""Both presentations retain precision, source identity and missing evidence."""

import base64
import hashlib
import re
from typing import Any

from loxodrome.rules.difference.view import page, terminal


def pair() -> dict[str, Any]:
    row = {"id": "P", "geometry": [0, 0]}
    thing = {"id": "P", "kind": "post", "shape": "point", "points": [{"xy_um": [0, 0]}]}
    reading = {"label": "1234 mm · rounded", "measured": 1234, "limit": 1234, "sense": "at_most", "unit": "mm"}
    answer = {"things": [thing], "reads": []}
    common = {"occurrence": answer, "version": 2, "map": {"crs": "OGC:CRS84", "post": [row]}}
    return {
        "format": 1,
        "status": "different",
        "key": "post.tether/P",
        "reason": "The rule compared the full distance.",
        "first": 1,
        "steps": [
            {"kind": "read", "before": None, "after": {"label": "distance", "code": None}},
            {
                "kind": "comparison",
                "before": dict(reading, code={"file": "one.py", "line": 1}),
                "after": dict(reading, measured=1234.2, label="1234.2 mm · exact", code={"file": "two.py", "line": 2}),
            },
        ],
        "before": dict(common, status="pass", summary="At the limit.", sources={"one.py": "first()\n"}),
        "after": dict(
            common,
            status="finding",
            summary="Above the limit.",
            sources={"two.py": "# second\nsecond()\n"},
            occurrence=dict(answer, changes=[{"name": "tether", "to": 1234, "unit": "mm"}]),
        ),
        "reduction": {"original": 4, "remaining": 1, "minimal": True, "checks": 5},
    }


def test_two_lines_and_a_fraction_of_a_millimetre() -> None:
    data = pair()
    html = page(data)
    for surface in (html, terminal(data)):
        for clue in (
            "one.py:1",
            "two.py:2",
            "first()",
            "second()",
            "1234.2 mm",
            "1 of 4 rows",
            "Only the reading was varied.",
            "post P",
        ):
            assert clue in surface
    assert "<option selected>2 / 2 · Comparison</option>" in html
    assert '<mark><b aria-hidden="true">2</b><code>second()</code>' in html
    assert html.count('class="plan"') == 1
    assert 'class="tick" d="M8.000000 3v24"' in html
    assert '<circle cx="392.000000" cy="15"' in html
    assert "ArrowLeft" in html and "ArrowRight" in html
    data["after"]["occurrence"]["bound"] = {"direction": "lower"}
    data["after"]["map"] = {"crs": "OGC:CRS84", "post": [dict(id="P", geometry=[1, 0])]}
    assert page(data).count('class="plan"') == 2
    assert "would pass" not in terminal(data)


def test_no_guess_at_a_missing_line_or_result() -> None:
    data = pair()
    data["steps"][1]["after"]["code"]["line"] = 10
    for surface in (page(data), terminal(data)):
        assert "Source line uncertain" in surface and "two.py:10" not in surface
    for status in ("same", "cannot tell"):
        missing = {"status": status, "reason": "No comparison.", "key": "post.tether/P"}
        assert "No comparison." in page(missing) and "No comparison." in terminal(missing)
        assert "<mark>" not in page(missing)


def test_saved_text_cannot_run_as_code() -> None:
    data = pair()
    attack = '</code></pre><script>bad()</script><img src="elsewhere">'
    data["key"] = "\x1b[2J" + attack
    data["before"]["sources"]["one.py"] = attack
    data["after"]["map"]["post"][0]["id"] = attack
    data["steps"][1]["before"]["label"] = attack
    html = page(data)
    assert "\x1b" not in terminal(data)
    assert attack not in html and "&lt;script&gt;bad()" in html
    assert html.count("<script>") == 1 and "default-src 'none'" in html
    for tag in ("script", "style"):
        [contents] = re.findall(f"<{tag}>(.*?)</{tag}>", html, flags=re.S)
        digest = base64.b64encode(hashlib.sha256(contents.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in html
