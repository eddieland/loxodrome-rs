"""`lox profile FOLDER` has the names of the rules, but not in what is meant for somebody else."""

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


PROFILE = ["profile", ".", "--map", "zebramap.json"]


@pytest.mark.parametrize("form", [["--json"], []], ids=["json", "envelope"])
def test_anonymous_json_has_no_names(park: Path, form: list[str]) -> None:
    done = lox(park, *PROFILE, *form, "--anonymous") if form else lox(park, "--json", *PROFILE, "--anonymous")
    assert done.returncode == 0, done.stderr
    assert not SECRETS.search(done.stdout), done.stdout
    report = json.loads(done.stdout)
    assert report["has_names"] is False
    assert report["set"] == {"rules": 2, "stopped": 0, "set_aside": 1, "things": 4}


@pytest.mark.parametrize("name", ["set.txt", "set.json"])
def test_the_shared_file_has_no_names_and_is_what_was_printed(park: Path, tmp_path: Path, name: str) -> None:
    file = tmp_path / name
    done = lox(park, *PROFILE, "--share", str(file), "--text")
    assert done.returncode == 0, done.stderr
    assert done.stdout == file.read_text()
    assert not SECRETS.search(done.stdout), done.stdout
    assert f"Wrote {file}. Read it before you hand it on." in done.stderr
    # It could be a rule or the map, so nothing is replaced.
    again = lox(park, *PROFILE, "--share", str(file), "--text")
    assert (again.returncode, again.stdout, file.read_text()) == (1, "", done.stdout)


def test_the_envelope_holds_the_shared_text(park: Path, tmp_path: Path) -> None:
    file = tmp_path / "set.txt"
    done = lox(park, "--json", *PROFILE, "--share", str(file))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["shared"] == file.read_text()
    assert not SECRETS.search(file.read_text())


def test_the_usual_json_has_the_names(park: Path) -> None:
    done = lox(park, *PROFILE, "--json")
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert (report["experimental"], report["has_names"], report["map"]) == (True, True, "zebramap.json")
    assert [(rule["rule"], rule["id"], rule["file"], rule["kind"]) for rule in report["rules"]] == [
        (1, "zebra.near", "rules/zebra_near.py", "zebrapen"),
        (2, "zebra.wide", "rules/zebra_wide.py", "zebrapen"),
    ]
    assert report["rules"][1]["fields"] == ["zebrapen.zebradepth"]
    assert report["rules"][1]["searches"][0]["kinds"] == "zebrapen"
    assert report["rules"][1]["searches"][0]["reach_m"] == 13.5
    assert report["set_aside"] == ["rules/zebra_broken.py"]
    # The same four searches twice, and one of each pair stays.
    assert report["searches"]["again_in_another_rule"] == 4
    assert report["searches"]["one_could_serve_by_code"] == [[{"rule": 1, "search": 1}, {"rule": 2, "search": 1}]]


def test_the_usual_text_has_the_names(park: Path) -> None:
    done = lox(park, *PROFILE, "--text")
    assert done.returncode == 0, done.stderr
    for name in [
        "rule 2 zebra.wide judges things of zebrapen, in rules/zebra_wide.py",
        "fields zebrapen.zebradepth",
        "kinds zebrapen, reach 13.5 m",
        "Did not build, and not among these rules: 1\n  rules/zebra_broken.py",
        "of zebramap.json",
    ]:
        assert name in done.stdout, done.stdout


def test_the_same_rule_has_the_same_number_in_both_forms(park: Path) -> None:
    named, anonymous = (json.loads(lox(park, *PROFILE, "--json", *more).stdout) for more in ([], ["--anonymous"]))
    for one, other in zip(named["rules"], anonymous["rules"], strict=True):
        assert (one["rule"], one["words"], one["searches"][0]["search"]) == (
            other["rule"],
            other["words"],
            other["searches"][0]["search"],
        )
    assert [group["rules"] for group in named["searches"]["groups"]] == [
        group["rules"] for group in anonymous["searches"]["groups"]
    ]


def test_the_folder_judges_as_before(park: Path) -> None:
    judge = ["judge", ".", "--map", "zebramap.json", "--json", "--record-passes"]
    before = lox(park, *judge)
    assert lox(park, *PROFILE, "--json").returncode == 0
    after = lox(park, *judge)
    assert (after.returncode, after.stdout) == (before.returncode, before.stdout)
    report = json.loads(after.stdout)
    assert [len(report[name]) for name in ("findings", "gaps", "passed")] == [2, 2, 4]


def test_flags_of_one_rule_and_of_a_folder_do_not_mix(park: Path) -> None:
    for given, why in [
        (["profile", ".", "--against", "clean"], "--against compares one rule."),
        (["profile", "rules/zebra_near.py", "--anonymous"], "--share and --anonymous take a folder."),
        (["profile", "rules/zebra_near.py", "--share", "set.txt"], "--share and --anonymous take a folder."),
        (["profile", ".", "--anonymous"], "--anonymous goes with --json."),
    ]:
        done = lox(park, *given, "--map", "zebramap.json", "--text")
        assert (done.returncode, why in done.stderr) == (2, True), done.stderr
