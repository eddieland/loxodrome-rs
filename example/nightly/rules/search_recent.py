from loxodrome.rules import AtLeast, Drawn, Example, Input, Measured, NoVerdict, draw, fails, no_verdict, rule, setting

from example.nightly.kinds import Pit, Search, Visit


@rule(
    "search.recent",
    version=1,
    limit=AtLeast("min_visits", value=1, why="Shallow sand needs a recent inspection."),
    numbers=[
        Input("max_reply_s", value=86400, why="Trust the register for one day."),
        Input("max_visit_s", value=2592000, why="Count inspections in the last 30 days."),
    ],
    severity="error",
)
def search_recent(search: Search) -> Measured:
    """Count recent inspections only from a fresh, successful search."""
    if search.state == "unasked" or search.state == "failed":
        raise NoVerdict("cannot_measure", search)
    age = search.as_of_s - search.asked_s
    if age < 0 or age > setting("max_reply_s"):
        raise NoVerdict("cannot_measure", search)
    count = 0
    for visit in search.visits:
        if visit.inspected_s > search.asked_s:
            raise NoVerdict("cannot_measure", visit)
        if search.as_of_s - visit.inspected_s <= setting("max_visit_s"):
            count += 1
    return Measured(count).at(search.pit.place())


def _search(state: str, age: int = 0, matches: bool = False) -> list[Drawn]:
    return [
        draw(Pit, "P", [(1, 0)]),
        draw(
            Search, "Q", pit="P", state=state, as_of_s=3000000, asked_s=3000000 - age, visits=["V"] if matches else []
        ),
        draw(Visit, "V", inspected_s=408000),
    ]


EXAMPLES = [
    Example("Both ages at the limit", _search("found", 86400, True)),
    Example("None", _search("empty"), fails("Q", 0, at=(1, 0))),
    Example("Timeout", _search("failed"), no_verdict("Q", "cannot_measure")),
    Example("Deferred", _search("unasked"), no_verdict("Q", "cannot_measure")),
    Example("Expired", _search("found", 86401, True), no_verdict("Q", "cannot_measure")),
    Example("Clock ahead", _search("found", -1, True), no_verdict("Q", "cannot_measure")),
]
