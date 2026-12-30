"""Run uv run --locked python -m tests.test_watch_edits for 3,000 live saves against fresh processes."""

import json
import os
import py_compile
import random
import re
import select
import signal
import subprocess
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core

from tests.test_watch import LOX, MAP, PARK, RULE, SCHEMA, Record, park

PROFILE = Path("busy.toml")
DEPENDENCIES = ["helper", "retarget", "config", "optional", "package", "outside", "replace helper"]


def _environment(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    site = root.parent / "site-packages"
    if site.is_dir():
        extra = env.get("PYTHONPATH")
        env["PYTHONPATH"] = os.pathsep.join([str(site), extra]) if extra else str(site)
    return env


@contextmanager
def _watch(root: Path, source: Path, *, data: bytes | None = None) -> Iterator[subprocess.Popen[bytes]]:
    park(root, source)
    if data is not None:
        (root / MAP).write_bytes(data)
    (root / PROFILE).write_text("")
    command: list[str | Path] = [LOX, "watch", source, "--json", "--map", MAP, "--profile", PROFILE]
    with subprocess.Popen(command, cwd=root, env=_environment(root), stdout=subprocess.PIPE) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(20) == 130


def _answer(proc: subprocess.Popen[bytes]) -> bytes:
    assert proc.stdout and select.select([proc.stdout], [], [], 30)[0], "watch missed a save"
    line = proc.stdout.readline()
    assert line, proc.poll()
    return line


def _verdict(line: bytes) -> bytes:
    # Only the count of calls made this turn may differ. Keep the exact JSON
    # including digests, order, duplicate keys, example failures and the diff.
    calls = json.loads(line).get("calls")
    if calls is None:
        return line
    return line.replace(f', "calls": {calls}, "diff": '.encode(), b', "diff": ', 1)


def _compare(root: Path, proc: subprocess.Popen[bytes], turn: str) -> tuple[Record, int]:
    live = _answer(proc)
    # --once saves just the last successful comparison point, separate from
    # the live one. A new process must build, open, index and judge afresh.
    assert isinstance(proc.args, list)
    fresh = subprocess.run([*proc.args, "--once"], cwd=root, env=_environment(root), capture_output=True, timeout=30)
    assert fresh.returncode in (0, 1, 2, 3) and fresh.stdout, (turn, fresh.stderr)
    a, b = _verdict(live), _verdict(fresh.stdout)
    if a != b:
        i = len(os.path.commonprefix([a, b]))
        raise AssertionError(f"{turn} at byte {i}\nwatch {a[i : i + 300]!r}\nfresh {b[i : i + 300]!r}")
    return dict(json.loads(live)), json.loads(fresh.stdout).get("calls", 0)


def _rows() -> Record:
    # Space pairs well apart. Most edits touch only one or two searches.
    posts, slides = [], []
    for i in range(25):
        x = i * 100_000
        posts.append(dict(id=f"P/{i}", geometry=[x, 0], age_group=None))
        slides.append(
            dict(id=f"S@{i}", geometry=[[x - 5000, 13000], [x + 5000, 13000]], posts=[f"P/{i}"], age_group=None)
        )
    return dict(crs="OGC:CRS84", post=posts, slide=slides, net=[])


def _move(root: Path, rows: Record, rng: random.Random) -> Iterator[str]:
    posts, slides = rows["post"], rows["slide"]
    # Most turns leave ids and order alone. Others replace a table,
    # invalidate a reverse link or move into a previously empty search.
    for _ in range(rng.randrange(8, 24)):
        post, slide = rng.choice(posts), rng.choice(slides)
        x = rng.choice(posts)["geometry"][0]
        change = rng.choice(("move slide", "move post", "link", "group", "links"))
        if change == "move slide":
            y = rng.randint(-21000, 21000)
            slide["geometry"] = [[x - 5000, y], [x + 5000, y]]
        elif change == "move post":
            post["geometry"] = [x + rng.randint(-3000, 3000), rng.randint(-5000, 5000)]
        elif change == "group":
            row = rng.choice([slide, post])
            row["age_group"] = rng.choice([value for value in [None, "toddlers", "all"] if value != row["age_group"]])
        else:
            target = rng.choice([p["id"] for p in posts if p["id"] not in slide["posts"]])
            slide["posts"] = [target] * (1 if change == "link" else rng.randint(2, 4))
        (root / MAP).write_text(json.dumps(rows))
        yield change

    slide = rng.choice(slides)
    links = slide.pop("posts")
    (root / MAP).write_text(json.dumps(rows))
    yield "missing link"
    slide["posts"] = links
    (root / MAP).write_text(json.dumps(rows))
    yield "restore link"


def _prepare(root: Path) -> None:
    # Change an installed package without touching the checkout. Leave a real
    # timestamp-based pyc for a same-length upgrade with its mtime restored.
    installed = root.parent / "site-packages/pavilions/__init__.py"
    installed.parent.mkdir(parents=True)
    installed.write_text("PAVILIONS = 1\n")
    py_compile.compile(str(installed), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)

    # This is neither in the checkout nor on the Python search path.
    ponds = root.parent / "water/ponds"
    ponds.parent.mkdir()
    ponds.write_text("1")
    plants = root / "plants"
    plants.mkdir(parents=True)
    (plants / "__init__.py").write_text("")
    (plants / "defaults.json").write_text('{"trees": 1}')
    (plants / "trees.py").write_text(
        "import json\nfrom pathlib import Path\n"
        'TREES = json.loads(Path(__file__).with_name("defaults.json").read_text())["trees"]\n'
    )
    for name, level in [("oak", 1), ("elm", 2)]:
        (plants / f"{name}.py").write_text(f"LEVEL = {level}\n")
    (root / PARK).mkdir(parents=True)
    (root / PARK / "shade.py").symlink_to(plants / "oak.py")
    # Type information is available even when the optional packages aren't.
    (plants / "constants.pyi").write_text("BEDS: int\n")
    (root / "pavilions.pyi").write_text("PAVILIONS: int\n")
    (plants / "helpers.py").write_text(
        "from pathlib import Path\n"
        "from tests.park.shade import LEVEL\n"
        "from plants.trees import TREES\n"
        "try:\n    from plants.constants import BEDS\nexcept ImportError:\n    BEDS = 0\n"
        "try:\n    from pavilions import PAVILIONS\nexcept ImportError:\n    PAVILIONS = 0\n"
        f"PONDS = int(Path({str(ponds)!r}).read_text())\n"
        "REVISION = 10000 * LEVEL + 1000 * TREES + 100 * BEDS + 10 * PAVILIONS + PONDS\n"
    )


def _revision(root: Path) -> int:
    # A stale import shared by both processes would also compare equal.
    # Each file supplies one digit, with zero for a missing optional module.
    def number(path: Path) -> int:
        return int(path.read_text().split("=")[1]) if path.exists() else 0

    level = number(root / PARK / "shade.py")
    trees = json.loads((root / "plants/defaults.json").read_bytes())["trees"]
    beds = number(root / "plants/constants.py")
    installed = number(root.parent / "site-packages/pavilions/__init__.py")
    ponds = int((root.parent / "water/ponds").read_text())
    return int(f"{level}{trees}{beds}{installed}{ponds}")


def _replace(root: Path, path: Path, text: str) -> None:
    # Simulate a same-second editor save with a different inode and the
    # exact previous size and timestamp, even on slow test machines.
    original = path.stat()
    pending = root.parent / "saving"
    pending.write_text(text)
    assert pending.stat().st_size == original.st_size
    os.utime(pending, ns=(original.st_atime_ns, original.st_mtime_ns))
    pending.replace(path)


def _dependency(root: Path, what: str, rng: random.Random) -> str:
    shade = root / PARK / "shade.py"
    plants = root / "plants"
    if what == "retarget":
        target = "oak.py" if shade.readlink().name == "elm.py" else "elm.py"
        replacement = root.parent / "next"
        replacement.symlink_to(plants / target)
        replacement.replace(shade)
        return what
    if what == "optional":
        constants = plants / "constants.py"
        if constants.exists():
            constants.unlink()
        else:
            constants.write_text(f"BEDS = {rng.randint(1, 9)}\n")
        return what
    if what == "package":
        path = root.parent / "site-packages/pavilions/__init__.py"
        if not path.exists():
            path.write_text(f"PAVILIONS = {rng.randint(1, 9)}\n")
            return "install"
        if rng.randrange(3) == 0:
            path.unlink()
            return "uninstall"
    elif what in ("helper", "replace helper"):
        path = shade.resolve()
    elif what == "outside":
        path = root.parent / "water/ponds"
    else:
        path = plants / "defaults.json"
    stat = path.stat()
    text = path.read_text()
    # Keep the two link targets distinct in every edition.
    used = text
    if what in ("helper", "replace helper"):
        used += (plants / ("oak.py" if path.name == "elm.py" else "elm.py")).read_text()
    digit = rng.choice([d for d in "123456789" if d not in used])
    changed = re.sub(r"\d", digit, text)
    if what in ("replace helper", "outside"):
        _replace(root, path, changed)
    else:
        path.write_text(changed)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    return what


def _edits(root: Path, source: Path, rng: random.Random, dependencies: bool) -> Iterator[str]:
    rule = source.read_text()
    settings = source.with_suffix(".toml")
    name = source.stem.replace("_", ".")
    file = root / source
    if dependencies:
        rule = "from plants.helpers import REVISION\n" + re.sub(
            r'Example\(\s*"[^"]+"', "Example(str(REVISION)", rule, count=1
        )
        file.write_text(rule)
        yield "imports"
    rows = _rows()
    slides = rows["slide"]
    (root / MAP).write_text(json.dumps(rows))
    yield "draw"
    while True:
        if dependencies:
            for what in rng.sample(DEPENDENCIES, len(DEPENDENCIES)):
                yield _dependency(root, what, rng)
        yield from _move(root, rows, rng)
        scenarios = [
            "row",
            "refused",
            "broken",
            "gone",
            "rename",
            "id",
            "settings",
            "profile",
            "schema",
            "source",
            "replace rule",
        ]
        rng.shuffle(scenarios)
        for what in scenarios:
            if what == "row":
                extra = dict(rng.choice(slides), id="N#%")
                slides.insert(rng.randrange(len(slides)), extra)
                (root / MAP).write_text(json.dumps(rows))
                yield "add"
                slides.remove(extra)
                (root / MAP).write_text(json.dumps(rows))
                yield "remove"
            elif what == "refused":
                (root / MAP).write_text(rng.choice(['{"crs":"bad"}', '{"crs":"OGC:CRS84","slide":[]}']))
                yield "refused or absent"
                (root / MAP).write_text(json.dumps(rows))
                yield "restore map"
            elif what == "profile":
                mm = rng.randint(900, 1900)
                (root / PROFILE).write_text(f'[shared]\nversion=2\nwhy="Extra space"\npassage_mm={mm}\n')
                yield what
            elif what == "settings":
                # The failed build between two different settings must
                # neither publish old Wasm nor discard the last good diff.
                (root / settings).write_text("trial = [")
                yield "broken settings"
                (root / settings).write_text("trial = true\n" + settings.read_text())
                yield what
                (root / settings).write_text(settings.read_text())
                yield "active"
            elif what == "schema":
                schema = SCHEMA.read_text().replace("value = 1500", f"value = {rng.randint(1400, 1499)}")
                if rng.getrandbits(1):
                    schema += '\n[kind.Post.painted]\nholds = "yes or no"\nabout = "Painted"\n'
                (root / SCHEMA).write_text(schema)
                yield what
                (root / SCHEMA).write_text(SCHEMA.read_text())
                yield "restore schema"
            else:
                if what == "gone":
                    file.unlink()
                elif what == "rename":
                    file.rename(file.with_name("moved.py"))
                elif what == "broken":
                    file.write_text("def unfinished(")
                elif what == "id":
                    file.write_text(rule.replace(name, "post.test"))
                elif what == "replace rule":
                    version = rng.randint(6, 9)
                    _replace(root, file, re.sub(r"version=\d+", f"version={version}", rule, count=1))
                else:
                    edits = {
                        "post.clear": ("mm(300)", "mm(299)"),
                        "post.near": ("post.place().distance_to(frame)", "post.distance_to(frame)"),
                        "post.room": ("post.distance_to(frame)", "post.place().distance_to(frame)"),
                        "post.load": ("count += 1", "count += 2"),
                    }
                    file.write_text(rule.replace(*edits[name]))
                yield what
                if what == "rename":
                    file.with_name("moved.py").rename(file)
                else:
                    file.write_text(rule)
                yield "mend"


def _run(source: Path, turns: int, seed: int, dependencies: bool) -> Counter[str]:
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "park"
        if dependencies:
            _prepare(root)
        counts: Counter[str] = Counter()
        with _watch(root, source) as proc:
            assert _compare(root, proc, "start")[0]["calls"]
            saves = _edits(root, source, random.Random(seed), dependencies)
            for i in range(turns):
                change = next(saves)
                result, calls = _compare(root, proc, f"{source} {seed=} save {i + 1} ({change})")
                counts[change] += 1
                if (i + 1) % 100 == 0:
                    print(f"{source} matched {i + 1} saves", flush=True)
                if dependencies and "calls" in result:
                    assert result["calls"] == calls
                if change.startswith("move") and 0 < result["calls"] < calls:
                    counts["partial moves"] += 1
                if change in ("gone", "rename", "broken", "broken settings"):
                    assert "error" in result["build"]
                elif change != "refused or absent":
                    assert not result["judge"]["problems"]
                    build = result["judge"]["builds"][result["build"]["rule"]]
                    assert build["source"] == core.digest((root / source).read_bytes())
                    if dependencies:
                        assert str(_revision(root)) in result["examples"]
        return counts


def test_live_bytes() -> None:
    counts = _run(RULE, turns=16, seed=43, dependencies=True)
    assert counts["partial moves"] == 0
    assert all(counts[k] for k in ["package", "outside", "replace helper"])


def test_duplicate_link_changes_the_count_but_not_the_neighbours(tmp_path: Path) -> None:
    rows = _rows()
    with _watch(tmp_path, RULE.with_name("post_entries.py"), data=json.dumps(rows).encode()) as proc:
        _compare(tmp_path, proc, "one mounting")
        for count in (2, 1):
            rows["slide"][0]["posts"] = ["P/0"] * count
            (tmp_path / MAP).write_text(json.dumps(rows))
            result, calls = _compare(tmp_path, proc, f"{count} mountings")
            assert len(result["judge"]["findings"]) == count - 1 and 0 < result["calls"] < calls


def test_helper_and_budget(tmp_path: Path) -> None:
    helper = tmp_path / PARK / "helpers.py"
    helper.parent.mkdir(parents=True)
    helper.write_text("REVISION = 5\n")
    with _watch(tmp_path, RULE) as proc:
        _compare(tmp_path, proc, "start")
        rule = "from tests.park.helpers import REVISION\n" + RULE.read_text().replace("version=5", "version=REVISION")
        (tmp_path / RULE).write_text(rule)
        _compare(tmp_path, proc, "import")
        for version in [6, 5]:
            helper.write_text(f"REVISION = {version}\n")
            changed, _ = _compare(tmp_path, proc, "helper")
            assert changed["judge"]["builds"]["post.clear"]["version"] == version
        budgets = tmp_path / PARK / "budgets.toml"
        budgets.write_text('["post.clear"]\ntimes = 2\nwhy = "Check every slide"\n')
        raised, _ = _compare(tmp_path, proc, "budget")
        assert raised["judge"]["builds"] != changed["judge"]["builds"]
        budgets.unlink()
        _compare(tmp_path, proc, "restore budget")


def test_superseded_save_and_killed_build(tmp_path: Path) -> None:
    root = tmp_path / "project"
    with _watch(root, RULE) as proc:
        _compare(root, proc, "start")
        for kill in [False, True]:
            marker = tmp_path / f"waiting-{kill}"
            file = root / RULE
            file.write_text(
                f"import os, time\nfrom pathlib import Path\nmarker = Path({str(marker)!r})\n"
                "marker.write_text(str(os.getpid()))\nwhile marker.exists():\n    time.sleep(0.01)\n"
            )
            for _ in range(500):
                if marker.exists() and marker.stat().st_size:
                    break
                time.sleep(0.02)
            pid = int(marker.read_text())
            assert pid != proc.pid
            if kill:
                os.kill(pid, signal.SIGKILL)
                assert "error" in json.loads(_answer(proc))["build"]
            file.write_text(RULE.read_text().replace("version=5", f"version={6 + int(kill)}"))
            marker.unlink()
            _compare(root, proc, "recover" if kill else "supersede")


def test_unrelated_install_does_not_queue_an_old_answer(tmp_path: Path) -> None:
    root = tmp_path / "park"
    external = tmp_path / "site-packages"
    external.mkdir()
    unrelated = external / "pavilion.py"
    unrelated.write_text("TREES = 3\n")
    with _watch(root, RULE) as proc:
        _compare(root, proc, "start")
        unrelated.write_text("TREES = 4\n")
        assert proc.stdout and not select.select([proc.stdout], [], [], 2)[0]
        settings = RULE.with_suffix(".toml")
        (root / settings).write_text("trial = true\n" + settings.read_text())
        changed, _ = _compare(root, proc, "trial")
        assert changed["judge"]["tried"]["findings"]


if __name__ == "__main__":
    # Keep half the watches on ordinary park rules with no extra import
    # path. The other two also change packages and external data.
    test = [("post_clear", False), ("post_load", True), ("post_near", True), ("post_room", False)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(_run, PARK / f"rules/{name}.py", 750, 42 + i, deps) for i, (name, deps) in enumerate(test)]
        counts = sum((job.result() for job in jobs), Counter())
        partial = counts.pop("partial moves", 0)
        assert partial > 0
        assert all(counts[k] for k in [*DEPENDENCIES, "install", "uninstall", "replace rule", "broken settings"])
        print(f"{counts.total()} matching saves, {partial} moves judged in part", counts)
