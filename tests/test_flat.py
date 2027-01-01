"""A flat schema is refused by name. `tests/flat.py` has the tests with the gate open."""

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
LOX = Path(sys.executable).with_name("lox")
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


@pytest.mark.parametrize("command", [["describe"], ["types"], ["json-schema"], ["layout", "--text"]])
def test_no_page_calls_a_flat_frame_longitude_and_latitude(lawn: Path, command: list[str]) -> None:
    done = subprocess.run([LOX, command[0], ".", *command[1:]], cwd=lawn, text=True, capture_output=True)
    assert done.returncode != 0
    assert not done.stdout
    said = 'the flat frame "mower". lox {} cannot say what its positions mean yet'
    assert said.format(" ".join(command)) in done.stderr


def test_shared_numbers_do_not_change_what_layout_does(lawn: Path) -> None:
    with (lawn / "schema.toml").open("a") as file:
        file.write('[shared]\nroom_mm = { of = "Length", value = 600, why = "A mower fits" }\n')
    layout = json.loads(printed("layout", lawn / "schema.toml"))
    assert layout["crs"]["flat"] == "mower" and layout["shared"]["room_mm"]["value"] == 600


@pytest.mark.parametrize("rule", ["", "post_steps.py", "post_steps.rs"])
def test_check_refuses_a_flat_schema_before_it_looks_at_rules(lawn: Path, rule: str) -> None:
    if rule:
        (lawn / "rules").mkdir()
        (lawn / "rules" / rule).touch()
    done = subprocess.run([LOX, "check", "."], cwd=lawn, text=True, capture_output=True)
    assert done.returncode == 2 and not done.stdout, done.stdout
    assert 'the flat frame "mower". Flat maps are not built yet' in done.stderr


@pytest.mark.parametrize("sides", [("earth", "lawn"), ("lawn", "earth"), ("lawn", "lawn")])
@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_no_comparison_overlooks_a_flat_frame(lawn: Path, sides: tuple[str, str], flags: list[str]) -> None:
    (lawn / "lawn.toml").write_text(SCHEMA)
    (lawn / "earth.toml").write_text(re.sub("crs = .*", 'crs = "OGC:CRS84"', SCHEMA))
    files = [f"{side}.toml" for side in sides]
    done = subprocess.run([LOX, "schema-change", *files, *flags], cwd=lawn, text=True, capture_output=True)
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


def test_only_the_target_of_the_test_opening_names_the_feature() -> None:
    """Whether a build is closed is asked of the build: see closed.mjs and .github/scripts/wheel.py."""
    makefile, recipes = re.subn(r"^test-flat:.*\n(\t.*\n)+", "", (ROOT / "Makefile").read_text(), flags=re.M)
    assert recipes == 1
    assert "features flat-maps" not in makefile
    assert "node tests/closed.mjs" in makefile
    for file in (ROOT / ".github/workflows").glob("*.yml"):
        assert not re.search("features.*flat-maps", file.read_text()), file
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert ci.count("make test-flat") == 1
    assert re.search(r"  ci-passed:\n.*?needs: \[[^]]*\bflat\b", ci, re.S)
