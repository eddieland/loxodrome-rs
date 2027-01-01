"""What a person writes as TOML is what a rule and the engine get, and a mistake is refused with its line."""

import importlib.util
import inspect
import json
import os
import re
import sys
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from loxodrome.rules import Schema, SchemaError, core, incoming
from loxodrome.rules.describe import markdown, typescript
from loxodrome.rules.load import printed, schema_at
from loxodrome.rules.quantities import Quantity
from loxodrome.rules.run import Map
from loxodrome.rules.schema import Thing, schema_of

EVERYTHING = """
name = "playground"
version = 3
crs = "OGC:CRS84"
limits_by = ["age_group", "corner"]

[quantity.Weight]
units = { g = 1, kg = 1_000 }

[kind.Corner]
about = 'A corner that is called "quiet" or "loud".'

[kind.Corner.geometry]
holds = "polygon"
required = true
about = "The plan."

[kind.Corner.things]
links = "Frame"
reverse = "corner"
about = "What stands in it."

[kind.Frame]
about = "What hangs or stands on posts."

[kind.Frame.geometry]
holds = "line"
required = true
about = "The plan."

[kind.Frame.height]
holds = "Length"
unit = "cm"
may_be_none = true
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
about = "What carries a net."

[kind.Post.geometry]
holds = "point"
required = true
about = "The plan."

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


def test_walks_in_id_and_incoming_order(tmp_path: Path) -> None:
    schema = _loaded(
        """
name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Walk]
about = "One walk."
[kind.Walk.next]
links = "Walk"
about = "Possible continuations."
[kind.Walk.after]
links = "Walk"
reverse = "next"
about = "Walks leading here."
""",
        tmp_path,
    )
    schema.layout = core.print_schema("layout", str(tmp_path / "schema.toml"))
    walk = schema.module.Walk
    for name in ("Z", "0"):
        rows = [
            {"id": name, "next": ["X"]},
            {"id": "A", "next": ["B", "B", "X"]},
            {"id": "X", "next": []},
            {"id": "B", "next": []},
        ]
        with closing(Map.of_rows(schema, {"crs": "OGC:CRS84", "walk": rows})):
            first, a, x, b = map(walk, core.things(0))
            assert a.next == (b, b, x)
            assert b.after == (a,)
            assert incoming(b, walk.after) == (a, a)
            assert x.after == ((a, first) if name == "Z" else (first, a))
            assert incoming(x, walk.after) == (first, a)
            assert incoming(first, walk.after) == ()
            with pytest.raises(TypeError, match="reverse"):
                incoming(a, walk.next)


@pytest.mark.parametrize("language", ["python", "typescript", "rust"])
def test_link_comments(tmp_path: Path, language: str) -> None:
    schema = tmp_path / "schema.toml"
    schema.write_text(EVERYTHING)
    text = core.print_schema(language, str(schema))
    assert "Each source once, in ascending map ID byte order." in text
    assert "Forward links in written order, including repeats." in text


def test_the_printed_classes_say_what_the_layout_says(tmp_path: Path) -> None:
    schema = _loaded(EVERYTHING, tmp_path)
    assert "Each source of `frame.corner` once, in ascending map ID byte order." in markdown(schema)
    assert "Forward links in written order, including repeats." in typescript(schema)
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
        assert " ".join((kind.__doc__ or "").split()) == said["about"]
        assert "shape" not in said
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
                "about": one.about,
            }
            for one in schema.of(kind)
            if one.owner is kind and one.name != "geometry"
        }
        assert found == {one["name"]: one for one in said["properties"] if one["name"] != "geometry"}
        assert said["is"] == [base.table for base in kind.__mro__[1:] if base in schema.all_kinds]
    units = {one.type.__name__: one.type.units for one in schema.properties if issubclass(one.type, Quantity)}
    assert units == layout["quantities"]


def test_required_single_link_is_inherited_and_changes_the_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import closing

    from loxodrome.rules.run import Map

    monkeypatch.chdir(tmp_path.parent)
    file = tmp_path / "schema.toml"
    text = EVERYTHING.replace('link = "Corner"\nmay_be_none = true', 'link = "Corner"')
    file.write_text(text)
    before = json.loads(printed("layout", file))
    file.write_text(text.replace('link = "Corner"', 'link = "Corner"\nrequired = true\nseverity = "info"'))
    schema = schema_at(tmp_path)
    layout = json.loads(schema.layout)
    assert before["format"] == layout["format"] == 3 and before["digest"] != layout["digest"]
    row = dict(id="N", geometry=[[0, 0], [10, 0]])
    with closing(Map.of_rows(schema, {"crs": "OGC:CRS84", "rope_net": [row]})) as on:
        [issue] = on.findings
        assert issue["key"] == "schema.required_link/N@corner" and issue["severity"] == "info"
        on.change({"crs": "OGC:CRS84", "rope_net": [dict(row, corner="C")]})
        assert not on.findings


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


GARDEN = """
name = "garden"
version = 1
crs = "OGC:CRS84"

[kind.Gate]
about = "An entrance to the garden."
"""


@pytest.mark.parametrize("sentinel", [b"# local gate\n", b"\xff", b""])
def test_load_preserves_an_unrecognized_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sentinel: bytes) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    (tmp_path / "schema.toml").write_text(GARDEN)
    kinds = tmp_path / "kinds.py"
    kinds.write_bytes(sentinel)
    with pytest.raises(SchemaError, match=r"kinds.py.*Move it aside.*lox check"):
        schema_at(tmp_path)
    assert kinds.read_bytes() == sentinel
    assert "kinds" not in sys.modules


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_header_survives_a_fresh_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, eol: str) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    file.write_text(GARDEN)
    kinds = tmp_path / "kinds.py"
    compatible = printed("python", file).replace("\n", eol).encode()
    kinds.write_bytes(compatible)
    assert schema_at(tmp_path).version == 1
    assert kinds.read_bytes() == compatible
    monkeypatch.delitem(sys.modules, "kinds")
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    assert schema_at(tmp_path).version == 2
    assert kinds.read_bytes() == printed("python", file).encode()
    monkeypatch.delitem(sys.modules, "kinds")


@pytest.mark.parametrize("edit", ["heading", "removed", "body", "extra line", "mixed newlines"])
def test_no_receipt_and_an_edit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: str) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file, kinds = tmp_path / "schema.toml", tmp_path / "kinds.py"
    file.write_text(GARDEN)
    original = printed("python", file).encode()
    changed = {
        "removed": original.partition(b"\n")[2],
        "heading": original.replace(b"sha256 ", b"sha256 a"),
        "body": original.replace(b"garden.", b"castle."),
        "extra line": original + b"# mine\n",
        "mixed newlines": original.replace(b"\n", b"\r\n", 1),
    }[edit]
    assert changed != original
    kinds.write_bytes(changed)
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    with pytest.raises(SchemaError, match="Move it aside"):
        schema_at(tmp_path)
    assert kinds.read_bytes() == changed


def test_preserve_edits_even_with_a_generated_heading(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    (tmp_path / "schema.toml").write_text(GARDEN)
    kinds = tmp_path / "kinds.py"
    assert schema_at(tmp_path).version == 1
    monkeypatch.delitem(sys.modules, "kinds")
    edited = kinds.read_bytes() + b"# local gate\n"
    kinds.write_bytes(edited)
    with pytest.raises(SchemaError, match="Move it aside"):
        schema_at(tmp_path)
    assert kinds.read_bytes() == edited
    kinds.rename(tmp_path / "saved")
    assert schema_at(tmp_path).version == 1
    monkeypatch.delitem(sys.modules, "kinds")


@pytest.mark.parametrize("existing", [False, True])
def test_cache_write_failure_leaves_the_gate_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    receipt = tmp_path / "__pycache__" / "kinds.py.sha256"
    if existing:
        file.write_text(GARDEN)
        assert schema_at(tmp_path).version == 1
        monkeypatch.delitem(sys.modules, "kinds")
    before = {path: path.read_bytes() for path in (kinds, receipt) if path.exists()}
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    replace = Path.replace

    def guarded(path: Path, target: Path) -> Path:
        if target == receipt:
            raise PermissionError("read-only cache")
        return replace(path, target)

    with patch.object(Path, "replace", guarded), pytest.raises(PermissionError, match="read-only cache"):
        schema_at(tmp_path)
    assert "kinds" not in sys.modules
    assert {path: path.read_bytes() for path in (kinds, receipt) if path.exists()} == before
    assert schema_at(tmp_path).version == 2
    monkeypatch.delitem(sys.modules, "kinds")


def test_refresh_respects_permissions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    file.write_text(GARDEN)
    schema_at(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds")
    original = kinds.read_bytes()
    kinds.chmod(0o444)
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    with pytest.raises(SchemaError, match="read-only"):
        schema_at(tmp_path)
    assert kinds.read_bytes() == original
    kinds.chmod(0o600)
    assert schema_at(tmp_path).version == 2
    assert kinds.stat().st_mode & 0o777 == 0o600
    monkeypatch.delitem(sys.modules, "kinds")


@pytest.mark.parametrize("second_save", [False, True])
def test_refresh_preserves_a_concurrent_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second_save: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    file.write_text(GARDEN)
    schema_at(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds")
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    rename = Path.rename

    def save(path: Path, target: Path) -> Path:
        if path != kinds:
            return rename(path, target)
        path.write_bytes(b"first save")
        result = rename(path, target)
        if second_save:
            path.write_bytes(b"second save")
        return result

    with patch.object(Path, "rename", save), pytest.raises(SchemaError) as error:
        schema_at(tmp_path)
    assert "kinds" not in sys.modules
    if second_save:
        [saved] = tmp_path.glob("__pycache__/kinds-*/original")
        assert str(saved) in str(error.value)
        assert saved.read_bytes() == b"first save"
        assert kinds.read_bytes() == b"second save"
    else:
        assert kinds.read_bytes() == b"first save"


def test_generation_without_links_preserves_an_open_writer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    with patch("os.link", side_effect=OSError("links unsupported")):
        file.write_text(GARDEN)
        assert schema_at(tmp_path).version == 1
        monkeypatch.delitem(sys.modules, "kinds")
        with kinds.open("ab") as writer:
            file.write_text(GARDEN.replace("version = 1", "version = 2"))
            assert schema_at(tmp_path).version == 2
            monkeypatch.delitem(sys.modules, "kinds")
            writer.write(b"# late save")
    [saved] = tmp_path.glob("__pycache__/kinds-*/original")
    assert saved.read_bytes().endswith(b"# late save")
    assert kinds.read_bytes() == printed("python", file).encode()


@pytest.mark.parametrize("locks", [True, False])
@pytest.mark.parametrize("existing", [False, True])
def test_two_writers_of_the_same_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: bool, locks: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    if existing:
        file.write_text(GARDEN)
        schema_at(tmp_path)
        monkeypatch.delitem(sys.modules, "kinds")
    before = [kinds.read_bytes()] if existing else []
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    link = os.link
    others: list[Future[Schema]] = []
    first = True

    def linking(path: Path, target: Path, *, follow_symlinks: bool = True) -> None:
        nonlocal first
        if target == kinds and first:
            first = False
            # The first writer stands just before its last step. The second one waits, or overtakes it without locks.
            # It stands for another process. In this one it would wait for its turn to import.
            others.append(pool.submit(inspect.unwrap(schema_at), tmp_path))
            assert bool(wait(others, timeout=0.2 if locks else 10).done) != locks
        link(path, target, follow_symlinks=follow_symlinks)

    with ThreadPoolExecutor(1) as pool, patch.object(os, "link", linking):
        if not locks:
            monkeypatch.setattr("fcntl.flock", Mock(side_effect=OSError("locks unsupported")))
        assert schema_at(tmp_path).version == 2
        assert others[0].result(10).version == 2
    written = printed("python", file).encode()
    assert kinds.read_bytes() == written
    cache = tmp_path / "__pycache__"
    assert (cache / "kinds.py.sha256").read_bytes() == sha256(written).digest()
    assert [saved.read_bytes() for saved in cache.glob("kinds-*/original")] == before
    monkeypatch.delitem(sys.modules, "kinds")


def test_the_wait_for_another_writer_ends(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    monkeypatch.setattr("loxodrome.rules.load._PATIENCE", 0.1)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    file.write_text(GARDEN)
    schema_at(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds")
    file.write_text(GARDEN.replace("version = 1", "version = 2"))

    def meanwhile(_: float) -> None:
        # The other writer moved the old file away and never came back. Someone saved the schema again.
        kinds.unlink(missing_ok=True)
        file.write_text(GARDEN.replace("version = 1", "version = 3"))

    monkeypatch.setattr("time.sleep", meanwhile)
    held = os.open(tmp_path, os.O_RDONLY)
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert schema_at(tmp_path).version == 3
    finally:
        os.close(held)
    assert kinds.read_bytes() == printed("python", file).encode()
    monkeypatch.delitem(sys.modules, "kinds")


def test_failed_rename_keeps_the_previous_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    file = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    receipt = tmp_path / "__pycache__" / "kinds.py.sha256"
    file.write_text(GARDEN)
    assert schema_at(tmp_path).version == 1
    monkeypatch.delitem(sys.modules, "kinds")
    before = (kinds.read_bytes(), receipt.read_bytes())
    file.write_text(GARDEN.replace("version = 1", "version = 2"))
    with (
        patch.object(Path, "rename", side_effect=PermissionError("busy")),
        pytest.raises(PermissionError, match="busy"),
    ):
        schema_at(tmp_path)
    assert (kinds.read_bytes(), receipt.read_bytes()) == before
    assert "kinds" not in sys.modules
    assert schema_at(tmp_path).version == 2
    monkeypatch.delitem(sys.modules, "kinds")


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
    schema_at(tmp_path)
    new = '[kind.Corner.size]\nholds = "number"\nabout = "x"\n\n[kind.Frame]'
    (tmp_path / "schema.toml").write_text(EVERYTHING.replace("[kind.Frame]", new))
    for _ in range(2):
        with pytest.raises(SchemaError, match="Restart Python"):
            schema_at(tmp_path)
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
            r"^schema.toml:31: Frame.height is a Length, .*'?ell",
        ),
        (lambda text: text.replace('unit = "kg"\n', ""), r"RopeNet.holds_up needs a unit: g, kg"),
        (lambda text: text.replace('links = "Post"', 'links = "Pole"'), r'RopeNet.posts links to "pole"'),
        (
            lambda text: text.replace('reverse = "corner"', 'reverse = "posts"'),
            r"Corner.things turns Frame.posts around",
        ),
        (lambda text: text.replace("may_be_none = true", 'may_be_none = "yes"', 1), r"true or false"),
        (lambda text: text.replace("at_least = 2", 'was = ["past"]'), r'a property has no "was"'),
        (lambda text: text.replace("at_least = 2", "atleast = 2"), r'a property has no "atleast"'),
        (lambda text: text.replace('limits_by = ["age_group"', 'limits_by = ["age"'), r"no kind has a property age"),
        (lambda text: text.replace('about = "Who made it."', ""), r"Post.maker needs `about"),
        (lambda text: text + "\n[kind.Post.maker]\n", r"this is no TOML"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.class"), r"Post.class has a name that is taken"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.table"), r"Post.table has a name that is taken"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.equals_"), r"Post.equals_ has a name that is taken"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.to_string"), r"Post.to_string has a name that is"),
        (lambda text: text.replace("Weight", "Readonly"), r"Readonly is the name of something else in code"),
        (lambda text: text.replace("kind.RopeNet.age_group", 'kind.RopeNet."über"'), r"^schema.toml:51: .*no name"),
        (lambda text: text.replace("quantity.Weight", "quantity.Length"), r"^schema.toml:7: Length is there already"),
        (lambda text: text.replace("g = 1,", "g = 1, mg = 0.001,"), r"the smallest unit counts 1"),
        (lambda text: text.replace("g = 1,", "g = 1, t = inf,"), r"the smallest unit counts 1"),
        (lambda text: text.replace("version = 3", "version = 20261224120000"), r"^schema.toml:3: version is a whole"),
        (lambda text: text.replace('"corner"]', '"count"]'), r"^schema.toml:5: limits_by: count is no text"),
        (lambda text: text.replace('reverse = "corner"', 'reverse = "corner"\nat_least = 1'), r"things follows from"),
        (lambda text: text.replace('reverse = "corner"', 'reverse = "corner"\nrequired = true'), r"forward link"),
        (lambda text: text.replace('link = "Corner"', 'link = "Corner"\nrequired = true'), r"may_be_none"),
        (lambda text: text.replace("at_least = 2", 'severity = "error"'), r"required forward link"),
        (lambda text: text.replace("at_least = 2", "may_be_none = true"), r"posts may be none anyway"),
        (lambda text: text.replace("kind.Post.count", "kind.Post.type"), r"Post.type has a name that is taken"),
        (
            lambda text: text.replace("kind.Post.count", "kind.Post.maker_"),
            r"Post.maker has the name of something else",
        ),
        (lambda text: text.replace("at_least = 2", "at_least = 3000000000"), r"asks for 3000000000 links"),
        (lambda text: text.replace('["toddlers", ', '["self", "is self", '), r"two choices that are one name"),
        (lambda text: text + "\n[kind.Tree]\n", r"^schema.toml:84: Tree needs `about"),
        (
            lambda text: text + measure(gives="Distance"),
            r"^schema.toml:84: sag gives \"Distance\", and that can be: a kind",
        ),
        (lambda text: text + measure(takes='{ one = "Pole" }'), r"sag takes one, \"Pole\", and that can be"),
        (lambda text: text + measure(takes="{}"), r"sag takes 0: it can take 1 to 8"),
        (lambda text: text + measure(takes='{ a_b = "Post", a__b = "Post" }'), r"two things that are one name"),
        (
            lambda text: text + measure().replace("[measure.sag]", "[measure.switch]"),
            r"^schema.toml:84: switch has a name",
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
        (lambda text: text.replace('is = "Frame"', 'is = "Rack"'), r"RopeNet needs an earlier kind"),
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


def test_edited_after_import_gives_a_usable_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = Path("east gate")
    folder.mkdir()
    (folder / "schema.toml").write_text(GARDEN)
    monkeypatch.delitem(sys.modules, "east gate.kinds", raising=False)
    schema_at(folder)
    kinds = folder / "kinds.py"
    kinds.write_bytes(b"# park entrance")
    for imported in (True, False):
        if not imported:
            monkeypatch.delitem(sys.modules, "east gate.kinds")
        with pytest.raises(SchemaError, match="kinds.py.*Move it aside.*lox check 'east gate'"):
            schema_at(folder)
        assert kinds.read_bytes() == b"# park entrance"


@pytest.mark.parametrize("when", ["write", "invalidate", "restore", "install"])
def test_refresh_never_removes_a_late_edit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delitem(sys.modules, "kinds", raising=False)
    schema = tmp_path / "schema.toml"
    kinds = tmp_path / "kinds.py"
    schema.write_text(GARDEN)
    schema_at(tmp_path)
    original = kinds.read_bytes()
    monkeypatch.delitem(sys.modules, "kinds")
    schema.write_text(GARDEN.replace("version = 1", "version = 2"))
    first, second = b"# east entrance", b"# west entrance"
    exposed = False
    chmod, unlink, rename, link = os.fchmod, Path.unlink, Path.rename, os.link

    def changing(fd: int, mode: int) -> None:
        nonlocal exposed
        if when == "write" and kinds.exists() and os.path.samestat(kinds.stat(), os.fstat(fd)):
            exposed = True
            kinds.write_bytes(first)
        chmod(fd, mode)

    def clearing(path: Path, missing_ok: bool = False) -> None:
        if when == "invalidate" and path.suffix == ".pyc":
            kinds.write_bytes(first)
            raise PermissionError("cache is read-only")
        unlink(path, missing_ok=missing_ok)

    def moving(path: Path, target: Path) -> Path:
        if path == kinds and when == "restore":
            kinds.write_bytes(first)
        if target == kinds:
            kinds.write_bytes(second)
        return rename(path, target)

    def linking(path: Path, target: Path, *, follow_symlinks: bool = True) -> None:
        if target == kinds and when in ("restore", "install"):
            kinds.write_bytes(second)
        link(path, target, follow_symlinks=follow_symlinks)

    with (
        patch.object(os, "fchmod", changing),
        patch.object(Path, "unlink", clearing),
        patch.object(Path, "rename", moving),
        patch.object(os, "link", linking),
    ):
        if when == "write":
            schema_at(tmp_path)
            monkeypatch.delitem(sys.modules, "kinds")
        elif when == "invalidate":
            with pytest.raises(PermissionError):
                schema_at(tmp_path)
            assert kinds.read_bytes() == first
            return
        else:
            with pytest.raises(SchemaError, match="Recover"):
                schema_at(tmp_path)
    [saved] = tmp_path.glob("__pycache__/kinds-*/original")
    assert not exposed
    assert saved.read_bytes() == (first if when == "restore" else original)
    assert kinds.read_bytes() == (printed("python", schema).encode() if when == "write" else second)
