"""Compare the park engine to a disposable detached checkout of main."""

import argparse
import statistics
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE = Path("engine/examples/geometry_cost.rs")


def baseline(main: Path) -> None:
    """Adapt only the benchmark's input generator and two public accessors to main."""
    code = (ROOT / PROBE).read_text()
    for new, old in [
        ('"crs":"OGC:CRS84",', ""),
        ('"geometry":[[0,{i},800],[10000,{i},-1]]', '"at":[[{i},0],[{i},10000]],"heights_mm":[800,-1]'),
        ('"geometry":[[0,{i}],[10000,{i}]]', '"at":[[{i},0],[{i},10000]]'),
        ("map.geometry(thing, 0)", "loxodrome_engine::measure::length_um(&map,thing)"),
        ("line.length_um()", "line"),
        ("line.height_um(0)", "map.height_mm(thing,0).map(|h|i64::from(h)*1000)"),
    ]:
        assert new in code, new
        code = code.replace(new, old)
    probe = main / PROBE
    probe.parent.mkdir(exist_ok=True)
    if probe.exists() and probe.read_text() != code:
        raise FileExistsError(probe)
    probe.write_text(code)
    schema = (ROOT / "bench/lines/rail.toml").read_text().split("[kind.Rail.geometry]")[0]
    (main / "target").mkdir(exist_ok=True)
    (main / "target/rail.toml").write_text(schema.replace('crs = "OGC:CRS84"', "") + 'is = "line"\n')


def build(repo: Path, schema: Path, case: str) -> None:
    """Generate the fixture layout and compile the release probe."""
    layout = subprocess.check_output(
        ["cargo", "run", "-q", "--locked", "-p", "loxodrome-schema", "--", "layout", schema], cwd=repo
    )
    (repo / f"target/geometry-cost-{case}.json").write_bytes(layout)
    subprocess.run(
        ["cargo", "build", "-q", "--release", "--locked", "-p", "loxodrome-engine", "--example", "geometry_cost"],
        cwd=repo,
        check=True,
    )


def measure(main: Path, case: str) -> None:
    """Alternate the two probes and compare warm medians."""
    samples: dict[Path, list[list[float]]] = {main: [], ROOT: []}
    for r in range(4):
        for repo in [main, ROOT] if r % 2 == 0 else [ROOT, main]:
            rows = subprocess.check_output(
                ["target/release/examples/geometry_cost", f"target/geometry-cost-{case}.json", case],
                cwd=repo,
                text=True,
            ).splitlines()
            samples[repo].extend([float(x) for x in row.split()] for row in rows[2:])
    assert len({row[2] for batch in samples.values() for row in batch}) == 1, "different measurements"
    for i, stage in enumerate(["load", "20 reads"]):
        old, new = (statistics.median(row[i] for row in batch) for batch in samples.values())
        print(f"{case} {stage} main {old:.3f} ms, named {new:.3f} ms ({100 * (new / old - 1):+.1f}%)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main", type=Path)
    parser.add_argument("--measure-only", action="store_true")
    args = parser.parse_args()
    main = args.main.resolve()
    assert main != ROOT
    cases = ["rail", "survey"]
    if not args.measure_only:
        baseline(main)
        for case in cases:
            build(main, Path("target/rail.toml"), case)
            build(ROOT, Path(f"bench/lines/{case}.toml"), case)
    for case in cases:
        measure(main, case)
