"""Measure actual native workloads for the three proposals, without changing the engine."""

import json
import platform
import shutil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from loxodrome.rules import core

from .today import HERE, OUT, PARK, RULE, _command, stamp

# Omit rules requiring bespoke Wasm measurements and three walk checks.
OMIT = {
    "chute_drops",
    "post_rope",
    "post_strip",
    "slide_late",
    "slide_total",
    "walk_outline",
    "walk_pace",
    "walk_sideways",
}


def _catalogue() -> dict[str, tuple[bytes, bytes]]:
    with TemporaryDirectory(dir=OUT) as folder:
        root = Path(folder)
        shutil.copy(PARK / "schema.toml", root)
        rules = root / "rules"
        rules.mkdir()
        for file in sorted((PARK / "rules").glob("*.py")):
            if file.stem in OMIT:
                continue
            (rules / file.name).write_text(file.read_text().replace("tests.park.kinds", "kinds"))
            if file.with_suffix(".toml").exists():
                shutil.copy(file.with_suffix(".toml"), rules)
        _command(root, ["lox", "compile", ".", "--out", "built"], 0)
        pairs = {}
        for file in sorted((root / "built").glob("*.wasm")):
            module = file.read_bytes()
            name = json.loads(core.rule_section(module))["rule"]["id"]
            pairs[name] = stamp(module, version=1, trial=False), stamp(module, version=2, trial=False)
        assert len(pairs) == 32 and RULE in pairs
        pairs[RULE] = (OUT / "v1.wasm").read_bytes(), (OUT / "v2.wasm").read_bytes()
        return pairs


def _survey() -> str:
    data = json.loads((HERE / "map.json").read_text())
    # Keep IDs unique across the park drawings.
    chutes = json.loads((PARK / "chutes.json").read_text())
    for chute in chutes["chute"]:
        chute["id"] = "ride-" + chute["id"]
    data.update(chutes)
    walks = json.loads((PARK / "walks.json").read_text())
    data.update(walk=walks["walk"][:2], kerb=walks["kerb"][:4])
    data["permit"] = [{"id": "unsigned", "signed": False}]
    data["net"] = [{"id": "N", "geometry": [[0, 0], [0, 9000]], "posts": ["P"]}]
    return json.dumps(data)


def _judge(schema: str, rows: str, modules: list[bytes]) -> str:
    builds: list[tuple[str, bytes, str | None, str]] = [(f"{i}.wasm", body, None, "") for i, body in enumerate(modules)]
    run = core.Kept.capture(schema, "", "", True, builds, rows)
    code, raw = run.output(False)
    assert code == 4, raw
    return raw


def main() -> None:
    """Measure load, examples, map and output on identical in-memory inputs."""
    pairs = _catalogue()
    schema = (OUT / "schema.json").read_text()
    rows = _survey()
    west, east = ([pair[index] for pair in pairs.values()] for index in (0, 1))
    aliases = [
        stamp(module, id=f"{key}@{v}", trial=v == 2)
        for key, pair in pairs.items()
        for v, module in enumerate(pair, start=1)
    ]
    modes = {
        "v1 only": [west],
        "qualified + trial": [aliases],
        "chooser (east map)": [east],
        "lock + shadow": [west, east],
    }
    samples: dict[str, list[float]] = {name: [] for name in modes}
    print(platform.machine(), platform.python_version(), "map bytes", len(rows.encode()))
    for i in range(10):
        for name in list(modes)[:: -1 if i % 2 else 1]:
            start = perf_counter_ns()
            reports = [_judge(schema, rows, modules) for modules in modes[name]]
            elapsed = (perf_counter_ns() - start) / 1e6
            for report, modules in zip(reports, modes[name], strict=True):
                out = json.loads(report)
                assert not (out["problems"] or out["stopped"] or out["tried"]["stopped"]), out
                assert not out.get("missing_tables") and len(out["builds"]) == len(modules)
                assert all(not f["rule"].startswith("schema.") for f in out["findings"])
                if modules is aliases:
                    assert all(f["rule"].endswith("@1") for f in out["findings"])
                    assert all(f["rule"].endswith("@2") for f in out["tried"]["findings"])
                    assert any(f["key"].startswith("post.near%402/") for f in out["tried"]["findings"])
            if i == 0:
                loaded = sum(len(m) for batch in modes[name] for m in batch)
                disk = loaded + (sum(map(len, west)) if name.startswith("chooser") else 0)
                print(name, "stored", disk, "loaded", loaded, "JSON", sum(len(r.encode()) for r in reports))
            else:
                samples[name].append(elapsed)
    for name, times in samples.items():
        print(name, "median ms", round(median(times), 1), "samples", [round(t, 2) for t in times])


if __name__ == "__main__":
    main()
