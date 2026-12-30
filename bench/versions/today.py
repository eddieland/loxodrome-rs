"""Run from the checkout root with python -m bench.versions.today."""

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.keep import open_run
from loxodrome.rules.pieces import Pieces

from example.nightly.run import compare

HERE = Path(__file__).resolve().parent
PARK = Path("tests/park")
OUT = Path("target/versions").resolve()
LOX = Path(sys.executable).with_name("lox")
NATIVE = "import sys; from loxodrome.rules import core; sys.exit(core.command('judge', sys.argv[1:]))"
RULE = "post.near"
Report = dict[str, Any]


def _command(cwd: Path, args: list[str], code: int) -> str:
    native = args[0] == "J"
    cmd = [sys.executable, "-c", NATIVE] if native else [str(LOX)]
    done = subprocess.run(
        [*cmd, *args[1:]], cwd=cwd, text=True, capture_output=True, env=dict(os.environ, LOX_OUTPUT="")
    )
    print(" ".join(args), "→", done.returncode, flush=True)
    assert done.returncode == code, (done.stdout, done.stderr)
    return done.stdout


def _stage(root: Path, version: int) -> None:
    rules = root / "rules"
    rules.mkdir(exist_ok=True)
    shutil.copy(PARK / "schema.toml", root)
    shutil.copy(HERE / "map.json", root)
    settings = (PARK / "rules/post_near.toml").read_text()
    if version == 1:
        source = (HERE / "rules/v1.py").read_text()
        settings = settings.split("except =")[0]
    else:
        source = (PARK / "rules/post_near.py").read_text()
        source = source.replace("tests.park.kinds", "kinds").replace("version=4,", "version=2,")
    (rules / f"v{version}.py").write_text(source)
    (rules / f"v{version}.toml").write_text(settings)


def _build() -> list[Report]:
    judge = ["lox", "judge", ".", "--map", "map.json", "--json", "--record-passes"]
    reports = []
    for version in (1, 2):
        # Remove the complete first project, including caches, before replay.
        with TemporaryDirectory(dir=OUT) as folder:
            root = Path(folder)
            _stage(root, version)
            if version == 2:
                shutil.copy(OUT / "v1.lox", root)
                assert "Same answer" in _command(root, ["lox", "replay", "v1.lox", "--text"], 0)
            name = f"v{version}.lox"
            report = json.loads(_command(root, [*judge, "--keep", name], 4))
            assert report["builds"][RULE]["version"] == version and not report["stopped"]
            reports.append(report)
            shutil.copy(root / name, OUT)
            if version == 2:
                _stage(root, 1)
                shutil.copy(root / "rules/v1.toml", OUT / "beside.toml")
                both = json.loads(_command(root, judge, 1))
                assert len(both["stopped"]) == 2 and not both["builds"]
                assert all("two rules are called" in stop["why"] for stop in both["stopped"])
                shutil.copy(root / "map.json", OUT)
    for version in (1, 2):
        run = open_run(OUT / f"v{version}.lox")
        [module] = run.modules
        (OUT / f"v{version}.wasm").write_bytes(module)
        (OUT / "schema.json").write_text(run.schema)
    return reports


def _native(
    *modules: str, code: int = 1, schema: str = "schema.json", profile: str = "", rows: str = "map.json"
) -> Report:
    opts = ["--profile", profile] if profile else []
    answer: Report = json.loads(_command(OUT, ["J", *opts, schema, rows, *modules], code))
    for stop in answer["stopped"] + answer["tried"]["stopped"]:
        print(" ", stop["why"])
    return answer


def _section(name: str, value: bytes) -> bytes:
    def size(n: int) -> bytes:
        return bytes([n]) if n < 128 else bytes([128 | n % 128]) + size(n >> 7)

    payload = size(len(name)) + name.encode("ascii") + value
    return b"\0" + size(len(payload)) + payload


def stamp(module: bytes, **fields: Any) -> bytes:
    """Change only the compiler's rule declaration in a disposable test build."""
    text = core.rule_section(module)
    said = json.loads(text)
    said["rule"].update(fields)
    old = _section("rule", text.encode())
    assert module.count(old) == 1
    return module.replace(old, _section("rule", json.dumps(said, separators=(",", ":")).encode()))


def _modules(one: bytes, two: bytes) -> None:
    for first, second in [(1, 2), (2, 1)]:
        out = _native(f"v{first}.wasm", f"v{second}.wasm")
        assert len(out["stopped"]) == 1 and "another rule" in out["stopped"][0]["why"]
        assert out["builds"][RULE]["version"] == first and out["findings"]
    (OUT / "trial.wasm").write_bytes(stamp(two, trial=True))
    data = json.loads((HERE / "map.json").read_text())
    data["slide"] = [s for s in data["slide"] if s["id"] == "C"]
    (OUT / "c.json").write_text(json.dumps(data))
    trial = _native("v1.wasm", "trial.wasm", rows="c.json", code=0)
    assert trial["tried"]["stopped"] and not trial["tried"]["findings"]
    (OUT / "alias.wasm").write_bytes(stamp(two, id="post.near@2"))
    aliases = _native("v1.wasm", "alias.wasm", code=4)
    assert not aliases["stopped"]
    keys = Counter(f["key"] for f in aliases["findings"])
    assert keys["post.near/B/P"] == keys["post.near%402/B/P"] == 2
    (OUT / "pin.toml").write_text('["post.near"]\nversion=1\nmax_gap_mm=400\nwhy="Park review"\n')
    assert not _native("v1.wasm", profile="pin.toml", code=4)["stopped"]
    wrong = _native("v2.wasm", profile="pin.toml")
    assert "version" in wrong["stopped"][0]["why"] and not wrong["findings"]

    (OUT / "loose.toml").write_text('["post.near"]\nseverity="info"\nwhy="Park review"\n')
    loose = _native("v2.wasm", profile="loose.toml", code=4)
    assert loose["findings"][0]["severity"] == "info"

    # The native command also reads the settings beside the module, without a version check.
    (OUT / "beside.wasm").write_bytes(two)
    command = ["J", "--record-passes", "schema.json", "c.json"]
    embedded = json.loads(_command(OUT, [*command, "v2.wasm"], 4))
    stale = json.loads(_command(OUT, [*command, "beside.wasm"], 0))
    assert embedded["builds"] == stale["builds"]
    [finding] = embedded["findings"]
    assert finding["key"] == "post.near/C/T" and finding["limit"]["value"] == 200
    assert stale["passed"] == [finding["key"]] and not (stale["stopped"] or stale["notes"] or stale["problems"])
    print(f"Stale settings turn {finding['measured']} mm into a pass under the same build")


def _format(one: bytes) -> None:
    # Change just the format marker. This is deliberately not a format 4 compiler.
    (OUT / "format4.wasm").write_bytes(one.replace(b'"format":3', b'"format":4', 1))
    assert "format 4" in _native("format4.wasm")["stopped"][0]["why"]
    # The same information would be unsafe as an ignorable instruction to a host.
    field = {"family": RULE}
    (OUT / "required.wasm").write_bytes(stamp(one, **field))
    assert "family" in _native("required.wasm")["stopped"][0]["why"]
    (OUT / "hint.wasm").write_bytes(one + _section("lox.lineage", json.dumps(field).encode()))
    base, hint = (_native(name, code=4) for name in ["v1.wasm", "hint.wasm"])
    assert base.pop("builds") != hint.pop("builds") and base == hint


def _old() -> None:
    archive = Path("tests/chute-height-0.1.0.lox")
    old = open_run(archive)
    [module] = old.modules
    (OUT / "old.wasm").write_bytes(module)
    # Supply actual chute subjects along with the slides, so both rules judge.
    data = json.loads((HERE / "map.json").read_text())
    data["chute"] = [row for row in json.loads((PARK / "results.json").read_text())["chute"] if row["id"] == "steep"]
    (OUT / "pair.json").write_text(json.dumps(data))
    mismatch = _native("old.wasm", "v2.wasm", rows="pair.json")
    assert "schema" in mismatch["stopped"][0]["why"]
    with TemporaryDirectory(dir=OUT) as folder:
        root = Path(folder)
        _stage(root, 2)
        # These are the only kinds introduced since the archived park layout.
        schema = (PARK / "schema.toml").read_text()
        (root / "schema.toml").write_text(
            schema[: schema.index("[kind.Permit]")] + schema[schema.index("[measure.drops]") :]
        )
        _command(root, ["lox", "compile", "rules/v2.py", "--out", "fresh.wasm"], 0)
        assert json.loads((root / "schema.json").read_text())["digest"] == json.loads(old.schema)["digest"]
        shutil.copy(root / "fresh.wasm", OUT)
        source = (PARK / "rules/chute_steep.py").read_text()
        (root / "rules/steep.py").write_text(
            source.replace("tests.park.kinds", "kinds").replace("version=1,", "version=2,")
        )
        shutil.copy(PARK / "rules/chute_steep.toml", root / "rules/steep.toml")
        _command(root, ["lox", "compile", "rules/steep.py", "--out", "steep.wasm"], 0)
        shutil.copy(root / "steep.wasm", OUT)
        shutil.copy(root / "schema.json", OUT / "old.json")
    paired = _native("old.wasm", "fresh.wasm", schema="old.json", rows="pair.json", code=4)
    assert {f["rule"] for f in paired["findings"]} == {"chute.steep", RULE}
    assert not paired["stopped"]
    same = _native("old.wasm", "steep.wasm", schema="old.json", rows="pair.json")
    assert "another rule" in same["stopped"][0]["why"] and same["builds"]["chute.steep"]["version"] == 1
    for kind, code in [("height", 0), ("gap", 1)]:
        print(_command(Path.cwd(), ["lox", "replay", f"tests/chute-{kind}-0.1.0.lox", "--text"], code).strip())


def _known(before: Report, after: Report) -> None:
    key = "post.near/B/P"
    # A hypothetical review tool stores just the first accepted key.
    known = {next(f["key"] for f in before["findings"] if f["key"] == key)}
    values = [[f["measured"] for f in r["findings"] if f["key"] in known] for r in (before, after)]
    assert len(values[0]) == len(values[1]) == 2 and values[0] != values[1]
    print("Key-only filter hides", values)

    # Count one acceptance against the exact build and finding, including its evidence.
    def tickets(report: Report) -> Counter[tuple[str, str]]:
        return Counter(
            (report["builds"][RULE]["module"], json.dumps(row, sort_keys=True))
            for row in report["findings"]
            if row["key"] == key
        )

    accepted = Counter([next(iter(tickets(before)))])
    assert (tickets(before) - accepted).total() == 1 and (tickets(after) - accepted).total() == 2
    for v in (1, 2):
        trace = json.loads(_command(OUT, ["lox", "explain", key, f"v{v}.lox", "--json"], 0))
        assert trace["version"] == v and len(trace["occurrences"]) == 2

    # Use the repository's actual comparison on these park answers.
    def night(report: Report) -> Report:
        return {"report": report, "rows": {"search": []}, "versions": {"rules": report["builds"]}}

    result = compare(night(before), night(after))
    assert key in result["changed"] and not result["fixed"]
    print("Nightly comparison", result)


def _pieces(one: bytes, two: bytes) -> None:
    schema = (OUT / "schema.json").read_text()
    rows = (HERE / "map.json").read_text()
    cuts = [[100000], []]
    a, b, both = (Pieces(schema, modules) for modules in ([one], [two], [one, two]))
    x, y = a.cut(rows, cuts), b.cut(rows, cuts)
    west, east = x["plan"]["pieces"]
    left = a.work(west, x["rows"][0])
    right = b.work(y["plan"]["pieces"][1], y["rows"][1])
    assert not a.join(x["plan"], [left, a.work(east, x["rows"][1])])["report"]["stopped"]
    checks: list[tuple[str, Callable[[], Report]]] = [
        ("repeated rule", lambda: both.cut(rows, cuts)),
        ("changed manifest", lambda: b.work(east, x["rows"][1])),
        ("stale piece", lambda: a.join(x["plan"], [left, right])),
    ]
    for expected, action in checks:
        try:
            action()
        except ValueError as error:
            assert expected in str(error)
            print("Pieces refused:", error)
        else:
            raise AssertionError("mixed versions were accepted")


def main() -> None:
    """Recreate the park pair, run the probes and leave two pinned builds for shadow."""
    OUT.mkdir(parents=True, exist_ok=True)
    reports = _build()
    one, two = [(OUT / f"v{v}.wasm").read_bytes() for v in (1, 2)]
    _modules(one, two)
    _format(one)
    _old()
    _known(*reports)
    _pieces(one, two)
    lock = {"active": reports[0]["builds"][RULE], "shadow": reports[1]["builds"][RULE]}
    (OUT / "lock.json").write_text(json.dumps(lock, indent=2) + "\n")


if __name__ == "__main__":
    main()
