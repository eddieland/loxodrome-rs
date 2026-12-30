"""Build one-start order and reach probes under target/links for the native and page hosts."""

from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.load import Use

HERE = Path("target/links")
SCHEMA = """
crs = "OGC:CRS84"
name = "links"
version = 1
[kind.Board]
about = "One start per run."
[kind.Board.geometry]
holds = "point"
required = true
about = "Where to pin the count."
[kind.Board.starts]
links = "Stage"
about = "Where to enter."
[kind.Stage]
about = "One part of a route."
[kind.Stage.ahead]
links = "Stage"
about = "Next stages."
"""
SOURCE = '''
from loxodrome.rules import AtMost, Example, Measured, draw, fails, in_order, reachable, rule
from target.links.kinds import Board, Stage

@rule("board.{name}", version=1, limit=AtMost("max_count"))
def count(board: Board) -> Measured:
    """Count stages for this board."""
    return Measured({expression})

EXAMPLES = [
    Example("Two", [draw(Board, "P", [(0, 0)], starts=["B", "A"]),
                    draw(Stage, "A", ahead=["B"]), draw(Stage, "B", ahead=["A"])], fails("P", 2, at=(0, 0))),
    Example("One", [draw(Board, "P", [(0, 0)], starts=["A"]), draw(Stage, "A", ahead=[])]),
]
'''


def build() -> None:
    """Use default allowances and an explicit larger budget on the same data."""
    rules = HERE / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    (HERE / "schema.toml").write_text(SCHEMA)
    for name, expression in [
        ("order", "len(in_order(board.starts))"),
        ("cycle", "1 + len(reachable(board.starts[0], lambda stage: stage.ahead))"),
    ]:
        (rules / f"{name}.py").write_text(SOURCE.format(name=name, expression=expression))
        (rules / f"{name}.toml").write_text('severity="error"\nmax_count=1\nwhy="Show the count"')
    use = Use(HERE)
    (HERE / "schema.json").write_text(use.schema.layout)
    for rule in use.rules:
        name = rule.file.stem
        said = HERE / f"{name}.json"
        said.write_text(rule.said(use.schema))
        for times in (1, 5, 20) if name == "order" else (1, 5):
            dest = HERE / f"{name}-{times}.wasm"
            if core.command("compile", [str(rule.file), str(said), str(dest), str(times)]):
                raise SystemExit(f"failed: {rule.file}")
    (HERE / "twenty.toml").write_text('["board.order"]\ntimes=20\nwhy="One million stages"\n')
    (HERE / "five.toml").write_text(
        "".join(f'["board.{name}"]\ntimes=5\nwhy="One million stages"\n' for name in ("order", "cycle"))
    )


def rows(size: int, operation: str) -> None:
    """Stream the JSON so the generator need not hold a million objects."""
    with (HERE / f"{operation}-{size}.json").open("w") as out:
        out.write('{"crs":"OGC:CRS84","board":[{"id":"P","geometry":[0,0],"starts":[')
        for i in reversed(range(size if operation == "order" else 1)):
            out.write(f'"{i:07}"' + ("," if i else ""))
        out.write(']}],"stage":[')
        for i in range(size):
            if i:
                out.write(",")
            out.write(f'{{"id":"{i:07}","ahead":["{(i + 1) % size:07}"]}}')
        out.write("]}")


if __name__ == "__main__":
    build()
    for operation in ("cycle", "order"):
        for size in (1000, 10000, 100000, 1000000):
            rows(size, operation)
