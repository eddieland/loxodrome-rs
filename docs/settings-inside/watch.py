"""Measure a warm lox watch from the save to the JSON line, including polling."""

import json
import signal
import subprocess
import sys
from pathlib import Path
from shutil import copyfile
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from loxodrome.rules import command, watch

PARK = Path("tests/park")
RULE = PARK / "rules/post_clear.py"
MAP = PARK / "results.json"


class Timed(watch._Watch):
    """Instrument the same loop in the tagged package and in the prototype."""

    def compile(self, sources: watch.Record) -> None:
        """A compilation on a warm edit would invalidate this comparison."""
        assert not self.sources
        super().compile(sources)

    def evaluate(self, current: watch.Record) -> watch.Record:
        """The engine fill completes preparation in both versions."""
        fill = watch.core.fill_settings
        start = perf_counter()
        prepared = start

        def timed(layout: str, said: str, text: str) -> str:
            nonlocal prepared
            result = fill(layout, said, text)
            prepared = perf_counter()
            return result

        watch.core.fill_settings = timed
        try:
            result = super().evaluate(current)
        finally:
            watch.core.fill_settings = fill
        assert prepared > start
        result["times"] = [(prepared - start) * 1000, (perf_counter() - prepared) * 1000]
        return result


def trial(folder: Path, inside: bool) -> None:
    """Change just one number, alternating the verdict for post P."""
    (folder / RULE.parent).mkdir(parents=True)
    for file in (PARK / "schema.toml", MAP, RULE):
        copyfile(file, folder / file)
    edit = folder / RULE.with_suffix(".toml")
    # Leave one unlinked frame 1106 mm from P. Both limits satisfy the examples.
    rows = json.loads(MAP.read_text())
    rows["slide"] = [dict(rows["slide"][0], geometry=[[-10000, 10000], [10000, 10000]])]
    (folder / MAP).write_text(json.dumps(rows))
    edit.write_text('severity = "error"\nmin_room_mm = 1050\nwhy = "Walking space"\n')
    if inside:
        subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", "upgrade", PARK, "--settings", "--write"],
            cwd=folder,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        edit = folder / RULE
    initial = edit.read_text()
    cmd = [sys.executable, Path(__file__).resolve(), "watch", RULE, PARK, "--json", "--map", MAP]
    samples = []
    with subprocess.Popen(cmd, cwd=folder, stdout=subprocess.PIPE) as proc:
        try:
            first = json.loads(proc.stdout.readline())["judge"]
            for i in range(30):
                start = perf_counter()
                edit.write_text(initial if i % 2 else initial.replace("1050", "1200"))
                result = json.loads(proc.stdout.readline())
                elapsed = (perf_counter() - start) * 1000
                assert result["calls"] == 0 and not result["judge"]["stopped"]
                assert len(result["judge"]["findings"]) == len(first["findings"]) + (0 if i % 2 else 1)
                assert result["judge"]["builds"]["post.clear"]["module"] == first["builds"]["post.clear"]["module"]
                samples.append([*result["times"], elapsed])
        finally:
            proc.send_signal(signal.SIGINT)
            proc.wait()
    print("inside" if inside else "beside", *(round(median(col), 3) for col in zip(*samples)))


if len(sys.argv) > 1:
    watch._Watch = Timed
    sys.exit(command.main())
print("Median ms of 30 saves: build and fill | examples, lay, judge and assemble | save to JSON")
for inside in [False, True] if hasattr(watch.core, "inside") else [False]:
    with TemporaryDirectory(dir="target") as work:
        trial(Path(work), inside)
