"""Compare three compiled chute rules with a loop that only tracks rises."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

PARK = Path("tests/park")
HOST = Path("target/release/examples/along").resolve()
RULES = ["py", "ts", "rs", "hand"]
SIZES = [16, 256, 4096]

HAND = '''from loxodrome.rules import AtMost, Length, Measured, heights, meters, mm, rule

from kinds import Chute


@rule("chute.rises", version=1, limit=AtMost("max_rise_mm", Length))
def chute_rises(chute: Chute) -> Measured:
    """Limit the largest rise of at least 100 mm over at most five meters."""
    readings = heights(chute).readings()
    low = readings[0]
    high = low
    last_low = low
    rising = False
    most = mm(0)
    answer = Measured.nothing()
    for here in readings:
        value = here.value
        if rising:
            if value > high.value:
                high = here
            elif high.value - value >= mm(100):
                change = high.value - low.value
                if change > most and high.after - low.after <= meters(5):
                    most = change
                    answer = Measured(change).at(low.at).show(to=high.at)
                rising = False
                last_low = here
        elif value <= last_low.value:
            last_low = here
        elif value - last_low.value >= mm(100):
            rising = True
            low = last_low
            high = here
    if rising:
        change = high.value - low.value
        if change > most and high.after - low.after <= meters(5):
            answer = Measured(change).at(low.at).show(to=high.at)
    return answer
'''


def compare(root: Path) -> None:
    """Use the along driver's two map slots for the two walking directions."""
    folder = root / "target/try/bench/along"
    folder.mkdir(parents=True)
    for language in RULES[:-1]:
        shutil.copy(f"target/chute_rises.{language}.wasm", folder / f"{language}.wasm")
    (root / "rules").mkdir()
    shutil.copy(PARK / "schema.toml", root)
    shutil.copytree(PARK / "measures", root / "measures")
    shutil.copy(PARK / "rules/chute_rises.toml", root / "rules")
    loop = root / "rules/chute_rises.py"
    loop.write_text(HAND)
    subprocess.run(["lox", "compile", "--text", loop, "--out", folder / "hand.wasm"], cwd=root, check=True)
    levels = [200, 0, 0, 80, 60, 200, 200, 100]
    for size in SIZES:
        points = [[i * 1000, 0, levels[i % len(levels)]] for i in range(size + 1)]
        for slot, path in [(1, points), (8, points[::-1])]:
            # The host omits the first call when it counts steps.
            rows = [{"id": name, "geometry": path} for name in ("A", "B")]
            (folder / f"{size}-{slot}.json").write_text(json.dumps({"crs": "OGC:CRS84", "chute": rows}))

    lines = subprocess.check_output([HOST, "1", *RULES], cwd=root, text=True).splitlines()
    cases = [(size, way) for size in SIZES for way in ("out", "back")]
    reports = {}
    print("rule edges direction steps words")
    for (language, case), line in zip([(lang, c) for lang in RULES for c in cases], lines, strict=True):
        _, report, steps, words = json.loads(line)
        assert len(report["findings"]) == 2 and not report["gaps"]
        assert report == reports.setdefault(case, report), (language, case)
        print(language, *case, steps, words)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as scratch:
        compare(Path(scratch))
