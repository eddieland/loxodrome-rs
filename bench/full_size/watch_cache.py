"""Run the evaluator behind lox watch on two complete JSON files in one process."""

import json
import resource
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules.watch import _Watch


def compare(size: int) -> None:
    """A settings recheck reuses readings. Replacing the map invalidates every one."""
    base = Path("target/full")
    with TemporaryDirectory() as tmp:
        watch = _Watch(Path(tmp).resolve(), base / "country/rules/sign_mount.py", base / f"{size}.json", None)
        for stage, calls in [("first", size * 3 // 10), ("same", 0), ("second", size * 3 // 10)]:
            if stage == "second":
                watch.rows = base / f"second{size}.json"
            before = time.monotonic()
            result = watch.evaluate(watch.inputs())
            wall = time.monotonic() - before
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            print(stage, result["calls"], wall, peak, flush=True)
            assert result["calls"] == calls
            oracle = json.loads(watch.rows.with_suffix(".expected").read_bytes())
            assert not result["judge"]["stopped"] and not result["judge"]["problems"]
            keys = [f["key"] for f in result["judge"]["findings"]]
            assert keys == [k for k in oracle["keys"] if k.startswith("sign.mount/")]


if __name__ == "__main__":
    compare(int(sys.argv[1]))
