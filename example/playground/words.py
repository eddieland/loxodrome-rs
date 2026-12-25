"""Words that rules about a playground share, and what their examples draw."""

from __future__ import annotations

from loxodrome.rules import Drawn, Length, draw

from example.playground.kinds import Swing


def room(swing: Swing) -> Length:
    """The part of the beam that each seat has."""
    return swing.length() / swing.seats


def draw_swing(id: str, beam: Length, seats: int | None, **values: object) -> Drawn:
    """A swing of an example, whose beam leads east from 0, 0. `seats=None`: nobody counted them."""
    values = {"age_group": "all", **values}
    if seats is not None:
        values["seats"] = seats
    return draw(Swing, id, [(0, 0), (beam.count("m"), 0)], **values)
