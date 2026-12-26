"""One accepted Python source, with an example that passes in both hosts."""

from probes import SCHEMA, LIMIT, fixture, compile_py, judge, native, short

code = '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from FOLDER.kinds import Rail


def _last(_: int) -> int:
    _, _ = _ // 2 * 2, _
    return _


@rule("rail.count", version=1, limit=AtMost("max_count"))
def check_rail(rail: Rail) -> Measured:
    """No excess is allowed."""
    return Measured(_last(rail.counted))


EXAMPLES = [Example("Two", [draw(Rail, "R", [(0, 0), (1, 0)], counted=2)], fails("R", 2, at=(0, 0)))]
'''
use = fixture("rebind", SCHEMA, code, LIMIT)
dest = use.folder / "test.wasm"
compile_py(use, dest)
for i in (1, 2, 3):
    rows = {"rail": [dict(id="R", at=[[0, 0], [0, 1]], counted=i)]}
    p = judge(use, rows)
    w = native(use, dest, rows)
    assert not p["stopped"] and not w["stopped"]
    print("counted", i, "plain", short(p), "compiled", short(w))
# A module-level name and the same name in a comprehension.
generator = '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from FOLDER.kinds import Rail

_ = 2


@rule("rail.count", version=1, limit=AtMost("max_count"))
def check_rail(rail: Rail) -> Measured:
    """Limit the sum of indices."""
    return Measured(sum(_ for _ in range(rail.counted)))


EXAMPLES = [Example("Five", [draw(Rail, "R", [(0, 0), (1, 0)], counted=5)], fails("R", 10, at=(0, 0)))]
'''
use = fixture("binding", SCHEMA, generator, LIMIT.replace("max_count = 0", "max_count = 2"))
dest = use.folder / "test.wasm"
compile_py(use, dest)
for i in (1, 2, 3, 4):
    rows = {"rail": [dict(id="R", at=[[0, 0], [0, 1]], counted=i)]}
    p = judge(use, rows)
    w = native(use, dest, rows)
    assert not p["stopped"] and not w["stopped"]
    print("generator", i, "plain", short(p), "compiled", short(w))
