"""`lox profile FOLDER` has the names of the rules, but not in what is meant for somebody else."""

import json
import os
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
    limit=AtLeast("min_zebra_mm", Length, value=7919317, why="Zebras like it"),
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
# They have more digits than any time in the report, so none of these can look like one by chance.
SECRETS = re.compile(r"zebra|7919317|13\.5793|135793|654321|rules/|\.py|\.toml|\.json|\.wasm", re.IGNORECASE)


@pytest.fixture(scope="module")
def park(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("zebrahome")
    (folder / "schema.toml").write_text(SCHEMA)
    (folder / "rules").mkdir()
    for name, reach in [("near", "2"), ("wide", "13.5793")]:
        (folder / f"rules/zebra_{name}.py").write_text(DEEP.format(name=name, reach=reach))
    # This one does not build, so it is set aside by name on stderr.
    (folder / "rules/zebra_broken.py").write_text("import zebra_nowhere\n")
    pens = [
        {"id": f"zebra-{at}", "geometry": [654321000 + at * 10_000, 0], "zebradepth": (7000 + at * 500) * 1000}
        for at in range(4)
    ]
    del pens[1]["zebradepth"]
    rows = {"crs": "OGC:CRS84", "units": {"zebrapen": {"zebradepth": "mm"}}, "zebrapen": pens}
    (folder / "zebramap.json").write_text(json.dumps(rows))
    return folder


def lox(park: Path, *given: str, temp: Path | None = None) -> subprocess.CompletedProcess[str]:
    lox = Path(".venv/bin/lox").resolve()
    env = dict(os.environ, TMPDIR=str(temp)) if temp else None
    return subprocess.run([lox, *given], cwd=park, capture_output=True, text=True, env=env)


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
    # People copy the whole terminal, so not even the name of the file is there.
    assert done.stderr == (
        "Wrote the file. Read it before you hand it on. Nothing was sent.\n"
        "Rules that did not build: 1. To see them, run the same command without --share.\n"
    )
    # It could be a rule or the map, so nothing is replaced.
    again = lox(park, *PROFILE, "--share", str(file), "--text")
    assert (again.returncode, again.stdout, file.read_text()) == (1, "", done.stdout)
    assert not SECRETS.search(again.stderr), again.stderr


def test_the_key_says_which_rule_has_which_number(park: Path, tmp_path: Path) -> None:
    file, key = tmp_path / "set.txt", tmp_path / "key.txt"
    done = lox(park, *PROFILE, "--share", str(file), "--key", str(key), "--text")
    assert done.returncode == 0, done.stderr
    assert not SECRETS.search(done.stdout + done.stderr)
    numbers, names = zip(*(line.split(" ", 1) for line in key.read_text().splitlines()), strict=True)
    assert numbers == ("1", "2")
    assert sorted(names) == ["zebra.near rules/zebra_near.py", "zebra.wide rules/zebra_wide.py"]


BAD = {
    "map": ("zebramap.json", '{"zebrapen": [{"id": "zebra-1", "zebradepth": "deep"}]}', "The map was refused."),
    "no text": ("zebramap.json", b"\xff\xfezebra", "The map was refused."),
    "no map": ("zebramap.json", None, "The map was not found."),
    "schema": ("schema.toml", SCHEMA.replace('"Length"', '"Zebralength"'), "The schema was refused."),
    "no schema": ("schema.toml", None, "The folder could not be read."),
    "no rule that builds": ("rules/zebra_good.py", "import zebra_nowhere\n", "The rules could not be built."),
}


@pytest.mark.parametrize("form", ["json", "envelope", "share", "envelope of share"])
@pytest.mark.parametrize("what", BAD)
def test_a_failure_says_only_the_step(tmp_path: Path, what: str, form: str) -> None:
    folder = tmp_path / "zebrahome"
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    (folder / "rules/zebra_good.py").write_text(DEEP.format(name="good", reach="2"))
    rows = {"crs": "OGC:CRS84", "units": {"zebrapen": {"zebradepth": "mm"}}, "zebrapen": []}
    (folder / "zebramap.json").write_text(json.dumps(rows))
    file, text, step = BAD[what]
    if text is None:
        (folder / file).unlink()
    elif isinstance(text, bytes):
        (folder / file).write_bytes(text)
    else:
        (folder / file).write_text(text)
    first = ["--json"] if form.startswith("envelope") else []
    flag = "--share" if form.endswith("share") else "--anonymous"
    more = {"json": ["--json"], "share": ["--text"]}.get(form, [])
    done = lox(folder, *first, *PROFILE, *more, flag, *(["zebra.txt"] if flag == "--share" else []))
    assert done.returncode in (1, 2)
    assert not SECRETS.search(done.stdout + done.stderr), done.stdout + done.stderr
    said = json.dumps(json.loads(done.stdout)["cli"]["problems"]) if first else done.stderr
    assert step.rstrip(".") in said
    assert f"run the same command without {flag}." in said
    # The command that this points to has the reason.
    named = lox(folder, *PROFILE, "--json")
    assert named.returncode in (1, 2)
    assert SECRETS.search(named.stderr), named.stderr


def test_the_envelope_holds_the_shared_text(park: Path, tmp_path: Path) -> None:
    file = tmp_path / "set.txt"
    done = lox(park, "--json", *PROFILE, "--share", str(file))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["shared"] == file.read_text()
    assert not SECRETS.search(file.read_text())


# What a rule file can do when it is imported. Those that end the build give no report.
ODD = {
    "prints": ("", "print('zebra')", True),
    "prints while Python ends": ("import atexit", "atexit.register(print, 'zebra at exit')", True),
    "prints from a thread": (
        "import os\nimport threading\nimport time",
        '''
def zebra_forever() -> None:
    """Go on after the build."""
    while True:
        os.write(1, b'zebra')
        os.write(2, b'zebra')
        time.sleep(0.001)


threading.Thread(target=zebra_forever).start()''',
        True,
    ),
    "interrupts": ("", "raise KeyboardInterrupt('zebra interrupt')", False),
    "raises its own": (
        "",
        'class ZebraError(BaseException):\n    """One of a zebra."""\n\n\nraise ZebraError(\'zebra\')',
        False,
    ),
    "leaves": ("import sys", "sys.exit('zebra left')", True),
    "ends the process": ("import os", "os.write(2, b'zebra')\nos._exit(0)", False),
}


@pytest.mark.parametrize("form", ["json", "envelope", "share"])
@pytest.mark.parametrize("what", ODD)
def test_an_odd_rule_file_says_nothing(tmp_path: Path, what: str, form: str) -> None:
    folder = tmp_path / "zebrahome"
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    (folder / "rules/zebra_good.py").write_text(DEEP.format(name="good", reach="2"))
    imports, code, comes_to_an_end = ODD[what]
    odd = f"{imports}\nfrom pathlib import Path\n{DEEP.format(name='odd', reach='2')}\n\nPath('ran').touch()\n{code}\n"
    (folder / "rules/zebra_odd.py").write_text(odd.lstrip())
    pens = [{"id": f"zebra-{at}", "geometry": [at * 10_000, 0], "zebradepth": 7} for at in range(4)]
    rows = {"crs": "OGC:CRS84", "units": {"zebrapen": {"zebradepth": "mm"}}, "zebrapen": pens}
    (folder / "zebramap.json").write_text(json.dumps(rows))
    given = {
        "json": [*PROFILE, "--json", "--anonymous"],
        "envelope": ["--json", *PROFILE, "--anonymous"],
        "share": [*PROFILE, "--share", "zebra.txt", "--text"],
    }[form]
    temp = tmp_path / "temp"
    temp.mkdir()
    done = lox(folder, *given, temp=temp)
    # Not even the bytecode of a rule is left.
    assert not list(temp.rglob("*"))
    assert not SECRETS.search(done.stdout + done.stderr), done.stdout + done.stderr
    assert (done.returncode == 0) == comes_to_an_end, done.stderr
    # It was not set aside before that.
    assert (folder / "ran").exists()
    if not comes_to_an_end:
        assert "The rules could not be built" in done.stderr


def test_the_key_never_gets_to_the_file_to_share(park: Path, tmp_path: Path) -> None:
    file = tmp_path / "set.txt"
    done = lox(park, *PROFILE, "--share", str(file), "--key", f"{tmp_path}/./set.txt", "--text")
    assert (done.returncode, file.exists()) == (1, False)
    assert "--share and --key give the same file" in done.stderr


def test_the_usual_json_has_the_names(park: Path) -> None:
    done = lox(park, *PROFILE, "--json")
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert (report["experimental"], report["has_names"], report["map"]) == (True, True, "zebramap.json")
    assert [rule["rule"] for rule in report["rules"]] == [1, 2]
    wide = next(rule for rule in report["rules"] if rule["id"] == "zebra.wide")
    assert (wide["file"], wide["kind"]) == ("rules/zebra_wide.py", "zebrapen")
    assert wide["fields"] == ["zebrapen.zebradepth"]
    assert report["set_aside"] == ["rules/zebra_broken.py"]
    # The same four searches twice, and one of each pair stays.
    searches = report["searches"]
    assert (searches["again_in_another_rule"], searches["from_shared_things"], searches["shared_things"]) == (4, 8, 4)


def test_the_usual_text_has_the_names(park: Path) -> None:
    done = lox(park, *PROFILE, "--text")
    assert done.returncode == 0, done.stderr
    for name in [
        "zebra.wide judges things of zebrapen, in rules/zebra_wide.py",
        "fields zebrapen.zebradepth",
        "Did not build, and not among these rules: 1\n  rules/zebra_broken.py",
        "of zebramap.json",
    ]:
        assert name in done.stdout, done.stdout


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
        (["profile", "rules/zebra_near.py", "--anonymous"], "--share, --anonymous and --key take a folder."),
        (["profile", "rules/zebra_near.py", "--share", "set.txt"], "--share, --anonymous and --key take a folder."),
        (["profile", ".", "--anonymous"], "--anonymous goes with --json."),
        (["profile", ".", "--key", "key.txt"], "--key goes with --share or --anonymous."),
    ]:
        done = lox(park, *given, "--map", "zebramap.json", "--text")
        assert (done.returncode, why in done.stderr) == (2, True), done.stderr
