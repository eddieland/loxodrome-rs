"""Run the evaluator behind lox watch on two complete JSON files in one process."""

import json
import resource
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core
from loxodrome.rules.watch import _Changed, _Watch

if __package__:
    from .park import changed
else:
    from park import changed


def compare(size: int) -> None:
    """Compare reused answers to a separate build and full load of the same input."""
    base = Path("target/full")
    source = base / "country/rules/sign_mount.py"
    total = size * 3 // 10
    # This rule reads only its own sign. One district out of seven changes
    # a sign, plus the two districts where the planted fault moves.
    signs = sum(changed(i)[0] == "sign" for i in range(size // 100))
    with TemporaryDirectory() as tmp, TemporaryDirectory() as control:
        watch = _Watch(Path(tmp).resolve(), source, base / f"{size}.json", None)
        previous = b""
        for stage, calls in [("first", total), ("same", 0), ("second", signs), ("fresh", total)]:
            if stage == "second":
                watch.rows = base / f"second{size}.json"
            if stage == "fresh":
                assert watch.opened is not None
                watch.close()
                core.drop_map(watch.opened)
                watch = _Watch(Path(control).resolve(), source, watch.rows, None)
                watch.fresh = True
            before = time.monotonic()
            # Discovering an extra import path can invalidate the first
            # build. Count the retry, just as the live command does.
            while True:
                inputs = watch.inputs()
                try:
                    result = watch.evaluate(inputs)
                except _Changed:
                    continue
                if inputs == watch.inputs():
                    break
            wall = time.monotonic() - before
            # Evaluator wall seconds and process high water to date, MiB.
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            print(stage, result["calls"], wall, peak, flush=True)
            assert result.pop("calls") == calls
            oracle = json.loads(watch.rows.with_suffix(".expected").read_bytes())
            assert not result["judge"]["stopped"] and not result["judge"]["problems"]
            keys = [f["key"] for f in result["judge"]["findings"]]
            assert keys == [k for k in oracle["keys"] if k.startswith("sign.mount/")]
            answer = json.dumps(result, ensure_ascii=False).encode()
            if stage in ("same", "fresh"):
                assert answer == previous
            previous = answer
        assert watch.opened is not None
        watch.close()
        core.drop_map(watch.opened)


if __name__ == "__main__":
    compare(int(sys.argv[1]))
