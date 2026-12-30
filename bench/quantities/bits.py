"""Check finite park-scale slope arithmetic, using µm in and mm/m out."""

import ctypes
import json
import math
import random
import struct
import subprocess
from pathlib import Path

from surface import Length, mm_per_m, slope

ROOT = Path("target/quantities")
DOUBLE = ctypes.c_double


def bits(value: float) -> str:
    """Keep signed zero, discard NaN payloads used only for the gap marker."""
    return "gap" if math.isnan(value) else struct.pack(">d", value).hex()


def main() -> None:
    """Run from the repository root after building both libraries."""
    native = ctypes.CDLL(str(ROOT / "native.so"))
    native.grade.argtypes, native.grade.restype = [DOUBLE, DOUBLE], DOUBLE
    native.nearest.argtypes, native.nearest.restype = [DOUBLE], DOUBLE
    rng = random.Random(73)
    cases = [(rng.randrange(-(10**8), 10**8), rng.randrange(1, 20 * 10**9)) for _ in range(4096)]
    pairs = [(float(a), float(b)) for a, b in cases]
    for x in (-501.5, -500.5, -0.5, -0.0, 0.0, 0.5, 500.5, 501.5):
        for y in (math.nextafter(x, -math.inf), x, math.nextafter(x, math.inf)):
            pairs.append((y, 1000.0))
    pairs.extend([(1.0, 0.0), (1.0, -0.0)])
    pairs.extend([(500500.0, 1000000.0), (506506.0, 1012000.0)])
    rows = []
    changed = 0
    for a, b in pairs:
        value = (a * 1000) / b if b else math.nan
        rest, integer = math.modf(value)
        rounded = integer + (rest >= 0.5) - (rest <= -0.5)
        expected = [bits(value), bits(rounded)]
        try:
            grade = slope(Length.of_base(a), Length.of_base(b))
        except ZeroDivisionError:
            assert not b
        else:
            assert [bits(grade.count(mm_per_m)), bits(grade.nearest(mm_per_m(1)).count(mm_per_m))] == expected
        observed = native.grade(a, b)
        assert [bits(observed), bits(native.nearest(observed) if b else observed)] == expected
        if b and bits((a / 1000) / (b / 1e6)) != expected[0]:
            changed += 1
        rows.append((a, b, expected))
    print(changed, "different raw grades using the old operation order", flush=True)
    subprocess.run(["node", "bench/quantities/bits.mjs"], input=json.dumps(rows), text=True, check=True)


if __name__ == "__main__":
    main()
