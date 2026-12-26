"""Small maps in metres. Only fixture code uses dictionaries or Shapely."""

from collections.abc import Sequence
from typing import Any

from kinds import Chain, Cubic, Region, Vertex
from loxodrome.rules import Drawn, Example, Thing, draw, fails, no_verdict
from loxodrome.rules.rule import Expected

XY = tuple[float | None, float | None]
XYZ = tuple[float | None, float | None, float | None]
O = (0, 0)  # noqa: E741
X = (4, 0)
Y = (0, 4)
R: list[XY] = [O, X, (4, 4), Y]
BAD = fails("Q", 1, at=O)
GAP = no_verdict("Q", "missing_value")


class Sketch:
    """Keep input links visible without spelling every supporting row twice."""

    def __init__(self) -> None:
        self.rows: list[Drawn] = []

    def vertex(self, point: XY | XYZ | None, node: int | None = None) -> str:
        """Keep the record even if an ordinate is missing."""
        key = f"v{len(self.rows)}"
        coords = dict(zip(("x_m", "y_m", "z_m"), point or ()))
        self.rows.append(
            draw(
                Vertex,
                key,
                [],
                node=node if node is not None else len(self.rows),
                **{k: v for k, v in coords.items() if v is not None},
            )
        )
        return key

    def chain(self, points: Sequence[XY]) -> str:
        """Draw an ordered feature."""
        key = f"c{len(self.rows)}"
        self.rows.append(draw(Chain, key, vertices=[self.vertex(p) for p in points]))
        return key

    def polygon(
        self,
        shell: Sequence[XY],
        *holes: Sequence[XY],
        valid: bool = True,
        layer: int | None = None,
        site: str = "camping",
    ) -> str:
        """Draw an open shell with implicit ring closure."""
        key = f"p{len(self.rows)}"
        self.rows.append(
            draw(
                Region,
                key,
                [],
                shell=self.chain(shell),
                holes=[self.chain(h) for h in holes],
                valid=valid,
                layer=layer,
                site=site,
            )
        )
        return key

    def cubic(self, values: tuple[float, ...]) -> str:
        """Absent coefficients stay unknown."""
        key = f"k{len(self.rows)}"
        self.rows.append(draw(Cubic, key, [], **dict(zip("abcd", values))))
        return key

    def case(self, name: str, kind: type[Thing], *expect: Expected, **fields: Any) -> Example:
        """Anchor the subject at the local origin."""
        return Example(name, [draw(kind, "Q", [O], **fields), *self.rows], *expect)


def triple(name: str, kind: type[Thing], a: XY, b: XY | None, c: XY | None, *expect: Expected) -> Example:
    """Three successive observations."""
    s = Sketch()
    return s.case(name, kind, *expect, a=s.vertex(a), b=s.vertex(b), c=s.vertex(c))
