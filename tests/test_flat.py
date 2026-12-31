"""A flat schema is refused by name, and no release can open one. `tests/flat.py` has the tests with the gate open."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core
from loxodrome.rules.load import printed

ROOT = Path(__file__).resolve().parents[1]
FEATURE = "flat-maps"
SCHEMA = """name = "lawn"
version = 1
crs = { flat = "mower", resolution = "1 mm" }

[kind.Post]
about = "It stands in the lawn."
"""


@pytest.fixture
def lawn(tmp_path: Path) -> Path:
    (tmp_path / "schema.toml").write_text(SCHEMA)
    return tmp_path


@pytest.mark.parametrize("command", [["describe"], ["types"], ["layout", "--text"]])
def test_no_page_calls_a_flat_frame_longitude_and_latitude(lawn: Path, command: list[str]) -> None:
    lox = Path(sys.executable).with_name("lox")
    done = subprocess.run([lox, command[0], ".", *command[1:]], cwd=lawn, text=True, capture_output=True)
    assert done.returncode != 0
    assert not done.stdout
    assert 'the flat frame "mower"' in done.stderr


@pytest.mark.parametrize("sides", [("earth", "lawn"), ("lawn", "earth"), ("lawn", "lawn")])
@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_no_comparison_overlooks_a_flat_frame(lawn: Path, sides: tuple[str, str], flags: list[str]) -> None:
    (lawn / "lawn.toml").write_text(SCHEMA)
    (lawn / "earth.toml").write_text(re.sub("crs = .*", 'crs = "OGC:CRS84"', SCHEMA))
    lox = Path(sys.executable).with_name("lox")
    files = [f"{side}.toml" for side in sides]
    done = subprocess.run([lox, "schema-change", *files, *flags], cwd=lawn, text=True, capture_output=True)
    assert done.returncode == 2
    assert "No loader changes" not in done.stdout + done.stderr
    assert 'the flat frame "mower". lox schema-change cannot say what its positions mean yet' in done.stderr


def test_the_engine_refuses_a_flat_schema(lawn: Path) -> None:
    layout = printed("layout", lawn / "schema.toml")
    assert json.loads(layout)["crs"] == {"flat": "mower", "resolution_um": 1000}
    with pytest.raises(ValueError, match='flat frame "mower". Flat maps are not built yet'):
        core.open_map(layout)


def test_no_crate_turns_the_feature_on_by_itself() -> None:
    text = subprocess.check_output(
        ["cargo", "metadata", "--offline", "--no-deps", "--format-version=1"], cwd=ROOT, text=True
    )
    having = set()
    for package in json.loads(text)["packages"]:
        for name, turned_on in package["features"].items():
            if name == FEATURE:
                having.add(package["name"])
            else:
                assert not any(FEATURE in one for one in turned_on), (package["name"], name)
        for needs in package["dependencies"]:
            assert FEATURE not in needs["features"], (package["name"], needs["name"])
    assert having == {f"loxodrome-{name}" for name in ("engine", "host", "profile", "python")}


def test_no_release_build_names_the_feature() -> None:
    releasing = [
        *(ROOT / ".github").rglob("*.py"),
        *(ROOT / ".github").rglob("*.sh"),
        *(path for path in (ROOT / ".github/workflows").glob("*.yml") if path.name != "ci.yml"),
        ROOT / "loxodrome/Makefile",
        ROOT / "loxodrome/pyproject.toml",
        ROOT / "page/package.json",
        ROOT / "package.json",
        ROOT / "pyproject.toml",
    ]
    for file in releasing:
        text = file.read_text()
        # All features would open the gate without naming it.
        assert not re.search(rf"{FEATURE}|test-flat|target/flat|--all-features", text), file
    makefile = (ROOT / "Makefile").read_text()
    # A release takes the page, the package and the wheel from other targets.
    rest, recipes = re.subn(r"^test-flat:.*\n(\t.*\n)+", "", makefile, flags=re.M)
    assert recipes == 1
    assert not re.search(r"\$\(flat\)|--features \S*flat|test-flat [^\n]*:", rest.replace(".PHONY: test-flat", ""))
    for line in rest.splitlines():
        if "--all-features" in line:
            assert "cargo doc" in line or "--manifest-path loxodrome-rs/Cargo.toml" in line, line
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert ci.count("make test-flat") == 1
    assert re.search(r"  ci-passed:\n.*?needs: \[[^]]*\bflat\b", ci, re.S)
