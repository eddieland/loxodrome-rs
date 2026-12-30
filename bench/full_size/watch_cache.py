"""Run the evaluator behind lox watch on two complete JSON files in one process."""

import json
import resource
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from loxodrome.rules import core
from loxodrome.rules.watch import _Changed, _Watch

if TYPE_CHECKING or __package__:
    from .park import changed
else:
    from park import changed


def compare(size: int) -> None:
    """A sign only reads its own mount. Only changed signs need a new reading."""
    base = Path("target/full")
    signs = sum(changed(i)[0] == "sign" for i in range(size // 100))
    with TemporaryDirectory() as tmp:
        watch = _Watch(Path(tmp).resolve(), base / "country/rules/sign_mount.py", base / f"{size}.json", None)
        for stage, calls in [("first", size * 3 // 10), ("same", 0), ("second", signs)]:
            if stage == "second":
                watch.rows = base / f"second{size}.json"
            before = time.monotonic()
            while True:
                try:
                    result = watch.evaluate(watch.inputs())
                    break
                except _Changed:
                    continue
            wall = time.monotonic() - before
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            print(stage, result["calls"], wall, peak, flush=True)
            assert result["calls"] == calls
            oracle = json.loads(watch.rows.with_suffix(".expected").read_bytes())
            assert not result["judge"]["stopped"] and not result["judge"]["problems"]
            keys = [f["key"] for f in result["judge"]["findings"]]
            assert keys == [k for k in oracle["keys"] if k.startswith("sign.mount/")]
        watch.close()
        assert watch.opened is not None
        core.drop_map(watch.opened)


if __name__ == "__main__":
    compare(int(sys.argv[1]))
