"""A reviewed allowance cannot hide another observation of the same park key."""

from pathlib import Path

import pytest
from loxodrome.rules.accepted import load, review
from loxodrome.rules.errors import SchemaError

from tests.test_shadow import KEY, POST

POSTS = """[[accepted]]
key = "post.near/B/P"
limit = { name = "max_gap_mm", value = 500, unit = "mm" }
reading = 1493
count = 2
"""


def test_use_each_allowance_once_without_changing_the_report(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    file.write_text(POSTS)
    entries = load(file)
    worse, better = dict(POST, measured=1494), dict(POST, measured=995)
    for readings in ([better, worse, POST, POST], [POST, POST, worse, better]):
        report = dict(findings=readings)
        result = review(report, entries)
        assert result["accepted"] == [POST, POST]
        assert better in result["outstanding"] and worse in result["outstanding"]
        assert len(result["outstanding"]) == 2 and len(report["findings"]) == 4
    assert review(dict(findings=[better]), entries)["accepted"] == [better]
    assert file.read_text() == POSTS


def test_a_lower_reading_can_be_worse(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    file.write_text(
        POSTS.replace("post.near/B/P", "post.room/P@B").replace("max_gap", "min_room").replace("500", "1500")
    )
    post = dict(POST, key="post.room/P@B", rule="post.room", limit=dict(name="min_room_mm", value=1500))
    worse = dict(post, measured=1492.99)
    result = review(dict(findings=[post, worse]), load(file))
    assert result["accepted"] == [post] and result["outstanding"] == [worse]


def test_match_the_whole_limit_and_exact_keys(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    file.write_text(POSTS)
    other = [
        dict(POST, key="post.near/B@P"),
        dict(POST, unit="m"),
        dict(POST, bound="lower"),
        dict(POST, limit=dict(name="max_gap_mm", value=501)),
        dict(POST, limit=dict(name="max_gap_mm", value=500, where={"age_group": "toddlers"})),
        dict(POST, limit=dict(name="max_gap_mm", value=500, certain=False)),
        dict(POST, limit=dict(name="max_height_mm", value=500)),
        dict(key=KEY, reason="survey missing"),
        dict(key="schema.invalid_choice/B@age_group", found="big"),
    ]
    assert review(dict(findings=other), load(file))["outstanding"] == other


@pytest.mark.parametrize(
    "bad",
    [
        "",
        POSTS * 2,
        POSTS + "extra=2",
        POSTS.replace("1493", "nan"),
        POSTS.replace("1493", "true"),
        POSTS.replace("count = 2", "count = 0"),
        POSTS.replace("count = 2", "count = true"),
        POSTS.replace("value = 500", "value = 500, wrong = 1"),
    ],
)
def test_bad_acceptance_is_a_setup_error(tmp_path: Path, bad: str) -> None:
    file = tmp_path / "park.toml"
    file.write_text(bad)
    with pytest.raises(SchemaError, match="park.toml"):
        load(file)


def test_an_accepted_decision_needs_the_same_reason(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    file.write_text("""[[accepted]]
key = "chute.survey/C"
limit = "decision"
reading = "survey missing"
count = 1
""")
    original = dict(key="chute.survey/C", reason="survey missing", no_place=True)
    new = dict(original, reason="survey overdue")
    result = review(dict(findings=[new, original]), load(file))
    assert result["accepted"] == [original] and result["outstanding"] == [new]


def test_one_loose_allowance_does_not_hide_two_regressions(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    single = POSTS.replace("count = 2", "count = 1")
    file.write_text(single + single.replace("1493", "995"))
    worse = dict(POST, measured=1000)
    result = review(dict(findings=[worse, POST]), load(file))
    assert result["outstanding"] == [worse]
    assert result["unused"][0]["reading"] == 995


def test_only_unaccepted_active_findings_set_exit_four(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from loxodrome.rules import command, shadow

    file = tmp_path / "accepted.toml"
    file.write_text(POSTS)
    rows = tmp_path / "park.json"
    rows.write_text("{}")

    def judge(folder: Path, snapshot: Path, digest: str) -> dict[str, object]:
        return dict(
            cli=dict(exit=4, problems=[]), findings=[dict(POST, measured=int(folder.name))], gaps=[], stopped=[]
        )

    monkeypatch.setattr(shadow, "_judge", judge)
    flags = ["--map", str(rows), "--accepted", str(file)]
    assert command.run(["shadow", "1493", "1494", *flags], "text", "--text") == 0
    text = capsys.readouterr().out
    assert "Shadow exit 0" in text and "active · judge exit 4" in text
    assert "active · accepted 1 · outstanding 0" in text
    assert "candidate · accepted 0 · outstanding 1" in text
    assert "outstanding  post.near/B/P  1494 mm" in text
    assert command.run(["shadow", "1494", "1493", *flags], "text", "--text") == 4


def test_review_judge_keeps_the_evidence_and_exit_priority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from argparse import Namespace

    from loxodrome.rules import build, command

    file = tmp_path / "park.toml"
    file.write_text(POSTS)
    report = dict(findings=[POST], missing_tables={"net": ["post.near"]}, gaps=[], tried={})

    def run(args: Namespace) -> int:
        assert args.json and args.structured
        args.result = report
        return _code

    monkeypatch.setattr(build, "run", run)
    for _code, expected in [(4, 0), (1, 1), (3, 3), (2, 2)]:
        assert command.run(["judge", "park", "--accepted", str(file)], "text", "--text") == expected
        text = capsys.readouterr().out
        assert "missing_tables" in text and "accepted 1" in text and KEY not in text.split("unused")[0]
        assert report["findings"] == [POST]


def test_a_band_needs_both_ends_and_an_exact_reading(tmp_path: Path) -> None:
    file = tmp_path / "chute.toml"
    file.write_text("""[[accepted]]
key = "chute.band/A@B"
limit = { name = "level_mm", value = 1200, unit = "mm", upper = { name = "room_mm", value = 2800 } }
reading = 1600
count = 2
""")
    limit = dict(name="level_mm", value=1200, upper=dict(name="room_mm", value=2800, where={}))
    one = dict(key="chute.band/A@B", unit="mm", measured=1600, limit=limit)
    other = [dict(one, measured=1700), dict(one, limit=dict(limit, upper=dict(name="room_mm", value=2900)))]
    assert review(dict(findings=[one, *other]), load(file))["outstanding"] == other


def test_a_bound_requires_explicit_review_and_never_covers_a_changed_reading(tmp_path: Path) -> None:
    file = tmp_path / "park.toml"
    file.write_text(POSTS.replace('unit = "mm"', 'unit = "mm", bound = "lower"'))
    bounded = dict(POST, bound="lower")
    result = review(dict(findings=[bounded, POST, dict(bounded, measured=1492)]), load(file))
    assert result["accepted"] == [bounded]
