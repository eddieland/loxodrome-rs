from probes import *

schema = (
    SCHEMA
    + """
[kind.Rail.post]
link = "Post"
about = "Endpoint."
[kind.Post.group]
choice = ["a","b","c"]
about = "Category."
"""
)
code = '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from FOLDER.kinds import Rail, Post

@rule("rail.count", version=1, each=Rail.post, limit=AtMost("max_count"))
def load(rail: Rail, post: Post) -> Measured:
    """Limit the load."""
    return Measured(rail.counted)

EXAMPLES = [Example("Excess", [draw(Rail, "R", [(0,0),(1,0)], counted=1, group="a", post="P"),
    draw(Post, "P", [(0,0)], group="a")], fails("R/P",1,at=(0,0)))]
'''
settings = """severity="warning"
max_count=2
why="Two in general"
except=[{where={group="a"},max_count=0},{where={group="b"},max_count=0,severity="error"}]
"""
use = fixture("severity", schema, code, settings)
dest = use.folder / "test.wasm"
compile_py(use, dest)
for g in ["a", "b", "c", None]:
    rows = dict(
        rail=[dict(id="R", at=[[0, 0], [0, 1]], post="P", counted=1, group="a")],
        post=[dict(id="P", at=[[0, 0]], **({"group": g} if g else {}))],
    )
    p = judge(use, rows)
    assert p == native(use, dest, rows)
    print("link, group", g, p["findings"], p["gaps"], p["stopped"])
for g in ["a", "b", None]:
    rows = dict(rail=[dict(id="R", at=[[0, 0], [0, 1]], counted=1, **({"group": g} if g else {}))])
    p, x = probe(
        "exhaustive",
        "return Measured(rail.counted)",
        rows=rows,
        settings=LIMIT.replace("max_count = 0", "max_count = 2")
        + 'except = [{where={group="a"}, max_count=0}, {where={group="b"}, max_count=0}]\n',
    )
    print("required category", g, p["findings"])
    assert p == x
