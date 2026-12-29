"""The lint command reads source and settings, never a map."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core


def lint(*args: str | Path, status: int = 0) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "lint", *args],
        text=True,
        capture_output=True,
    )
    assert result.returncode == status, (result.stdout, result.stderr)
    return result.stdout


def test_reading_and_pin(tmp_path: Path) -> None:
    file = tmp_path / "garden.py"
    text = '''from loxodrome.rules import AtMost, Length, Measured, mm, rule
raise AssertionError("lint must not import the rule")

@rule("garden.gap", version=1, limit=AtMost("max_gap_mm", Length))
def garden(frame: Frame, post: Post) -> Measured:
    """A string containing frame.length() < mm(32) is not a comparison."""
    gap = frame.start().distance_to(post.place())
    if gap < mm(731):
        return Measured(mm(1))
    if gap.rounded("mm") > mm(922):
        return Measured(mm(2))
    if gap == frame.length():
        return Measured(mm(3))
    foot = frame.nearest(post.place())
    return Measured(foot.distance_to(post.place()))
'''
    file.write_text(text)
    file.with_suffix(".toml").write_text("max_gap_mm = 500\n")
    report = json.loads(lint(file, "--json"))
    assert report["checked"] == 1 and not report["errors"]
    findings = report["findings"]
    assert [(i["code"], i["line"]) for i in findings] == [("L001", 8), ("L002", 10), ("L004", 12), ("L005", 15)]
    for item, n in zip(findings, ["731", "921.6", "500.001", "500"], strict=True):
        assert item["file"] == str(file) and item["fix"] and n in item["message"]
    assert f"{file}:8 L001" in lint(file, "--fail", status=1)
    assert file.read_text() == text


def test_allow_is_local_and_needs_a_reason(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "__init__.py").touch()
    file = rules / "garden.rs"
    text = """pub fn judge(path: Path) -> Judged<Length> {
    let run = path.length();
    if run > meters(7.) { return nothing(); } // lox: allow L001 -- gate ends here
    if run < mm(120.) { return nothing(); } // lox: allow L001 --
    Ok(measured(run))
}
"""
    file.write_text(text)
    report = json.loads(lint(tmp_path, "--json", "--fail", status=1))
    assert report["silenced"] == 1 and report["allowed"][0]["reason"] == "gate ends here"
    assert [one["line"] for one in report["findings"]] == [4]
    file.write_text(text.replace("L001 --\n", "L001 -- omit one step\n"))
    assert "2 silenced" in lint(rules, "--fail")
    (rules / "broken.py").write_text("def broken(")
    report = json.loads(lint(tmp_path, "--json", status=2))
    assert report["checked"] == 1 and len(report["errors"]) == 1 and report["silenced"] == 2


def test_settings_and_full_comparison(tmp_path: Path) -> None:
    file = tmp_path / "garden.py"
    source = """@rule("garden.run", version=1, limit=AtMost("max_run_m", Length))
def run(path: Path) -> Measured:
    return Measured(path.length())
"""
    file.write_text(source)
    settings = file.with_suffix(".toml")
    text = "# max_run_m = 2\nmax_run_m = 9"
    settings.write_text(text)
    result = lint(file)
    assert f"{settings}:2 L003" in result and "9.4 m" in result and "max_run_mm = 9000" in result
    settings.write_text(text + " # lox: allow L003 -- specified in whole metres")
    assert "1 silenced" in lint(file, "--fail")
    settings.write_text(text + '\n[comparison]\nmax_run_m = "exact"')
    assert "0 findings" in lint(file, "--fail")
    settings.write_text(text)
    file.write_text(source.replace("Length)", "Length, exact=True)"))
    assert "0 findings" in lint(file, "--fail")


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir() or not shutil.which("node"), reason="needs npm ci")
@pytest.mark.parametrize("folder, count", [("park", 100), ("frozen", 36)])
def test_all_languages(folder: str, count: int) -> None:
    report = json.loads(lint(Path("tests") / folder, "--json"))
    assert report["checked"] == count and not report["errors"]
    expected = {"chute_run": "L002"}
    if folder == "park":
        expected.update(chute_enters="L001", post_rope="L003")
    hits = [(Path(item["file"]).stem, item["code"]) for item in report["findings"]]
    assert sorted(hits) == sorted(
        (stem, code) for stem, code in expected.items() for _ in range(1 if code == "L003" else 3)
    )


def test_direct_distance_and_explicit_skip() -> None:
    for file in Path("tests/park/rules").glob("post_near.*"):
        if file.suffix in (".py", ".rs"):
            assert json.loads(core.lint_rule(file.suffix[1:], file.read_text(), "")) == []


@pytest.mark.skipif(not Path("node_modules/typescript").is_dir() or not shutil.which("node"), reason="needs npm ci")
def test_typescript_without_building_the_rule(tmp_path: Path) -> None:
    shutil.copyfile("tests/park/schema.toml", tmp_path / "schema.toml")
    folder = tmp_path / "rules"
    folder.mkdir()
    file = folder / "garden.ts"
    file.write_text("""import { Length, atMost, mm, rule } from "loxodrome/rules";
import { Frame } from "../kinds.ts";
export default rule({
  id: "garden.gap", version: 1, each: Frame,
  limit: atMost("max_gap_mm", Length),
  judge(frame) {
    const gap = frame.length();
    if (mm(731) > gap) return mm(1);
    if (mm(Math.round(gap.count("mm"))) > mm(922)) return mm(2);
    if (gap.equals(frame.start().distanceTo(frame.end()))) return mm(3);
    const foot = frame.nearest(frame.start());
    return foot.distanceTo(frame.end());
  },
  examples: [],
});
""")
    file.with_suffix(".toml").write_text("max_gap_mm = 500\n")
    report = json.loads(lint(file, "--json"))
    assert [(i["code"], i["line"]) for i in report["findings"]] == [
        ("L001", 8),
        ("L002", 9),
        ("L004", 10),
        ("L005", 12),
    ]
    assert not (tmp_path / "kinds.ts").exists()


def test_empty_folder_is_a_machine_readable_error(tmp_path: Path) -> None:
    report = json.loads(lint(tmp_path, "--json", status=2))
    assert report["checked"] == 0 and str(tmp_path) in report["errors"]
