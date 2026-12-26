"""What a person writes as TOML is what a rule and the engine get, and a mistake is refused with its line."""

import importlib.util
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from loxodrome.rules import Schema, core
from loxodrome.rules.load import schema_at
from loxodrome.rules.quantities import Quantity
from loxodrome.rules.schema import Thing, schema_of

EVERYTHING = """
name = "playground"
version = 3
limits_by = ["age_group", "corner"]

[quantity.Weight]
units = { g = 1, kg = 1_000 }

[kind.Corner]
is = "area"
about = 'A corner that is called "quiet" or "loud".'

[kind.Corner.things]
links = "Frame"
reverse = "corner"
about = "What stands in it."

[kind.Frame]
is = "line"
was = ["Rack"]
about = "What hangs or stands on posts."

[kind.Frame.height]
holds = "Length"
unit = "cm"
may_be_none = true
was = ["tallness"]
about = "From the ground to its top. None: it hangs from a tree."

[kind.Frame.corner]
link = "Corner"
may_be_none = true
about = "Where it stands."

[kind.RopeNet]
is = "Frame"
about = "A net to climb."

[kind.RopeNet.holds_up]
holds = "Weight"
unit = "kg"
about = "The weight that it was tested with."

[kind.RopeNet.age_group]
choice = ["toddlers", "all"]
about = "Who it is made for."

[kind.RopeNet.posts]
links = "Post"
at_least = 2
about = "The posts that carry it."

[kind.Post]
is = "point"
about = "What carries a net."

[kind.Post.count]
holds = "whole number"
about = "How many ropes end here."

[kind.Post.lean]
holds = "number"
about = "Steps for each step up."

[kind.Post.painted]
holds = "yes or no"
about = "Whether it has paint."

[kind.Post.maker]
holds = "text"
about = "Who made it."
"""


def _loaded(text: str, folder: Path) -> Schema:
    file = folder / "printed_kinds.py"
    (folder / "schema.toml").write_text(text)
    file.write_text(core.print_schema("python", (folder / "schema.toml").as_posix()))
    found = importlib.util.spec_from_file_location(file.stem, file)
    assert found and found.loader
    module = importlib.util.module_from_spec(found)
    sys.modules[file.stem] = module
    found.loader.exec_module(module)
    return schema_of(module)


def test_the_printed_classes_say_what_the_layout_says(tmp_path: Path) -> None:
    schema = _loaded(EVERYTHING, tmp_path)
    layout = json.loads(core.print_schema("layout", (tmp_path / "schema.toml").as_posix()))
    kinds = {kind["name"]: kind for kind in layout["kinds"]}
    assert (schema.name, schema.version, list(schema.limits_by)) == ("playground", 3, ["age_group", "corner"])
    # Every kind has its class, also `Frame`, which a net is a sort of.
    assert {kind.table: kind.__name__ for kind in schema.all_kinds} == {
        table: kind["class"] for table, kind in kinds.items()
    }
    # Whoever reads either counts the same.
    assert [kind.table for kind in schema.kinds] == [name for name, kind in kinds.items() if kind["number"] is not None]
    assert [kind["number"] for kind in kinds.values()] == [0, None, 1, 2]
    for kind in schema.all_kinds:
        said = kinds[kind.table]
        assert (kind.shape, " ".join((kind.__doc__ or "").split())) == (said["shape"], said["about"])
        found = {
            one.name: {
                "number": one.number,
                "name": one.name,
                "type": one.type.table if issubclass(one.type, Thing) else one.type.__name__,
                "unit": one.unit,
                "optional": one.optional,
                "choices": list(one.choices) if one.choices else None,
                "link": "" if not (one.links or one.reverse_of) else "several" if one.several else "one",
                "at_least": one.at_least,
                "reverse_of": one.reverse_of.name if one.reverse_of else None,
                "old_names": one.old_names,
                "about": one.about,
            }
            for one in schema.of(kind)
            if one.owner is kind
        }
        assert found == {one["name"]: one for one in said["properties"]}
        assert said["is"] == [base.table for base in kind.__mro__[1:] if base in schema.all_kinds]
    units = {one.type.__name__: one.type.units for one in schema.properties if issubclass(one.type, Quantity)}
    assert units == layout["quantities"]
    assert kinds["frame"]["old_names"] == {"rack": "Rack"}


def test_a_layout_says_which_words_lie_beside_it(tmp_path: Path) -> None:
    file = tmp_path / "schema.toml"
    file.write_text(EVERYTHING)

    def said() -> tuple[str, dict[str, str]]:
        layout = json.loads(core.print_schema("layout", file.as_posix()))
        return layout["digest"], layout["words"]

    alone, none = said()
    (tmp_path / "words.py").write_text("x")
    (tmp_path / "words.rs").write_text("y")
    (tmp_path / "words.wasm").write_bytes(b"\xff")
    with_words, words = said()
    # Whatever the language is, also one that nobody here knows.
    assert (none, list(words), alone) == ({}, ["words.py", "words.rs", "words.wasm"], with_words)
    (tmp_path / "words.py").write_text("z")
    assert said()[1]["words.py"] != words["words.py"]
    # A text for people changes nothing for a rule. A unit does.
    file.write_text(EVERYTHING.replace("From the ground", "Up"))
    assert said()[0] == alone
    file.write_text(EVERYTHING.replace("kg = 1_000", "kg = 1_001"))
    assert said()[0] != alone


def test_a_unit_is_no_larger_than_every_program_can_write(tmp_path: Path) -> None:
    file = tmp_path / "schema.toml"
    file.write_text(EVERYTHING.replace("kg = 1_000", "kg = 9007199254740992"))
    with pytest.raises(ValueError, match="counts less than"):
        core.print_schema("layout", file.as_posix())


def test_any_text_can_stand_in_the_schema(tmp_path: Path) -> None:
    odd = 'a\\U"""\n\u0301\u2028'
    text = EVERYTHING.replace('name = "playground"', f"name = {json.dumps(odd)}")
    text = text.replace('"toddlers"', json.dumps(odd)).replace('"Who made it."', json.dumps("x " + odd))
    text = text.replace("version = 3", "version = 0x10")
    schema = _loaded(text, tmp_path)
    assert (schema.name, schema.version) == ('a\\U""" \u0301', 16)
    assert odd in next(one.choices for one in schema.properties if one.name == "age_group" and one.choices)
    assert next(one.about for one in schema.properties if one.name == "maker") == 'x a\\U""" \u0301'


def test_an_older_schema_is_not_in_use(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for version in (3, 4, 3):
        (tmp_path / "schema.toml").write_text(EVERYTHING.replace("version = 3", f"version = {version}"))
        monkeypatch.delitem(sys.modules, "kinds", raising=False)
        assert schema_at(tmp_path).version == version


def test_classes_and_core_count_the_same_after_a_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    (tmp_path / "schema.toml").write_text(EVERYTHING)
    before = schema_at(tmp_path).layout
    new = '[kind.Corner.size]\nholds = "number"\nabout = "x"\n\n[kind.Frame]'
    (tmp_path / "schema.toml").write_text(EVERYTHING.replace("[kind.Frame]", new))
    schema = schema_at(tmp_path)
    # The classes of this process are the old ones, so the core has to be told of those.
    assert (schema.layout, "size" in [one.name for one in schema.properties]) == (before, False)
    monkeypatch.delitem(sys.modules, "kinds")


def measure(takes: str = '{ one = "Post" }', gives: str = '"Length"', about: str = "x") -> str:
    """A measurement, as a schema declares it."""
    gives = gives if gives[0] in '"{' else f'"{gives}"'
    return f'\n[measure.sag]\nabout = "{about}"\ntakes = {takes}\ngives = {gives}\nmay_be_none = true\n'


@pytest.mark.parametrize(
    ("change", "wrong"),
    [
        (
            lambda text: text.replace('unit = "cm"', 'unit = "ell"'),
            r"^schema.toml:23: Frame.height is a Length, .*'?ell",
        ),
        (lambda text: text.replace('unit = "kg"\n', ""), r"RopeNet.holds_up needs a unit: g, kg"),
        (lambda text: text.replace('links = "Post"', 'links = "Pole"'), r'RopeNet.posts links to "pole"'),
        (
            lambda text: text.replace('reverse = "corner"', 'reverse = "posts"'),
            r"Corner.things turns Frame.posts around",
        ),
        (lambda text: text.replace("may_be_none = true", 'may_be_none = "yes"', 1), r"true or false"),
        (lambda text: text.replace('was = ["tallness"]', 'was = ["corner"]'), r"Frame.corner is a name of"),
        (lambda text: text.replace("at_least = 2", "atleast = 2"), r'a property has no "atleast"'),
        (lambda text: text.replace('limits_by = ["age_group"', 'limits_by = ["age"'), r"no kind has a property age"),
        (lambda text: text.replace('about = "Who made it."', ""), r"Post.maker needs `about"),
        (lambda text: text + "\n[kind.Post.maker]\n", r"this is no TOML"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.class"), r"Post.class has a name that is taken"),
        (
            lambda text: text.replace("kind.Post.count", "kind.Post.heights_um"),
            r"Post.heights_um has a name that is taken",
        ),
        (lambda text: text.replace("kind.Post.count", "kind.Post.table"), r"Post.table has a name that is taken"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.equals_"), r"Post.equals_ has a name that is taken"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.to_string"), r"Post.to_string has a name that is"),
        (lambda text: text.replace("Weight", "Readonly"), r"Readonly is the name of something else in code"),
        (lambda text: text.replace("kind.RopeNet.age_group", 'kind.RopeNet."über"'), r"^schema.toml:4\d: .*no name"),
        (lambda text: text.replace('["tallness"]', '["how tall"]'), r'^schema.toml:23: Frame.height was "how tall"'),
        (lambda text: text.replace('was = ["Rack"]', 'was = ["Length"]'), r"Length is the name of a quantity"),
        (lambda text: text.replace("quantity.Weight", "quantity.Length"), r"^schema.toml:6: Length is there already"),
        (lambda text: text.replace("g = 1,", "g = 1, mg = 0.001,"), r"the smallest unit counts 1"),
        (lambda text: text.replace("g = 1,", "g = 1, t = inf,"), r"the smallest unit counts 1"),
        (lambda text: text.replace("version = 3", "version = 20261224120000"), r"^schema.toml:3: version is a whole"),
        (lambda text: text.replace('"corner"]', '"count"]'), r"^schema.toml:4: limits_by: count is no text"),
        (lambda text: text.replace('reverse = "corner"', 'reverse = "corner"\nat_least = 1'), r"things follows from"),
        (lambda text: text.replace("at_least = 2", "may_be_none = true"), r"posts may be none anyway"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.type"), r"Post.type has a name that is taken"),
        (
            lambda text: text.replace("kind.Post.count", "kind.Post.maker_"),
            r"Post.maker has the name of something else",
        ),
        (lambda text: text.replace("at_least = 2", "at_least = 3000000000"), r"asks for 3000000000 links"),
        (lambda text: text.replace('["toddlers", ', '["self", "is self", '), r"two choices that are one name"),
        (lambda text: text + "\n[kind.Tree]\n", r"^schema.toml:7\d: Tree needs `about"),
        (
            lambda text: text + measure(gives="Distance"),
            r"^schema.toml:7\d: sag gives \"Distance\", and that can be: a kind",
        ),
        (lambda text: text + measure(takes='{ one = "Pole" }'), r"sag takes one, \"Pole\", and that can be"),
        (lambda text: text + measure(takes="{}"), r"sag takes 0: it can take 1 to 8"),
        (lambda text: text + measure(takes='{ a_b = "Post", a__b = "Post" }'), r"two things that are one name"),
        (
            lambda text: text + measure().replace("[measure.sag]", "[measure.switch]"),
            r"^schema.toml:7\d: switch has a name",
        ),
        (lambda text: text + measure(takes='{ lox = "Post" }'), r"takes lox, which has a name that is taken"),
        (lambda text: text + measure(takes='{ new = "Post" }'), r"takes new, which has a name that is taken"),
        (lambda text: text + measure(takes='{ yield = "Post" }'), r"takes yield, which has a name that is taken"),
        (lambda text: text + measure(takes='{ one = { lists = "Post" } }'), r'takes or gives has no "lists"'),
        (lambda text: text + measure(gives='{ list = "Post" }'), r"gives a list, which can be empty"),
        (lambda text: text + measure(about=""), r"sag does not say what it measures"),
        (lambda text: text + measure().replace("measure.sag", "measure.while"), r"while has a name that is taken"),
        (
            lambda text: text + measure().replace("measure.sag", "measure.memory"),
            r"memory has a name that something else",
        ),
        (lambda text: text + measure() + measure().replace("measure.sag", "measure.sag_"), r"sag has a name that some"),
        (lambda text: text.replace('is = "Frame"', 'is = "Rack"'), r"RopeNet is a point, a line, an area or none"),
    ],
)
def test_a_mistake_is_refused_with_its_line(
    change: Callable[[str], str], wrong: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = change(EVERYTHING)
    assert text != EVERYTHING
    monkeypatch.chdir(tmp_path)
    Path("schema.toml").write_text(text)
    with pytest.raises(ValueError) as told:
        core.print_schema("layout", "schema.toml")
    assert re.search(wrong, str(told.value)), told.value


def test_a_measurement_makes_no_rule_old(tmp_path: Path) -> None:
    file = tmp_path / "schema.toml"
    file.write_text(EVERYTHING)
    before = json.loads(core.print_schema("layout", str(file)))
    takes = '{ z = "Line", a = "whole number", list = { list = "Post" } }'
    file.write_text(EVERYTHING + measure(takes, "Weight"))
    now = json.loads(core.print_schema("layout", str(file)))
    assert (before["digest"], before["measures"]) == (now["digest"], {})
    # In the order in which they are written, and with no module.
    assert now["measures"]["sag"] == {
        "about": "x",
        "names": ["z", "a", "list"],
        "takes": ["Line", "whole number", {"list": "Post"}],
        "gives": "Weight",
        "may_be_none": True,
        "edition": None,
    }
    (tmp_path / "measures").mkdir()
    (tmp_path / "measures" / "old.wasm").write_bytes(b"\0asm\1\0\0\0")
    assert json.loads(core.print_schema("layout", str(file)))["measures"]["sag"]["edition"] is None


def test_row_types_include_fine_heights(tmp_path: Path) -> None:
    from loxodrome.rules.describe import typescript

    rows = typescript(_loaded(EVERYTHING, tmp_path))
    assert rows.count("heights_um?: number[] | null") == rows.count("heights_mm?: number[] | null") > 0
