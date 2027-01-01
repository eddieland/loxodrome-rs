"""JSON Schema for a map, against the loader that reads the map.

A map that loads without a schema finding must always validate. What only the
loader can see is listed in `test_what_only_the_loader_sees`.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, validators
from loxodrome.rules import core

PARK = Path("tests/park")
# Every shape that the park itself has no column for.
MOWER = """
[kind.Mower]
about = "A park mower."
[kind.Mower.track]
about = "The last cut."
holds = "line_z"
unit = "um"
datum = "park-bench-1"
[kind.Mower.shed]
about = "Where it stays."
link = "Shed"
required = true
[kind.Mower.blades]
about = "Number of blades."
holds = "whole number"
required = true
[kind.Mower.seats]
about = "Number of seats."
holds = "whole number"
[kind.Mower.model]
about = "Model on the plate."
holds = "text"
[kind.Mower.charge]
about = "Battery reading."
holds = "number"
[kind.Shed]
about = "A shed for mowers."
[kind.Shed.door]
about = "Surveyed entrance."
holds = "point"
"""
# The language service of VS Code takes no number with a decimal point for an integer. Other validators do.
Strict: Any = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine("integer", lambda _, one: type(one) is int),
)


class Pack:
    """A schema for the loader and the JSON Schema printed from it."""

    def __init__(self, file: Path) -> None:
        self.layout = core.print_schema("layout", file.as_posix())
        self.document: dict[str, Any] = json.loads(core.print_schema("json-schema", file.as_posix()))
        Strict.check_schema(self.document)
        self.validator = Strict(self.document)
        self.rows = {name: self.validator.evolve(schema=one) for name, one in self.document["$defs"].items()}

    def problems(self, text: str) -> list[dict[str, Any]]:
        """What the loader says. A refused map is one problem."""
        number = core.open_map(self.layout)
        try:
            core.edit(text)
            found: list[dict[str, Any]] = json.loads(core.validation(""))["findings"]
            return found
        except ValueError as refused:
            return [{"rule": "refused", "message": str(refused)}]
        finally:
            core.drop_map(number)

    def agree(self, fields: dict[str, Any], good: bool) -> None:
        """Compare both on a map with these fields. `...` leaves one out."""
        data = {name: value for name, value in {"crs": "OGC:CRS84", **fields}.items() if value is not ...}
        problems = self.problems(json.dumps(data))
        assert (not problems) == good, (data, problems)
        assert self.validator.is_valid(data) == good, data


@pytest.fixture(scope="module")
def park() -> Pack:
    return Pack(PARK / "schema.toml")


@pytest.fixture(scope="module")
def mowers(tmp_path_factory: pytest.TempPathFactory) -> Pack:
    file = tmp_path_factory.mktemp("mowers") / "schema.toml"
    file.write_text((PARK / "schema.toml").read_text() + MOWER)
    return Pack(file)


SHELL = [[0, 0], [1, 0], [1, 1]]


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"post": [], "covers": None, "removed": ["P"]},
        {"covers": {"shell": SHELL, "kinds": {"slide": "world"}, "incoming_m": {"frame.posts": 3}}},
        {"covers": {"shell": SHELL, "kinds": {"slide": {"shell": SHELL}}, "incoming_m": {"frame.posts": 0.5}}},
    ],
)
def test_good_headers(park: Pack, fields: dict[str, Any]) -> None:
    park.agree(fields, True)


@pytest.mark.parametrize(
    "fields",
    [
        {"crs": "CRS84"},
        {"crs": None},
        {"crs": ...},
        {"frame": []},
        {"post": None},
        {"post": [{"id": "P"}]},
        {"removed": ["P", "P"]},
        {"removed": [1]},
        {"units": None},
        {"units": {"frame": {}}},
        {"units": {"chute": {"geometry": "m"}}},
        {"units": {"chute": {"into": "m"}}},
        {"units": {"post": {"carries": "m"}}},
        {"units": {"post": {"age_group": "m"}}},
        {"units": {"mower": {"model": "m"}}},
        {"units": {"mower": {"blades": "m"}}},
        {"units": {"shed": {"door": "m"}}},
        {"covers": {}},
        {"covers": {"shell": SHELL[:1]}},
        {"covers": {"shell": SHELL, "kinds": {"frame": "world"}}},
        {"covers": {"shell": SHELL, "kinds": {"slides": "world"}}},
        {"covers": {"shell": SHELL, "kinds": {"slide": "park"}}},
        {"covers": {"shell": SHELL, "incoming_m": {"slide.posts": 3}}},
        {"covers": {"shell": SHELL, "incoming_m": {"frame.posts": -1}}},
        {"covers": {"shell": SHELL, "incoming_m": {"frame.posts": 20001}}},
        {"covers": {"shell": SHELL, "outline": SHELL}},
    ],
)
def test_bad_headers(mowers: Pack, fields: dict[str, Any]) -> None:
    mowers.agree(fields, False)


def test_a_decimal_point_makes_no_whole_number_wrong(mowers: Pack) -> None:
    line = [[2000.0, 0.0, 5.0], [0.0, 1000.0, 2e3]]
    for fields in (
        {"post": [{"id": "A", "geometry": [2000.0, 0]}]},
        {"post": [{"id": "A", "geometry": [0.0, 90000000000.0]}]},
        {"chute": [{"id": "C", "geometry": [*line, [3.0, 3.0, None]]}]},
        {"mower": [{"id": "M", "blades": 2.0, "seats": 1.0, "shed": "S", "track": line}], "shed": [{"id": "S"}]},
        {"covers": {"shell": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]}},
    ):
        mowers.agree(fields, True)


def test_a_unit_matters_only_beside_a_value(park: Pack) -> None:
    net = {"id": "N", "geometry": [[0, 0], [1, 0]]}
    for net_units, weight, good in [
        (None, None, True),
        ({"tested_with": "mm"}, None, True),
        ({"tested_with": "mm"}, 0.5, False),
        ({"tested_with": "g"}, 0.5, True),
        ({"tested_with": "kg"}, 0.5, True),
        ({"tested_with": None}, 0.5, False),
        ({}, 0.5, False),
        (None, 0.5, False),
    ]:
        units = {} if net_units is None else {"units": {"net": net_units}}
        park.agree({"net": [net, {**net, "id": "O", "tested_with": weight}], **units}, good)
    park.agree({"units": {"net": {"tested_with": "mm"}}}, True)


@pytest.mark.parametrize(
    ("table", "name", "value"), [("permit", "signed", True), ("permit", "signed", False), ("walk", "pace", 90)]
)
def test_a_plain_value_has_no_unit(park: Pack, table: str, name: str, value: object) -> None:
    row: dict[str, Any] = {"id": "P"}
    if table == "walk":
        row.update(geometry=[[0, 0], [1, 0]], kerb=["K"])
    units = {table: {name: "m"}}
    park.agree({table: [{**row, name: value}]}, True)
    park.agree({table: [{**row, name: value}], "units": units}, False)
    park.agree({table: [{**row, name: None}, {**row, "id": "Q"}], "units": units}, True)
    park.agree({"units": units}, True)


@pytest.mark.parametrize("unit", ["m", "mm", "um"])
def test_heights_are_whole_in_the_unit_of_the_survey(tmp_path: Path, unit: str) -> None:
    file = tmp_path / "schema.toml"
    head = 'name = "park"\nversion = 1\ncrs = "OGC:CRS84"\n[kind.Mower]\nabout = "A mower."\n'
    file.write_text(f'{head}[kind.Mower.track]\nabout = "A cut."\nholds = "line_z"\nunit = "{unit}"\ndatum = "bench"\n')
    pack = Pack(file)
    scale = {"m": 1_000_000, "mm": 1000, "um": 1}[unit]
    low, high = -(2_147_483_648_000 // scale), 2_147_483_647_000 // scale
    for z, good in [(low, True), (high, True), (0.0, True), (0.5, False), (None, False), (low - 1, False)]:
        pack.agree({"mower": [{"id": "M", "track": [[0, 0, z], [1, 0, 0]]}]}, good)
    pack.agree({"mower": [{"id": "M", "track": [[0, 0, high + 1], [1, 0, 0]]}]}, False)
    pack.agree({"mower": [{"id": "M", "track": None}, {"id": "N"}]}, True)


# `.lox-find.json` can lie beside them.
@pytest.mark.parametrize("file", sorted(PARK.glob("[a-z]*.json")), ids=lambda file: file.stem)
def test_every_map_of_the_park(park: Pack, file: Path) -> None:
    text = file.read_text()
    # An upright chute has no two places in plan, and only the loader measures.
    upright = [("schema.geometry", ["upright"])] if file.stem == "results" else []
    assert [(one["rule"], one["subjects"]) for one in park.problems(text)] == upright
    data = json.loads(text)
    park.validator.validate(data)
    for name, row in park.rows.items():
        for one in data.get(name, []):
            row.validate(one)


@pytest.mark.parametrize(
    ("rule", "note", "fields"),
    [
        ("schema.duplicate_id", "repeated ids", {"corner": [{"id": "A"}], "permit": [{"id": "A"}]}),
        ("schema.missing_target", "links to rows", {"corner": [{"id": "A", "part_of": "B"}]}),
        ("schema.wrong_link_kind", "wrong kind", {"corner": [{"id": "A", "part_of": "B"}], "permit": [{"id": "B"}]}),
        ("schema.geometry", "extent of geometry", {"slide": [{"id": "S", "geometry": [[0, 0], [10**9, 0]]}]}),
        ("schema.geometry", "two distinct positions", {"slide": [{"id": "S", "geometry": [[0, 0], [0, 0]]}]}),
        ("refused", "and coverage", {"covers": {"shell": [[0, 0], [10**10, 0], [0, 10**10]]}}),
        ("refused", "coverage outlines that cross themselves", {"covers": {"shell": [[0, 0], [9, 9], [9, 0], [0, 8]]}}),
        (
            "schema.invalid_number",
            "after conversion",
            {"pit": [{"id": "P", "geometry": {"shell": SHELL}, "depth": 2**52}], "units": {"pit": {"depth": "m"}}},
        ),
    ],
)
def test_what_only_the_loader_sees(park: Pack, rule: str, note: str, fields: dict[str, Any]) -> None:
    """The document says so once, and not again in each table."""
    data = {"crs": "OGC:CRS84", **fields}
    park.validator.validate(data)
    assert rule in [one["rule"] for one in park.problems(json.dumps(data))]
    assert json.dumps(park.document).count(note) == 1 and note in park.document["description"]


def test_an_area_may_cross_itself(park: Pack) -> None:
    park.agree({"pit": [{"id": "P", "geometry": {"shell": [[0, 0], [9, 9], [9, 0], [0, 8]]}}]}, True)


def test_a_repeated_name_is_gone_before_validation(park: Pack) -> None:
    text = '{"crs":"OGC:CRS84","post":null,"post":[]}'
    assert [one["rule"] for one in park.problems(text)] == ["refused"]
    park.validator.validate(json.loads(text))


def test_what_an_editor_shows(park: Pack) -> None:
    tables = park.document["$defs"]
    assert "frame" not in tables and "carries" not in tables["post"]["properties"]
    assert (tables["net"]["title"], tables["net"]["description"]) == ("Net", "A net to climb.")
    for table, name, text in [
        ("net", "id", "Unique across all tables. Use printable ASCII without spaces."),
        ("net", "posts", "Each id names a Post."),
        ("net", "tested_with", "Weight is displayed in kg. Specify the input unit under units."),
        ("net", "age_group", "Who it is made for. Null means none. Omit an unknown value."),
        ("net", "geometry", "Longitude then latitude in integer nanodegrees. Use zero longitude at a pole."),
        ("chute", "geometry", "Use zero longitude at a pole. Height in mm relative to park-bench-1."),
    ]:
        assert tables[table]["properties"][name]["description"].endswith(text)
    assert park.document["title"] == "park map (version 2)"
    assert park.document["description"].startswith("Supply [] for a known empty table. Omit an unknown table.")


N = 2**53
VALUES = json.loads(f"""[
  null, false, true, 0, 0.5, -1, 2.0, {N - 1}, {1 - N}, {N}, {-N}, {N - 1}.0, 1e300,
  "", " ", "P", "P@/%", "\\u007f", "\\u00e9", "all", "toddlers", "0", "{"P" * 64}", "{"P" * 65}",
  [], ["P"], ["P","P"], [null], [2], {{}}, {{"id":"P"}},
  [0,0], [0.0,1.0], [0,1,2], [1,0.1], [-180000000000,0], [180000000000,0], [179999999999.0,0],
  [0,90000000000], [0.0,90000000000.0], [1,90000000000], [0,-90000000000], [0,-90000000001],
  [[0,0]], [[0,0],[1,0]], [[0,0,null],[1,0,0]], [[0,0,0],[1,0]], [[0,0,0.5],[1,0,0]],
  [[0,0,-2147483648],[1,0,2147483647]], [[0,0,2147483648],[1,0,null]],
  [[0,0,-2147483648000],[1,0,2147483647000]], [[0,0,0],[1,0,2147483647001]],
  {{"shell":[[0,0],[1,0],[1,1]]}}, {{"shell":[[0,0],[1,0]]}}, {{"shell":[[0,0],[1,0],[1,1]],"holes":[]}}
]""")


@pytest.mark.parametrize(
    "row",
    [
        {"mower": {"id": "M", "shed": "S", "blades": 2}},
        {"shed": {"id": "S"}},
        {"post": {"id": "P", "geometry": [0, 0]}},
        {"net": {"id": "N", "geometry": [[0, 0], [1, 1]]}},
        {"walk": {"id": "W", "geometry": [[0, 0], [1, 1]], "kerb": ["K"]}},
        {"chute": {"id": "C", "geometry": [[0, 0, None], [1, 1, 0]]}},
        {"pit": {"id": "P", "geometry": {"shell": SHELL}}},
        {"permit": {"id": "P"}},
    ],
    ids=lambda row: next(iter(row)),
)
def test_one_field_at_a_time(mowers: Pack, row: dict[str, Any]) -> None:
    """Nobody knows the rows beyond the window, so that no link lacks its target."""
    [(table, seed)] = row.items()
    frame = {
        "covers": {"shell": [[0, 0], [10000, 0], [0, 10000]]},
        "units": {"net": {"tested_with": "g"}, "pit": {"depth": "um"}},
    }
    good = bad = 0
    for field in [*mowers.document["$defs"][table]["properties"], "carries", "typo"]:
        rest = {key: value for key, value in seed.items() if key != field}
        for changed in [rest, *({**rest, field: value} for value in VALUES)]:
            data = {"crs": "OGC:CRS84", **frame, table: [changed]}
            problems = mowers.problems(json.dumps(data))
            assert mowers.rows[table].is_valid(changed) == (not problems), (changed, problems)
            assert mowers.validator.is_valid(data) == (not problems), (changed, problems)
            good += not problems
            bad += bool(problems)
    assert good > 3 and bad > 50
