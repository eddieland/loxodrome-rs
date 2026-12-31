"""`lox profile FOLDER` gives numbers away, and never what the rules or the map are about."""

import json
import re
import subprocess
from pathlib import Path

import pytest

SCHEMA = """
crs = "OGC:CRS84"
name = "zebrapark"
version = 1

[kind.Zebrapen]
about = "The zebras sleep there."

[kind.Zebrapen.geometry]
holds = "point"
required = true
about = "Where the zebras are."

[kind.Zebrapen.zebradepth]
holds = "Length"
unit = "mm"
about = "How deep the zebras dig."
"""

DEEP = """
from kinds import Zebrapen
from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule


@rule(
    "zebra.{name}",
    version=1,
    severity="error",
    reach=meters({reach}),
    limit=AtLeast("min_zebra_mm", Length, value=7919, why="Zebras like it"),
)
def zebra_{name}(pen: Zebrapen) -> Measured:
    \"\"\"Zebras dig deep.\"\"\"
    if len(near(Zebrapen, pen, meters({reach}))) > 40:
        return Measured.nothing()
    return Measured(pen.zebradepth)


EXAMPLES = [
    Example("Zebra", [draw(Zebrapen, "Z", [(0, 0)], zebradepth=mm(3))], fails("Z", mm(3), at=(0, 0))),
]
"""

# What the author or the surveyor wrote, in any case. The numbers are the limit, a reach and a longitude.
SECRETS = re.compile(r"zebra|7919|13\.5|13500000|654321|rules/|\.py|\.toml|\.json|\.wasm", re.IGNORECASE)


@pytest.fixture(scope="module")
def park(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("zebrahome")
    (folder / "schema.toml").write_text(SCHEMA)
    (folder / "rules").mkdir()
    for name, reach in [("near", "2"), ("wide", "13.5")]:
        (folder / f"rules/zebra_{name}.py").write_text(DEEP.format(name=name, reach=reach))
    # This one does not build, so it is set aside by name on stderr.
    (folder / "rules/zebra_broken.py").write_text("import zebra_nowhere\n")
    pens = [
        {"id": f"zebra-{at}", "geometry": [654321000 + at * 10_000, 0], "zebradepth": 7000 + at * 500}
        for at in range(4)
    ]
    del pens[1]["zebradepth"]
    rows = {"crs": "OGC:CRS84", "units": {"zebrapen": {"zebradepth": "mm"}}, "zebrapen": pens}
    (folder / "zebramap.json").write_text(json.dumps(rows))
    return folder


def lox(park: Path, *given: str) -> subprocess.CompletedProcess[str]:
    lox = Path(".venv/bin/lox").resolve()
    return subprocess.run([lox, *given], cwd=park, capture_output=True, text=True)


FORMS = [
    ["profile", ".", "--map", "zebramap.json"],
    ["profile", ".", "--map", "zebramap.json", "--json"],
    ["--json", "profile", ".", "--map", "zebramap.json"],
    ["profile", ".", "--map", "zebramap.json", "--text"],
]


@pytest.mark.parametrize("form", FORMS, ids=["automatic", "json", "envelope", "text"])
def test_the_shared_form_has_no_names(park: Path, form: list[str]) -> None:
    done = lox(park, *form)
    assert done.returncode == 0, done.stderr
    assert not SECRETS.search(done.stdout), done.stdout


def test_the_local_form_has_them_behind_its_flag(park: Path) -> None:
    done = lox(park, *FORMS[1], "--names")
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["experimental"] is True
    assert report["set"] == {"rules": 2, "stopped": 0, "set_aside": 1, "things": 4}
    assert [rule["id"] for rule in report["local"]] == ["zebra.near", "zebra.wide"]
    assert report["local"][1]["searches"][0]["within_m"] == 13.5
    # The same four searches twice, and one of each pair stays.
    assert report["searches"]["again_in_another_rule"] == 4
    assert report["searches"]["one_could_serve_by_code"] == [[{"rule": 1, "search": 1}, {"rule": 2, "search": 1}]]


def test_the_folder_judges_as_before(park: Path) -> None:
    judge = ["judge", ".", "--map", "zebramap.json", "--json", "--record-passes"]
    before = lox(park, *judge)
    assert lox(park, *FORMS[1]).returncode == 0
    after = lox(park, *judge)
    assert (after.returncode, after.stdout) == (before.returncode, before.stdout)
    report = json.loads(after.stdout)
    assert [len(report[name]) for name in ("findings", "gaps", "passed")] == [2, 2, 4]


def test_flags_of_one_rule_and_of_a_folder_do_not_mix(park: Path) -> None:
    for given, why in [
        (["profile", ".", "--against", "clean"], "--against compares one rule."),
        (["profile", "rules/zebra_near.py", "--names"], "--names is for a folder."),
    ]:
        done = lox(park, *given, "--map", "zebramap.json", "--text")
        assert (done.returncode, why in done.stderr) == (2, True), done.stderr
