"""Build sixty regular Python rules together. Keep generated kinds, settings and Wasm under target/."""

from pathlib import Path
from textwrap import indent

from loxodrome.rules import core
from loxodrome.rules.load import Use

PARK = Path("tests/park")
USE = Path("target/full/country")
RULES = USE / "rules"
MODULES = USE / "modules"
REUSE = """
chute_band chute_crossings chute_enters chute_shade chute_steep chute_surveys chute_turns
frame_posts frame_sheet net_tested pit_size pit_sides post_apron post_clear post_depth post_load
post_near post_pair post_passage post_room slide_gap slide_offset
""".split()

# The new inventory columns each have their own acceptance test.
# Name, least or most, threshold, unit (empty for counts), reason.
COLUMNS = [
    ("sign.mount", "min", 900, "mm", "Read the sign from a wheelchair"),
    ("sign.letter", "min", 30, "mm", "Read the letters from across the trail"),
    ("sign.panel", "max", 800, "mm", "Limit the wind load on one post"),
    ("sign.setback", "min", 500, "mm", "Keep panels clear of handlebars"),
    ("sign.footing", "min", 300, "mm", "Anchor a sign below the frost line"),
    ("sign.faces", "max", 3, "", "Limit the number of directions at one stop"),
    ("path.width", "min", 1200, "mm", "Leave room for a chair"),
    ("path.step", "max", 18, "mm", "Small wheels can climb the kerb"),
    ("path.headroom", "min", 2400, "mm", "Let a rider pass underneath"),
    ("path.lip", "max", 10, "mm", "Keep joints flush for walking sticks"),
    ("path.grade", "max", 8, "", "Limit uphill effort in percent"),
    ("path.camber", "max", 3, "", "Limit sideways fall in percent"),
    ("verge.depth", "min", 100, "mm", "Leave soil for roots"),
    ("verge.drain", "min", 20, "mm", "Drain the planting bed after rain"),
    ("verge.hedge", "max", 900, "mm", "See across the corner"),
]

EXTRA = """
[kind.Path]
about = "One stage of a walking route."
[kind.Path.geometry]
holds = "line"
required = true
about = "Walking direction."
[kind.Path.ahead]
links = "Path"
about = "Possible continuations."
[kind.Path.behind]
links = "Path"
reverse = "ahead"
about = "Routes arriving here."
[kind.Sign]
about = "A trail sign."
[kind.Sign.geometry]
holds = "point"
required = true
about = "Centre of the sign."
[kind.Sign.path]
link = "Path"
about = "The trail it marks."
[kind.Sign.post]
link = "Post"
about = "Its support."
[kind.Path.signs]
links = "Sign"
reverse = "path"
about = "Waymarks on this path."
[kind.Verge]
about = "A planted strip."
[kind.Verge.geometry]
holds = "polygon"
required = true
about = "Outside edge."
[kind.Verge.beside]
link = "Path"
about = "Route beside the strip."
"""

SHAPES = {
    "sign": "[(0,0)]",
    "path": "[(0,0),(2,0)]",
    "verge": "[(0,0),(1,0),(1,1),(0,1)]",
}


def write(name: str, direction: str, n: int, unit: str, why: str, body: str, examples: str, reach: str = "") -> None:
    """Emit one short source file and one limit, as for a hand-written rule."""
    kind, field = name.split(".")
    fn = name.replace(".", "_")
    label = f"{direction}_{field}" + (f"_{unit}" if unit else "")
    limit = "AtLeast" if direction == "min" else "AtMost"
    quantity = ", Length" if unit else ""
    source = f'''from loxodrome.rules import (AtMost, AtLeast, Example, Length, Measured, draw, fails,
    mm, meters, near, no_verdict, rule, paired_gap)
from target.full.country.kinds import Path, Sign, Verge, Pit, Post, Net, Slide, Frame, Chute

@rule("{name}", version=1, severity="error", limit={limit}("{label}"{quantity}, value={n}, why={why!r}){reach})
def {fn}(one: {kind.title()}) -> Measured:
    """{why}."""
{indent(body, "    ")}

EXAMPLES = [
{indent(examples, "    ")}
]
'''
    (RULES / f"{fn}.py").write_text(source)
    (RULES / f"{fn}.toml").unlink(missing_ok=True)


def inventory() -> str:
    """Test both sides of each field limit and a missing observation."""
    schema = EXTRA
    for name, direction, n, unit, why in COLUMNS:
        kind, field = name.split(".")
        holds = 'holds = "Length"\nunit = "mm"' if unit else 'holds = "whole number"'
        schema += f'\n[kind.{kind.title()}.{field}]\n{holds}\nabout = "{why}."\n'
        start = f'draw({kind.title()}, "X", {SHAPES[kind]}'
        bad = n + (1 if direction == "max" else -1)
        a, b = (f"mm({n})", f"mm({bad})") if unit else (str(n), str(bad))
        examples = f"""Example("At the limit", [{start}, {field}={a})]),
Example("Beyond", [{start}, {field}={b})], fails("X", {b}, at=(0,0))),
Example("Unknown", [{start})], no_verdict("X", "missing_value")),"""
        write(name, direction, n, unit, why, f"return Measured(one.{field})", examples)
    return schema


def relations() -> None:
    """Checks involving another drawing, a junction or a distance along a path."""
    path = 'draw(Path,"X",[(0,0),(2,0)]'
    other = 'draw(Path,"Y",[(3,0),(5,0)],width=mm(2400),grade=8,ahead=[])'
    sign = 'draw(Sign,"X",[(0,0)]'
    pit = 'draw(Pit,"X",[(0,0),(1,0),(1,1),(0,1)]'
    post = 'draw(Post,"X",[(0,0)])'
    frame = 'draw(Slide,"X",[(0,0),(4,0)]'

    def check(
        name: str, limit: int, why: str, expression: str, drawing: str, answer: int, unit: str = "", reach: int = 0
    ) -> None:
        value = f"mm({answer})" if unit else str(answer)
        example = f'Example("Outside", [{drawing}], fails("X", {value}, at=(0,0))),'
        body = expression if "return " in expression else f"return Measured({expression})"
        write(
            name,
            "max" if limit >= 0 else "min",
            abs(limit),
            unit,
            why,
            body,
            example,
            f", reach=meters({reach})" if reach else "",
        )

    check(
        "sign.anchor",
        200,
        "Pin a sign to its post",
        "one.place().distance_to(one.post.place())",
        f'{sign},post="P"),draw(Post,"P",[(1,0)])',
        1000,
        "mm",
    )
    check(
        "sign.visible",
        36000,
        "See the sign from its route",
        "one.place().distance_to(one.path)",
        f'{sign},path="W"),draw(Path,"W",[(40,0),(41,0)])',
        40000,
        "mm",
    )
    check(
        "sign.clutter",
        1,
        "Avoid clusters of signs",
        "len(near(Sign,one,meters(3)))",
        f'{sign}),draw(Sign,"A",[(-2,0)]),draw(Sign,"B",[(2,0)])',
        2,
        reach=3,
    )
    write(
        "sign.nearest",
        "min",
        500,
        "mm",
        "Leave a gap to the nearest other sign",
        """for other in near(Sign,one,meters(2)):
    return Measured(one.place().distance_to(other.place()))
return Measured.nothing()""",
        f'Example("Pair", [{sign}),draw(Sign,"Y",[(0.4,0)])], fails("X",mm(400),at=(0,0)),'
        ' fails("Y",mm(400),at=(0.4,0))),',
        ", reach=meters(2)",
    )
    check(
        "sign.projection",
        0,
        "Keep the whole board behind the setback line",
        "one.panel - one.setback",
        f"{sign},panel=mm(400),setback=mm(399))",
        1,
        "mm",
    )
    check(
        "path.stretch",
        150000,
        "Provide resting places between stages",
        "one.length()",
        'draw(Path,"X",[(0,0),(151,0)])',
        151000,
        "mm",
    )
    check(
        "path.chord",
        -1500,
        "Avoid stubs at junctions",
        "one.start().distance_to(one.end())",
        'draw(Path,"X",[(0,0),(1,0)])',
        1000,
        "mm",
    )
    check(
        "path.detour",
        20000,
        "Avoid long diversions",
        "one.length() - one.start().distance_to(one.end())",
        'draw(Path,"X",[(0,0),(12,0),(1,0)])',
        22000,
        "mm",
    )
    check(
        "path.branches",
        2,
        "Give at most two choices per fork",
        "one.written(Path.ahead)",
        f'{path},ahead=["X","X","X"])',
        3,
    )
    check(
        "path.arrivals",
        2,
        "Avoid a blind merge",
        "len(one.behind)",
        f'{path},ahead=["X"]),draw(Path,"Y",[(3,0),(4,0)],ahead=["X"]),draw(Path,"Z",[(4,0),(5,0)],ahead=["X"])',
        3,
    )
    check("path.waymarks", -2, "Mark each stage twice", "len(one.signs)", f"{path})", 0)
    pair = f'{path},ahead=["Y"],width=mm(1300),grade=0),{other}'
    for field, why, limit, expr, answer, unit in [
        ("join", "Meet the next stage", 10, "one.end().distance_to(other.start())", 1000, "mm"),
        ("change", "Avoid abrupt width changes", 1000, "abs(one.width-other.width)", 1100, "mm"),
        ("crest", "Ease transitions at hilltops", 6, "abs(one.grade-other.grade)", 8, ""),
    ]:
        check(
            f"path.{field}",
            limit,
            why,
            f"""worst = {"mm(0)" if unit else "0"}
for other in one.ahead:
    worst = max(worst, {expr})
return Measured(worst)""",
            pair,
            answer,
            unit,
        )
    check(
        "path.network",
        8,
        "Fit every reachable stage on one evacuation board",
        """seen: list[Path] = [one]
i = 0
while i < len(seen):
    for other in seen[i].ahead:
        if other not in seen:
            seen.append(other)
    i += 1
return Measured(len(seen))""",
        f"{path},ahead={list('ABCDEFGH')})" + "".join(f',draw(Path,"{k}",[(1,0),(2,0)],ahead=[])' for k in "ABCDEFGH"),
        9,
    )
    check(
        "verge.area",
        -20,
        "Leave enough soil for trees in square metres",
        "round(one.geometry.square_meters())",
        'draw(Verge,"X",[(0,0),(4,0),(4,4),(0,4)])',
        16,
    )
    check(
        "verge.bed",
        -50,
        "Leave soil above the drain",
        "one.depth-one.drain",
        f'draw(Verge,"X",{SHAPES["verge"]},depth=mm(60),drain=mm(11))',
        49,
        "mm",
    )
    check(
        "pit.sand",
        -200,
        "Soften landings",
        """depth = one.depth
if depth is None:
    return Measured(mm(0))
return Measured(depth)""",
        f"{pit},depth=mm(199))",
        199,
        "mm",
    )
    check(
        "post.capacity",
        2,
        "Keep the total load within the post rating",
        "len(one.carries)",
        post + "".join(f',draw(Net,"{i}",[(0,0),(2,0)],posts=["X"])' for i in range(3)),
        3,
    )
    check(
        "post.span",
        1200,
        "Keep equal stations within reach along both sides",
        """sides = one.carries
if len(sides) != 2:
    return Measured.nothing()
return Measured(paired_gap(sides[0],sides[1]).max().value)""",
        f'{post},draw(Net,"A",[(0,0),(2,0)],posts=["X"]),draw(Slide,"B",[(0,2),(2,2)],posts=["X"])',
        2000,
        "mm",
    )
    check(
        "frame.length",
        15000,
        "Limit the free span of a frame",
        "one.length()",
        'draw(Slide,"X",[(0,0),(16,0)])',
        16000,
        "mm",
    )
    check(
        "slide.approach",
        7000,
        "Place the first post near the entrance",
        "one.start().distance_to(one.posts[0].place())",
        f'{frame},posts=["P"]),draw(Post,"P",[(8,0)])',
        8000,
        "mm",
    )
    check(
        "chute.landing",
        0,
        "End over the pit",
        "0 if one.into.holds(one.end()) else 1",
        'draw(Chute,"X",[(0,0),(2,0)],into="P"),draw(Pit,"P",[(3,0),(4,0),(4,1)])',
        1,
    )


def build() -> None:
    """Compile from source using the checkout's compiler. The host checks the examples."""
    RULES.mkdir(parents=True, exist_ok=True)
    MODULES.mkdir(exist_ok=True)
    for stem in REUSE:
        for suffix in ("py", "toml"):
            file = f"{stem}.{suffix}"
            if not (PARK / "rules" / file).exists():
                (RULES / file).unlink(missing_ok=True)
                continue
            text = (PARK / "rules" / file).read_text().replace("tests.park.kinds", "target.full.country.kinds")
            (RULES / file).write_text(text)
    layout = (PARK / "schema.toml").read_text().split("[measure.")[0] + inventory()
    (USE / "schema.toml").write_text(layout)
    relations()
    use = Use(USE)
    assert len(use.rules) == 60
    (USE / "schema.json").write_text(use.schema.layout)
    for one in use.rules:
        said = USE / f"{one.file.stem}.json"
        said.write_text(one.said(use.schema))
        dest = MODULES / f"{one.file.stem}.wasm"
        if core.command("compile", [str(one.file), str(said), str(dest), "1"]):
            raise SystemExit(f"failed: {one.file}")


if __name__ == "__main__":
    build()
