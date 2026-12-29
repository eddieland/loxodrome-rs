"""Measure a warm lox watch from the save to the JSON line, including polling."""

import json
import os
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
        if self.sources:
            assert os.environ.get("MEASURE_REBUILD") == "yes"
        self.rebuilt = True
        super().compile(sources)

    def evaluate(self, current: watch.Record) -> watch.Record:
        """The engine fill completes preparation in both versions."""
        self.rebuilt = False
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
        result["rebuilt"] = self.rebuilt
        result["times"] = [(prepared - start) * 1000, (perf_counter() - prepared) * 1000]
        return result


def trial(folder: Path, form: str) -> None:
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
    if form != "beside":
        subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", "upgrade", PARK, "--settings", "--write"],
            cwd=folder,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        edit = folder / RULE
    initial = edit.read_text()
    rebuild = form == "constant"
    if rebuild:
        initial = initial.replace("value=1050", "value=ROOM").replace("@rule(", "ROOM = 1050\n\n\n@rule(")
        edit.write_text(initial)
    cmd = [sys.executable, Path(__file__).resolve(), "watch", RULE, PARK, "--json", "--map", MAP]
    samples = []
    env = dict(os.environ, MEASURE_REBUILD="yes" if rebuild else "no")
    with subprocess.Popen(cmd, cwd=folder, stdout=subprocess.PIPE, env=env) as proc:
        try:
            first = json.loads(proc.stdout.readline())["judge"]
            for i in range(30):
                start = perf_counter()
                edit.write_text(initial if i % 2 else initial.replace("1050", "1200"))
                result = json.loads(proc.stdout.readline())
                elapsed = (perf_counter() - start) * 1000
                assert result["rebuilt"] == rebuild and not result["judge"]["stopped"]
                if not rebuild:
                    assert result["calls"] == 0
                assert len(result["judge"]["findings"]) == len(first["findings"]) + (0 if i % 2 else 1)
                if not rebuild:
                    assert result["judge"]["builds"]["post.clear"]["module"] == first["builds"]["post.clear"]["module"]
                samples.append([*result["times"], elapsed])
        finally:
            proc.send_signal(signal.SIGINT)
            proc.wait()
    print(form, *(round(median(col), 3) for col in zip(*samples)))


if len(sys.argv) > 1:
    watch._Watch = Timed
    sys.exit(command.main())
print("Median ms of 30 saves: build and fill | examples, lay, judge and assemble | save to JSON")
for form in ["beside", "decorator", "constant"]:
    with TemporaryDirectory(dir="target") as work:
        trial(Path(work), form)
