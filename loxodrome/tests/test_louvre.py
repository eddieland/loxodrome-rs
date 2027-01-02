"""Share inspections of invented parks."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import pytest
from test_report import command

from loxodrome.rules.report import page, read_snapshot
from loxodrome.rules.report.data import Record, sample, snapshot
from loxodrome.rules.report.limited import fit
from loxodrome.rules.report.louvre import PublishError, _has_client, publish, send

LIMIT = 2_000_000


def park(n: int) -> Record:
    def finding(i: int) -> Record:
        rule = "swing.room" if i < n - 1 else "swing.height"
        side = f"S{i}"
        return dict(
            rule=rule,
            severity="error",
            key=f"{rule}/{side}",
            subjects=[side],
            at=dict(lon_ndeg=31 * i, lat_ndeg=i * 97),
            measured=i,
        )

    blank: Record = dict(stopped=[], gaps=[], not_in_data={}, findings=[])
    run = dict(blank, findings=[finding(i) for i in range(n)], tried=blank, builds={}, notes=[])
    schema = dict(name="playground", kinds=[], digest="1234", version=1)
    return dict(snapshot(run, schema, {}, {}), name="Willow Park", profile="", time="")


def test_limit_counts_the_whole_page_in_characters() -> None:
    data = park(1)
    data["time"] = "é" * (LIMIT - len(page(data, embedded=True).decode()))
    content, _ = fit(data, LIMIT)
    assert len(content) == LIMIT < len(content.encode())
    data["time"] += "é"
    smaller, kept = fit(data, LIMIT)
    assert len(smaller) <= LIMIT and kept == data
    assert 'data-packed="1"' in smaller


def test_large_park_keeps_counts_and_rare_rules(tmp_path: Path) -> None:
    data = park(100_000)
    assert len(page(data, embedded=True).decode()) > LIMIT
    content, kept = fit(data, LIMIT)
    assert len(content) <= LIMIT
    shared = tmp_path / "shared.html"
    shared.write_text(content, encoding="utf-8")
    run = read_snapshot(shared)["run"]
    assert run == kept["run"]
    assert run["counts"]["findings"] == {"swing.room": {"error": 99_999}, "swing.height": {"error": 1}}
    assert 0 < run["omitted"] == 100_000 - len(run["findings"])
    assert run["findings"][-1]["subjects"] == ["S99999"]
    assert run["findings"][0]["subjects"] == ["S0"]
    assert len(data["run"]["findings"]) == 100_000 and not data["run"]["omitted"]


def test_sample_retains_prior_omissions_and_only_the_drawings_it_needs() -> None:
    data = park(6)
    run = data["run"]
    run["omitted"] = 30
    run["counts"]["findings"]["swing.room"]["warning"] = 30
    data["things"] = {f"S{i}": dict(kind="swing", row=i + 1, points=[[i, i]]) for i in range(6)}
    data["context"] = [dict(points=[[8, 8]])]
    reduced = sample(data, 3)
    assert list(reduced["things"]) == ["S0", "S1", "S5"]
    assert not reduced["context"] and reduced["omittedDrawings"] == 4
    assert reduced["run"]["omitted"] == 33
    assert reduced["run"]["counts"] == run["counts"]


def test_addresses(tmp_path: Path) -> None:
    file = tmp_path / "park.html"
    file.write_bytes(page(park(1)))
    for address in (
        "http://park.invalid",
        "http://127.0.0.1.park.invalid",
        "http://127.0.0.1@park.invalid",
        "https://user:password@park.invalid",
        "https://park.invalid?secret",
        "ftp://park.invalid",
    ):
        with pytest.raises(PublishError):
            publish(file, address=address, dry_run=True)
    for address in ("http://localhost", "http://127.0.0.1", "http://[::1]", "https://park.invalid/a/"):
        assert publish(file, address=address, dry_run=True) is None
    assert publish(file, address="http://park.invalid", allow_http=True, dry_run=True) is None


def playground(folder: Path) -> list[str]:
    example = Path(__file__).resolve().parents[2] / "example"
    park = folder / "example/playground"
    (park / "rules").mkdir(parents=True)
    for name in ("schema.toml", "words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        copyfile(example / "playground" / name, park / name)
    copyfile(example / "data/playground.json", folder / "willow.json")
    return ["report", "example/playground", "--map", "willow.json", "--out", "west.html"]


@pytest.mark.parametrize(
    "installed",
    [
        pytest.param(("mcp", "certifi"), id="mcp-1"),
        pytest.param(("mcp", "httpx2", "certifi"), id="missing-mcp-types"),
        pytest.param(("mcp", "mcp_types", "httpx2"), id="missing-certifi"),
        pytest.param(("mcp", "mcp_types", "certifi"), id="missing-httpx2"),
    ],
)
def test_missing_import_does_not_start_the_publisher(tmp_path: Path, installed: tuple[str, ...]) -> None:
    file = tmp_path / "inspection.html"
    file.write_bytes(page(park(3)))
    modules = dict.fromkeys(installed, object())
    with patch("loxodrome.rules.report.louvre.find_spec", side_effect=modules.get), patch("subprocess.run") as run:
        with pytest.raises(PublishError, match=r"loxodrome\[louvre\]"):
            publish(file)
        run.assert_not_called()


def test_command_without_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOUVRE_TOKEN_FILE", raising=False)
    monkeypatch.delenv("LOUVRE_TOKEN", raising=False)
    args = playground(tmp_path)
    command(tmp_path, 4, *args)
    local = (tmp_path / "west.html").read_bytes()
    error = command(tmp_path, 2, *args, "--artifact", "park-7")
    assert "--to louvre" in error.stderr
    dry = command(tmp_path, 4, *args, "--to", "louvre", "--dry-run")
    assert "http://127.0.0.1:8437/mcp" in dry.stderr and "willow" in dry.stderr
    assert "new artifact" in dry.stderr and "characters" in dry.stderr
    failure = command(tmp_path, 5, *args, "--to", "louvre")
    assert "west.html" in failure.stderr
    assert ("LOUVRE_TOKEN" if _has_client() else "loxodrome[louvre]") in failure.stderr
    assert (tmp_path / "west.html").read_bytes() == local


def test_publish_uses_the_judged_park_even_if_the_file_changed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "report.html"
    file.write_bytes(page(dict(park(1), name="Another park")))
    args = Namespace(out=file, title=None, address=None, artifact=None, dry_run=True, allow_http=False)
    assert send(args, park(3), 4) == 4
    assert "Willow Park" in capsys.readouterr().err


def test_never_echo_a_misplaced_token_or_overwrite_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    args = playground(tmp_path)
    token = "invented-park-token"
    for flags in (["--token", token], ["--token=" + token]):
        failed = command(tmp_path, 2, *args, "--to", "louvre", *flags)
        assert token not in failed.stderr + failed.stdout and "LOUVRE_TOKEN" in failed.stderr
    path = tmp_path / "west.html"
    path.write_text(token)
    monkeypatch.setenv("LOUVRE_TOKEN_FILE", str(path))
    command(tmp_path, 2, *args, "--to", "louvre")
    assert path.read_text() == token


def test_kept_run_requires_explicit_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOUVRE_TOKEN_FILE", raising=False)
    monkeypatch.delenv("LOUVRE_TOKEN", raising=False)
    playground(tmp_path)
    command(tmp_path, 4, "judge", "example/playground", "--map", "willow.json", "--keep", "run.lox")
    offline = tmp_path / "offline"
    offline.mkdir()
    (tmp_path / "run.lox").rename(offline / "run.lox")
    args = ["report", "run.lox"]
    error = command(offline, 2, *args, "--artifact", "park-7")
    assert "--to louvre" in error.stderr and not (offline / "report.html").exists()
    command(offline, 4, *args)
    local = (offline / "report.html").read_bytes()
    dry = command(offline, 4, *args, "--to", "louvre", "--dry-run")
    assert "Would publish" in dry.stderr and "characters" in dry.stderr
    failed = command(offline, 5, *args, "--to", "louvre")
    assert "report.html" in failed.stderr
    assert (offline / "report.html").read_bytes() == local
    command(offline, 0, "replay", "run.lox")
