"""Compare the park reports without compiling rules or starting a subprocess."""

from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import command, shadow
from loxodrome.rules.shadow.compare import compare

KEY = "post.near/B/P"
POST = dict(
    key=KEY,
    rule="post.near",
    version=1,
    subjects=["B", "P"],
    measured=1493,
    unit="mm",
    limit=dict(name="max_gap_mm", value=500),
    severity="error",
)
GAP = dict(key=KEY, rule="post.near", subjects=["B", "P"], reason="missing_value", about="age_group")


def test_repeated_links_need_just_as_many_passes() -> None:
    before = dict(findings=[POST, POST])
    [row] = compare(before, dict(passed=[KEY, KEY]))["changes"]
    assert row["change"] == "gone" and row["active"][0]["count"] == 2
    for after in ({}, dict(passed=[KEY]), dict(passed=[KEY, KEY, KEY]), dict(tried=dict(passed=[KEY, KEY]))):
        result = compare(before, after)
        assert result["incomplete"] and result["changes"][0]["change"] == "review"


def test_compare_observations_as_a_multiset() -> None:
    other = dict(POST, measured=995)
    before = dict(findings=[POST, other])
    [row] = compare(before, dict(findings=[other, dict(POST, version=2)]))["changes"]
    assert row["change"] == "same"
    [row] = compare(before, dict(findings=[POST, POST]))["changes"]
    assert row["change"] == "review"
    [row] = compare(dict(findings=[POST, POST]), dict(findings=[other, other]))["changes"]
    assert row["change"] == "changed" and row["candidate"][0]["measured"] == 995
    assert row["candidate"][0]["count"] == 2


def test_literal_decisions_and_escaped_keys() -> None:
    decision = dict(key="chute.survey/C%2F", rule="chute.survey", reason="survey missing", no_place=True, at=None)
    before = dict(findings=[decision], passed=["chute.survey/C/"])
    after = dict(findings=[dict(decision, reason="survey overdue"), dict(decision, key="chute.survey/C/")])
    changes = compare(before, after)["changes"]
    assert [(row["key"], row["change"]) for row in changes] == [
        ("chute.survey/C%2F", "changed"),
        ("chute.survey/C/", "new"),
    ]
    assert changes[0]["candidate"][0]["reason"] == "survey overdue"


def test_no_verdict_never_proves_a_pass() -> None:
    before = dict(findings=[POST])
    cases: dict[str, dict[str, Any]] = {
        "gap": dict(gaps=[GAP]),
        "stopped": dict(stopped=[dict(rule="post.near", why="budget")]),
        "skipped": dict(skipped=[dict(GAP, reason="not due")]),
    }
    for change, after in cases.items():
        result = compare(before, after)
        assert result["incomplete"] and result["changes"][0]["change"] == change
    for evidence in (
        dict(gaps=[GAP]),
        dict(missing_tables={"post": ["post.near"]}),
        dict(unmeasured=["post.near"]),
        dict(tried=dict(not_in_data={"age_group": 2})),
        dict(tried=dict(stopped=[dict(rule=None, why="build")])),
    ):
        assert compare(evidence, evidence)["incomplete"]
    assert compare(dict(passed=[KEY]), dict(gaps=[GAP]))["changes"][0]["change"] == "gap"


def test_refusal_does_not_turn_one_side_into_new_findings() -> None:
    result = compare(dict(problems=[dict(fatal=True)]), dict(findings=[POST]))
    assert result["incomplete"] and not result["changes"]


def test_active_exit_and_one_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "park.json"
    seen: list[bytes] = []

    def judge(folder: Path, snapshot: Path, digest: str) -> dict[str, Any]:
        seen.append(snapshot.read_bytes())
        source.write_bytes(b"changed")
        if folder == Path("park"):
            return dict(cli=dict(exit=0, problems=[]), findings=[], gaps=[], stopped=[], passed=[KEY])
        return dict(
            cli=dict(exit=1, problems=[]),
            findings=[POST],
            gaps=[GAP],
            stopped=[dict(rule="post.clear", why="budget")],
            missing_tables=dict(net=["post.near"]),
        )

    monkeypatch.setattr(shadow, "_judge", judge)
    source.write_bytes(b"survey")
    assert command.run(["shadow", "park", "candidate", "--map", str(source)], "text", "--text") == 0
    text = capsys.readouterr().out
    assert seen == [b"survey", b"survey"]
    for evidence in (
        "Comparison incomplete",
        "candidate stopped post.clear",
        "missing_tables",
        "net",
        KEY,
        "missing_value",
        "1493 mm",
    ):
        assert evidence in text


def test_offline_comparison_escapes_the_evidence_and_prints_coverage() -> None:
    from loxodrome.rules.shadow.page import page

    key = "post.near/<script>/P"
    report = dict(
        cli=dict(exit=4),
        findings=[dict(POST, key=key)],
        gaps=[],
        stopped=[],
        builds={"post.near": dict(version=1, module="123abc")},
    )
    candidate = dict(report, findings=[], gaps=[dict(GAP, key=key)], missing_tables={"net": ["post.near"]})
    result = dict(compare(report, candidate), active=report, candidate=candidate, map_digest="abc123")
    html = page(result, "park & path", 4)
    assert "Content-Security-Policy" in html and "<script" not in html
    for text in (
        "&lt;script&gt;",
        "park &amp; path",
        "1493 mm",
        "missing_value",
        "missing_tables",
        "123abc",
        "Comparison incomplete",
    ):
        assert text in html


def test_offline_output_cannot_replace_the_map(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "park.json"
    source.write_text("{}")
    args = ["shadow", "park", "candidate", "--map", str(source), "--html", str(source)]
    assert command.run(args, "text", "--text") == 2
    assert "separate" in capsys.readouterr().err and source.read_text() == "{}"


def test_a_stop_covers_the_whole_key_even_with_different_readings() -> None:
    before = dict(findings=[POST, dict(POST, measured=995)])
    stop = dict(rule="post.near", why="budget")
    [row] = compare(before, dict(stopped=[stop]))["changes"]
    assert row["change"] == "stopped"
    assert row["candidate"] == [dict(stop, state="stopped")]


def test_changed_evidence_is_visible_when_readings_match() -> None:
    from loxodrome.rules.shadow.display import lines

    active = dict(cli=dict(exit=4), findings=[POST], gaps=[], stopped=[])
    candidate = dict(active, findings=[dict(POST, severity="warning")])
    result = dict(compare(active, candidate), active=active, candidate=candidate, map_digest="abc")
    text = "\n".join(lines(result, 4))
    assert "changed" in text and "warning" in text and "error" in text


def test_offline_output_cannot_replace_candidate_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "park.json"
    source.write_text("{}")
    settings = tmp_path / "candidate/rules/post_near.toml"
    settings.parent.mkdir(parents=True)
    settings.write_text("max_gap_mm = 500")
    monkeypatch.chdir(tmp_path)
    empty = dict(cli=dict(exit=0, problems=[]), builds={}, findings=[], stopped=[], gaps=[])
    monkeypatch.setattr(shadow, "_judge", lambda *args: empty)
    args = ["shadow", "park", "candidate", "--map", str(source), "--html", str(settings)]
    assert command.run(args, "text", "--text") == 2
    assert "separate" in capsys.readouterr().err and settings.read_text() == "max_gap_mm = 500"
