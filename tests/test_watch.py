"""Run with python -m tests.test_watch for 100 live saves per compiler against the judge CLI."""

import json
import os
import random
import select
import shutil
import signal
import subprocess
import time
from argparse import Namespace
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any

import pytest
from loxodrome.rules import core, watch

PARK = Path("tests/park")
RULE = PARK / "rules/post_clear.py"
SETTINGS = RULE.with_suffix(".toml")
MAP = PARK / "results.json"
SCHEMA = PARK / "schema.toml"
LOX = Path(".venv/bin/lox").absolute()
Record = dict[str, Any]


def park(root: Path, source: Path = RULE) -> None:
    (root / source.parent).mkdir(parents=True, exist_ok=True)
    for file in [MAP, SCHEMA, source, source.with_suffix(".toml")]:
        shutil.copyfile(file, root / file)


def limit(mm: int) -> str:
    return f'severity = "error"\nmin_room_mm = {mm}\nwhy = "Walking space around a post"\n'


def swap(path: Path, text: str) -> None:
    """Replace a file in one step. A live watch may look between truncating it and writing."""
    new = path.with_name(path.name + ".new")
    new.write_text(text)
    new.replace(path)


class Answers:
    """Keep whole lines already read from the pipe, even if the writer has gone quiet."""

    def __init__(self, fd: int) -> None:
        self.fd = fd
        self.pending = bytearray()

    def __call__(self, burst: range | None = None) -> Record:
        deadline = time.monotonic() + 180
        while True:
            while b"\n" not in self.pending:
                left = deadline - time.monotonic()
                assert left > 0 and select.select([self.fd], [], [], left)[0], "no answer"
                chunk = os.read(self.fd, 65536)
                assert chunk, f"watch ended with {self.pending!r}"
                self.pending.extend(chunk)
            line, _, self.pending = self.pending.partition(b"\n")
            reply = dict(json.loads(line))
            if burst is None:
                return reply
            # A save may settle before the next one. Every answer must advance through the edits.
            value = reply["judge"]["findings"][0]["limit"]["value"]
            assert value in burst, reply
            if value == burst[-1]:
                return reply
            burst = burst[burst.index(value) + 1 :]


def test_burst_already_in_the_pipe() -> None:
    read, write = os.pipe()
    with os.fdopen(read, "rb") as incoming, os.fdopen(write, "wb") as outgoing:

        def line(value: int) -> bytes:
            return json.dumps({"judge": {"findings": [{"limit": {"value": value}}]}}).encode() + b"\n"

        outgoing.write(line(1301) + line(1306) + line(1309) + line(1250))
        outgoing.flush()
        answer = Answers(incoming.fileno())
        assert answer(range(1300, 1310)) == json.loads(line(1309))
        assert answer() == json.loads(line(1250))


@contextmanager
def watching(root: Path, source: Path = RULE, *, structured: bool = False) -> Generator[Answers]:
    scratch = root / "scratch"
    scratch.mkdir(exist_ok=True)
    env = dict(os.environ, TMPDIR=str(scratch))
    args: list[str | Path] = ["--json", "watch", source, PARK] if structured else ["watch", source, PARK, "--json"]
    with subprocess.Popen([LOX, *args, "--map", MAP], cwd=root, env=env, stdout=subprocess.PIPE) as proc:
        assert proc.stdout
        try:
            yield Answers(proc.stdout.fileno())
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(20) == 130
    assert not list(scratch.iterdir())


def full(root: Path, *flags: str) -> Record:
    result = subprocess.run(
        [LOX, "judge", PARK, "--map", MAP, "--json", *flags], cwd=root, capture_output=True, text=True
    )
    assert result.returncode in (0, 1, 3, 4), result.stderr
    return dict(json.loads(result.stdout))


def comparable(report: Record) -> Record:
    # Watch loads a module with lines and can keep it across settings changes.
    # A fresh judge compiles those changes into a different binary.
    builds = {}
    for name, build in report["builds"].items():
        assert len(build["module"]) == 16
        builds[name] = {key: value for key, value in build.items() if key != "module"}
    # Watch can ingest edits in memory, without an original map file.
    return {**{k: v for k, v in report.items() if k != "map_digest"}, "builds": builds}


def changes(result: Record) -> list[tuple[str, str, str]]:
    return [(item["kind"], item["change"], item["key"]) for item in result["diff"]]


def test_each_save_is_one_json_line(tmp_path: Path) -> None:
    park(tmp_path)
    with watching(tmp_path, structured=True) as answer:
        assert answer()["cli"]["exit"] == 0
        swap(tmp_path / MAP, '{"crs":"wrong"}')
        assert answer()["cli"]["exit"] == 3
        swap(tmp_path / MAP, MAP.read_text())
        assert answer()["cli"]["ok"]


def test_once_and_recovery(tmp_path: Path) -> None:
    park(tmp_path)
    command: list[str | Path] = [LOX, "watch", RULE.name, PARK, "--map", MAP, "--once"]

    def run(status: int = 0) -> Record:
        out = subprocess.run([*command, "--json"], cwd=tmp_path, text=True, capture_output=True)
        assert out.returncode == status, out.stderr or out.stdout
        return dict(json.loads(out.stdout))

    assert comparable(run()["judge"]) == comparable(full(tmp_path))
    assert subprocess.check_output(command, cwd=tmp_path, text=True) == "No change.\n"
    [state] = (tmp_path / "target/watch").glob("*.json")
    baseline = state.read_bytes()
    (tmp_path / RULE).write_text("def post_clear(")
    assert "post_clear.py" in run(2)["build"]["error"]
    (tmp_path / RULE).write_text(RULE.read_text())
    (tmp_path / MAP).write_text('{"crs":"wrong"}')
    assert comparable(run(3)["judge"]) == comparable(full(tmp_path))
    assert state.read_bytes() == baseline
    data = json.loads(MAP.read_text())
    data["slide"][0]["geometry"] = [[-10000, 5000], [10000, 5000]]
    (tmp_path / MAP).write_text(json.dumps(data))
    assert changes(run()) == [("finding", "moved", "post.clear/P")]
    (tmp_path / SETTINGS).write_text(limit(999))
    failed = run(1)
    assert comparable(failed["judge"]) == comparable(full(tmp_path))
    assert changes(failed)[0][0] == "example"
    (tmp_path / SETTINGS).write_text(limit(1100))
    assert ("finding", "new", "post.clear/P") in changes(run())


def test_watch_notices_a_table_even_without_jobs(tmp_path: Path) -> None:
    park(tmp_path)
    command: list[str | Path] = [LOX, "watch", RULE, PARK, "--map", MAP, "--once"]

    def run(**tables: Any) -> Record:
        (tmp_path / MAP).write_text(json.dumps({"crs": "OGC:CRS84", **tables}))
        return dict(json.loads(subprocess.check_output([*command, "--json"], cwd=tmp_path)))

    empty = run(post=[])
    assert "missing_tables" not in empty["judge"]
    absent = run()
    assert comparable(absent["judge"]) == comparable(full(tmp_path))
    assert absent["judge"]["missing_tables"] == {"post": ["post.clear"]}
    assert changes(absent) == [("missing_table", "new", "post")]
    assert "post.clear" in watch._text(absent, absent["diff"])
    assert not changes(run())
    assert changes(run(post=[])) == [("missing_table", "gone", "post")]


def test_escaped_repeated_keys_and_gaps(tmp_path: Path) -> None:
    source = PARK / "rules/post_near.py"
    park(tmp_path, source)
    shutil.copyfile(PARK / "say-more.json", tmp_path / MAP)
    with watching(tmp_path, source) as answer:
        a = answer()
        key = "post.near/S%23%25%2F%40/P"
        assert changes(a).count(("finding", "new", key)) == 3
        data = json.loads((tmp_path / MAP).read_text())
        data["slide"][0]["posts"].pop()
        swap(tmp_path / MAP, json.dumps(data))
        assert changes(answer()).count(("finding", "gone", key)) == 1
        swap(tmp_path / MAP, MAP.read_text())
        gap = "post.near/L/R"
        assert ("gap", "new", gap) in changes(answer())
        data = json.loads(MAP.read_text())
        data["slide"][3]["age_group"] = "toddlers"
        swap(tmp_path / MAP, json.dumps(data))
        turned = changes(answer())
        assert ("gap", "gone", gap) in turned and ("finding", "new", gap) in turned


@pytest.mark.parametrize("origin", ["post", "post.place()"])
def test_reuse_and_invalidation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str) -> None:
    monkeypatch.chdir(tmp_path)
    source = PARK / "rules/post_gap.py"
    source.parent.mkdir(parents=True)
    settings = source.with_suffix(".toml")
    settings.write_text('severity = "error"\nmin_room_mm = "passage_mm"\n')

    def schema(shared_mm: int) -> str:
        return f"""
name = "park"
version = 2
crs = "OGC:CRS84"
[shared]
passage_mm = {{ of = "Length", value = {shared_mm}, range = [500, 2000], why = "Walking space" }}
[kind.Post]
about = "A post."
[kind.Post.geometry]
holds = "point"
required = true
about = "Centre of the post."
"""

    def write_rule(diameter_mm: int) -> None:
        source.write_text(f'''from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from tests.park.kinds import Post


@rule("post.gap", version=1, limit=AtLeast("min_room_mm", Length), reach=meters(3), horizon=meters(3))
def post_gap(post: Post) -> Measured:
    """Leave walking space between posts."""
    for other in near(Post, post, meters(3)):
        return Measured({origin}.distance_to(other) - mm({diameter_mm}))
    return Measured.nothing()


EXAMPLES = [
    Example("Alone", [draw(Post, "P", [(0, 0)])]),
    Example(
        "Close posts",
        [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0, 0.5)])],
        fails("P", mm({500 - diameter_mm}), at=(0, 0)),
        fails("Q", mm({500 - diameter_mm}), at=(0, 0.5)),
    ),
]
''')

    def move_post(lat_ndeg: int) -> None:
        posts = [dict(id="P", geometry=[0, 0]), dict(id="Q", geometry=[0, lat_ndeg])]
        MAP.write_text(json.dumps(dict(crs="OGC:CRS84", post=posts)))

    SCHEMA.write_text(schema(1500))
    write_rule(10)
    move_post(12000)  # Centres about 1327 mm apart.
    profile = Path("busy.toml")
    profile.write_text("")
    before = core.selected()
    session = watch._Watch(tmp_path / "work", source, MAP, profile)
    (tmp_path / "work").mkdir()
    reads = opens = 0
    read, edit = Path.read_text, core.edit

    def read_text(path: Path, *args: Any, **kwargs: Any) -> str:
        nonlocal reads
        reads += int(path == MAP)
        return read(path, *args, **kwargs)

    def load(data: str) -> tuple[list[int], list[int]]:
        nonlocal opens
        opens += 1
        return edit(data)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(core, "edit", load)

    def check(calls: int, findings: int) -> None:
        result = session.evaluate(session.inputs())
        assert comparable(result["judge"]) == comparable(full(tmp_path, "--profile", str(profile)))
        assert not result["judge"]["stopped"]
        assert len(result["judge"]["findings"]) == findings
        assert result["calls"] == calls

    try:
        check(calls=2, findings=2)
        profile.write_text('[shared]\nversion=2\nwhy="Narrow path"\npassage_mm=1000\n')
        check(calls=0, findings=0)
        SCHEMA.write_text(schema(1400))
        check(calls=2, findings=0)
        settings.write_text(limit(1300))
        check(calls=0, findings=0)
        write_rule(100)
        check(calls=2, findings=2)
        assert (reads, opens) == (1, 1)
        SCHEMA.write_text(schema(1400) + '[kind.Post.painted]\nholds = "bool"\nabout = "Painted post."\n')
        check(calls=2, findings=2)
        assert (reads, opens) == (1, 2)
        move_post(15000)  # Now about 1659 mm apart.
        check(calls=2, findings=0)
        assert (reads, opens) == (2, 3)
    finally:
        if session.opened is not None:
            core.drop_map(session.opened)
        core.select(before)


@pytest.mark.parametrize("structured", [False, True])
def test_save_during_judging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], structured: bool
) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    elapsed = 0.0
    diff = watch._diff

    def tick(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds
        if elapsed >= 5:
            raise KeyboardInterrupt

    def save(last: Record, result: Record) -> list[Record]:
        # Save while watch compares the findings, twice, then let the third answer through.
        mm = result["judge"]["findings"][0]["limit"]["value"]
        if mm > 1250:
            tick(1)
            swap(SETTINGS, limit(mm - 125))
        return diff(last, result)

    monkeypatch.setattr(watch, "time", SimpleNamespace(sleep=tick, monotonic=lambda: elapsed))
    monkeypatch.setattr(watch, "_diff", save)
    args = Namespace(rule=RULE, use=PARK, map=MAP, profile=None, once=False, json=True)
    if structured:
        args.structured = True
    assert watch.run(args) == 130
    out, err = capsys.readouterr()
    reply = json.loads(out)
    assert ("cli" in reply) == structured
    assert reply["judge"]["findings"][0]["limit"]["value"] == 1250
    assert ("finding", "new", "post.clear/P") in changes(reply)
    assert "behind" in err


def test_save_paused_after_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    # The writer pauses for three polls, then later leaves the file empty.
    # Advance the watch clock through every edit, however long the build takes.
    edits = [(2, ""), (5, limit(1250)), (10, "")]
    elapsed = 0.0

    def tick(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds
        while edits and edits[0][0] * watch.POLL <= elapsed:
            SETTINGS.write_text(edits.pop(0)[1])
        if elapsed >= 20 * watch.POLL:
            raise KeyboardInterrupt

    monkeypatch.setattr(watch, "time", SimpleNamespace(sleep=tick, monotonic=lambda: elapsed))
    args = Namespace(rule=RULE, use=PARK, map=MAP, profile=None, once=False, json=True)
    assert watch.run(args) == 130
    first, saved, empty = map(json.loads, capsys.readouterr().out.splitlines())
    assert first["calls"] == 4
    assert saved["judge"]["findings"][0]["limit"]["value"] == 1250
    assert "min_room_mm" in empty["build"]["error"]


def test_a_burst_gets_one_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    # The live burst below can be split on a busy machine. Here each poll meets another save.
    edits = [limit(value) for value in range(1300, 1310)]
    idle = 0

    def tick(_: float) -> None:
        nonlocal idle
        if edits:
            swap(SETTINGS, edits.pop(0))
        elif (idle := idle + 1) == 20:
            raise KeyboardInterrupt

    monkeypatch.setattr(watch, "time", SimpleNamespace(sleep=tick, monotonic=lambda: 0.0))
    args = Namespace(rule=RULE, use=PARK, map=MAP, profile=None, once=False, json=True)
    assert watch.run(args) == 130
    [only] = map(json.loads, capsys.readouterr().out.splitlines())
    assert only["judge"]["findings"][0]["limit"]["value"] == 1309


def test_burst_replace_and_branch(tmp_path: Path) -> None:
    park(tmp_path)

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=Park", "-c", "user.email=park@example.invalid", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q", "-b", "first")
    for i in range(40):
        (tmp_path / RULE.parent / f"post_{i}.py").write_text("# Post\n")
    git("add", ".")
    git("commit", "-qm", "Posts")
    git("switch", "-qc", "second")
    for i in range(40):
        (tmp_path / RULE.parent / f"post_{i}.py").write_text("# Post near a slide\n")
    (tmp_path / SETTINGS).write_text(limit(1250))
    git("commit", "-qam", "Move the posts")
    with watching(tmp_path) as answer:
        assert answer()["calls"] == 4
        edits = range(1300, 1310)
        for value in edits:
            swap(tmp_path / SETTINGS, limit(value))
        assert answer(edits)["judge"]["findings"][0]["limit"]["value"] == 1309
        swap(tmp_path / SETTINGS, limit(1250))
        assert answer()["judge"]["findings"][0]["limit"]["value"] == 1250
        git("switch", "-q", "first")
        assert answer()["judge"]["findings"][0]["limit"]["value"] == 1500
        swap(tmp_path / RULE, "def broken(")
        assert "error" in answer()["build"]
        swap(tmp_path / RULE, RULE.read_text())
        assert not answer()["diff"]
    assert not (tmp_path / "target").exists()
    assert not (tmp_path / PARK / "kinds.py").exists()
    assert not list(tmp_path.rglob("*.pyc"))


def test_input_edit_cannot_reuse_readings(tmp_path: Path) -> None:
    source = PARK / "rules/chute_run.py"
    park(tmp_path, source)
    shutil.copyfile(PARK / "rides.json", tmp_path / MAP)
    with watching(tmp_path, source) as answer:
        first = answer()
        assert first["calls"] > 0
        override = tmp_path / "target/try" / PARK / "chute_run.toml"
        override.parent.mkdir(parents=True)
        settings = source.with_suffix(".toml").read_text()
        swap(override, settings.replace("value = 300", "value = 310"))
        next_limit = answer()
        assert next_limit["calls"] == 0 and comparable(next_limit["judge"]) == comparable(full(tmp_path))
        swap(override, settings.replace("value = 1000", "value = 600"))
        next_input = answer()
        assert next_input["calls"] == first["calls"] and comparable(next_input["judge"]) == comparable(full(tmp_path))
        assert any(item["key"] == "chute.run/h" for item in next_input["judge"]["findings"])


def test_interrupt_build(tmp_path: Path) -> None:
    park(tmp_path)
    (tmp_path / RULE).write_text(
        'import os, time\nfrom pathlib import Path\nPath("worker").write_text(str(os.getpid()))\ntime.sleep(60)\n'
    )
    with watching(tmp_path) as answer:
        started = (tmp_path / "scratch").glob
        while not any(file.stat().st_size for file in started("lox_watch_*/source/worker")):
            # The first answer needs the build, so an answer now means that it never ran.
            assert not select.select([answer.fd], [], [], 0.05)[0], "did not start the private build"
        [worker] = started("lox_watch_*/source/worker")
        pid = int(worker.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def apply(previous: Record, observed: Record) -> None:
    """Applying all printed events must recover each exact occurrence."""
    for trial in (True, False):
        for kind, name in (("finding", "findings"), ("gap", "gaps"), ("stopped", "stopped")):
            records = list((previous["tried"] if trial else previous)[name])
            for event in observed["diff"]:
                if (event["trial"], event["kind"]) == (trial, kind):
                    if "before" in event:
                        records.remove(event["before"])
                    if "after" in event:
                        records.append(event["after"])
            judge = observed["judge"]
            expected = (judge["tried"] if trial else judge)[name]
            assert sorted(map(str, records)) == sorted(map(str, expected))


def languages() -> None:
    """Compare the full native report after every edit, including stopped and trial rules."""
    with TemporaryDirectory() as temp:
        root, oracle = (Path(temp) / name for name in ("author", "oracle"))
        for copy in (root, oracle):
            for filename in (
                "Makefile",
                "Cargo.toml",
                "Cargo.lock",
                "rust-toolchain.toml",
                "tsconfig.json",
                "package.json",
                "pnpm-lock.yaml",
            ):
                copy.mkdir(exist_ok=True)
                shutil.copy2(filename, copy / filename)
            for folder in (
                "cli",
                "engine",
                "schema",
                "compiler",
                "digest",
                "profile",
                "host",
                "python",
                "rust",
                "loxodrome-rs",
                "example/playground",
                "tests/park",
                "tests/survey",
                "tests/notices",
                "tests/frozen",
                "typescript",
            ):
                shutil.copytree(
                    folder,
                    copy / folder,
                    ignore=shutil.ignore_patterns("__pycache__", "*.wasm", "kinds.py", "kinds.ts"),
                )
            shutil.copytree("node_modules", copy / "node_modules", symlinks=True)
            (copy / "node_modules/.modules.yaml").touch()
            shutil.rmtree(copy / PARK / "rules")
            lib = copy / PARK / "lib.rs"
            lib.write_text(
                lib.read_text().split("loxodrome_rules::rules!(")[0] + "loxodrome_rules::rules!(post_clear);\n}\n"
            )
        for suffix in ("py", "rs", "ts"):
            rng = random.Random(517)
            source = RULE.with_suffix("." + suffix)
            for copy in (root, oracle):
                park(copy, source)
            with watching(root, source) as answer:
                first = answer()
                assert first.get("calls") == 4, first
                previous = first["judge"]
                reused = 0
                for i in range(100):
                    if i in (10, 54):
                        path = source
                        # Exercise both distance words without moving a search boundary past an example.
                        text = source.read_text()
                        if i == 10:
                            text = text.replace("post.distance", "place.distance")
                        assert text != (root / path).read_text()
                    elif i in (22, 72):
                        path = SCHEMA
                        text = SCHEMA.read_text().replace("value = 1500", f"value = {rng.randint(1100, 1599)}")
                    elif i % 5 == 0:
                        path = MAP
                        data = json.loads(MAP.read_text())
                        for frame in data["slide"][:3]:
                            y = rng.randint(-17000, 17000)
                            frame["geometry"] = [[-10000, y], [10000, y]]
                            if rng.random() < 0.2:
                                del frame["posts"]
                        data["post"][0]["id"] = "P%@/#"
                        text = json.dumps(data)
                    else:
                        path = SETTINGS
                        text = limit(rng.randint(950, 1650))
                        if i in (21, 71):
                            text = SETTINGS.read_text()
                        if rng.random() < 0.15:
                            text += "trial = true\n"
                    for copy in (root, oracle):
                        swap(copy / path, text)
                    observed = answer()
                    assert "judge" in observed, (suffix, i, observed)
                    expected = full(oracle, "--make")
                    assert comparable(observed["judge"]) == comparable(expected), (suffix, i, text, observed, expected)
                    if path == source:
                        assert observed["calls"] == 4, (suffix, i, observed)
                    apply(previous, observed)
                    previous = expected
                    reused += int(
                        observed["calls"] == 0 and not expected["stopped"] and not expected["tried"]["stopped"]
                    )
                    if i % 25 == 24:
                        print(suffix, i + 1, "saves matched", flush=True)
                assert reused >= 45, reused
            for copy in (root, oracle):
                (copy / source).unlink()

        source = PARK / "rules/post_rope.py"
        for copy in (root, oracle):
            park(copy, source)
        with watching(root, source) as answer:
            assert comparable(answer()["judge"]) == comparable(full(oracle, "--make"))
            for copy in (root, oracle):
                code = copy / PARK / "measures/lib.rs"
                swap(
                    code,
                    code.read_text().replace("AnyLine::through(places)", "places.reverse(); AnyLine::through(places)"),
                )
            changed = answer()
            assert comparable(changed["judge"]) == comparable(full(oracle, "--make"))
            assert changed["judge"]["stopped"]


if __name__ == "__main__":
    # As in conftest.py, for a script that starts this with &.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    languages()
