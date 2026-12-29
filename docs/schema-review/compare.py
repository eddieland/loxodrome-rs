"""Measure the twelve specimens and score the saved first answers. Needs Python 3.11 or later.

These readers only cover the examples here. They are not importers for user data.
"""

import argparse
import ast
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import tomllib

HERE = Path(__file__).parent
FORMS = {
    "tables": "tables.toml",
    "inline": "inline.toml",
    "short": "short.toml",
    "classes": "classes.py.txt",
    "park": "park",
    "cue": "cue",
}
Record = dict[str, Any]


def _field(text: str) -> Record:
    spec, about = text.split(" | ", 1)
    result: Record = {}
    if spec.startswith("choice "):
        rest = spec.removeprefix("choice ")
        result["choice"], end = json.JSONDecoder().raw_decode(rest)
        words = rest[end:].split()
    elif spec.startswith(("link ", "links ")):
        name, target, *words = spec.split()
        result[name] = target
    else:
        name = next((s for s in ("whole number", "yes or no") if spec.startswith(s)), spec.split()[0])
        result["holds"] = name
        words = spec[len(name) :].split()
    while words:
        key = words.pop(0)
        if key == "min":
            result["at_least"] = int(words.pop(0))
        elif key in ("none", "required"):
            result["may_be_none" if key == "none" else key] = True
        elif key in ("unit", "datum", "height_severity", "reverse"):
            result[key] = words.pop(0)
        else:
            raise ValueError(key)
    return dict(result, about=about)


def _park(text: str) -> Record:
    data: Record = {}
    kind: Record = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if line.startswith("  "):
            key, spec = line.strip().split(": ", 1)
            kind[key] = _field(spec)
            continue
        key, rest = line.split(" ", 1)
        if key == "kind":
            head, about = rest.split(" | ", 1)
            name, _, parent = head.partition(" is ")
            kind = {"about": about}
            if parent:
                kind["is"] = parent
            data.setdefault("kind", {})[name] = kind
        elif key in ("quantity", "measure", "shared"):
            name, val = rest.split(" ", 1)
            data.setdefault(key, {})[name] = json.loads(val)
        else:
            data[key] = json.loads(rest)
    return data


def _classes(text: str) -> Record:
    data: Record = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign):
            data[ast.unparse(node.targets[0])] = ast.literal_eval(node.value)
            continue
        assert isinstance(node, ast.ClassDef)
        kind: Record = {"about": ast.get_docstring(node, clean=False)}
        parent = ast.unparse(node.bases[0])
        if parent != "Kind":
            kind["is"] = parent
        for attr in node.body[1:]:
            assert isinstance(attr, ast.Assign) and isinstance(attr.value, ast.Call)
            assert ast.unparse(attr.value.func) == "field" and not attr.value.args
            kind[ast.unparse(attr.targets[0])] = {k.arg: ast.literal_eval(k.value) for k in attr.value.keywords}
        data.setdefault("kind", {})[node.name] = kind
    return data


def _read(form: str, text: str) -> Record:
    if form == "classes":
        return _classes(text)
    if form == "cue":
        return dict(json.loads(subprocess.check_output(["cue", "export", "-"], input=text.encode())))
    if form == "park":
        return _park(text)
    data = tomllib.loads(text)
    if form == "short":
        for kind in data["kind"].values():
            for k, v in kind.items():
                if k not in ("is", "about"):
                    kind[k] = _field(v)
    return data


def _toml(value: Any) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml(v)}" for k, v in value.items()) + " }"
    return json.dumps(value)


def _print(binary: str, data: Record, file: Path) -> list[bytes]:
    file.write_text("".join(f"{k} = {_toml(v)}\n" for k, v in data.items()))
    return [subprocess.check_output([binary, form, file]) for form in ("layout", "python", "rust", "typescript")]


def _words(data: Record, raw: str) -> int:
    words = [data["name"], *(s[2:] for s in raw.splitlines() if s.startswith("# "))]
    for name, kind in data["kind"].items():
        words.extend([name, kind["about"]])
        for key, field in kind.items():
            if isinstance(field, dict):
                words.extend([key, field["about"], field.get("datum", ""), *field.get("choice", [])])
    for key, spec in data.get("quantity", {}).items():
        words.extend([key, *spec["units"]])
    for key, spec in data.get("shared", {}).items():
        words.extend([key, spec["why"]])
    for key, spec in data.get("measure", {}).items():
        words.extend([key, spec["about"], *spec["takes"]])
    return sum(map(len, words))


def _tokens(texts: list[str]) -> list[int]:
    script = """
const enc = require("js-tiktoken").getEncoding("o200k_base");
const inputs = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(inputs.map(text => enc.encode(text).length)));
"""
    return list(json.loads(subprocess.check_output(["node", "-e", script], input=json.dumps(texts).encode())))


def _edits(park: str, form: str, text: str) -> tuple[int, int, int, int]:
    # The same insertion at the end of the first kind, then a separate local rename.
    kind, old, new = ("Corner", "part_of", "within") if park == "park" else ("Section", "survey_day", "observed_day")
    answer = (HERE / "trials" / (form + ".answers")).read_text().split("\n---\n")[0]
    indent = {"park": "  ", "classes": "    ", "cue": "    "}.get(form, "")
    added = indent + answer + "\n"
    if form == "tables":
        added = "\n" + added.replace("kind.Hut.", f"kind.{kind}.")
    start = text.index(old)
    pos = text.index("\n\n", start) + 1 if form != "cue" else text.index("\n  }", start) + 1
    plus = text[:pos] + added + text[pos:]
    renamed = text.replace(old, new, 1)
    original = _read(form, text)
    original["kind"][kind]["seats"] = EXPECTED["seats"]
    assert _read(form, plus) == original
    original = _read(form, text)
    fields = original["kind"][kind]
    fields[new] = fields.pop(old)
    assert _read(form, renamed) == original
    before = text[:start].split("\n")[-1] + text[start:].split("\n")[0] + "\n"
    after = before.replace(old, new)
    return len(added.splitlines()), len(added), len(before), len(after)


def _compare(binary: str, file: Path) -> None:
    texts = {}
    for park in ("park", "quarry"):
        for form, suffix in FORMS.items():
            path = HERE / "forms" / f"{park}.{suffix}"
            if park == "park" and form == "tables":
                path = Path("tests/park/schema.toml")
            texts[park, form] = path.read_text()
    for ((park, form), text), tokens in zip(texts.items(), _tokens(list(texts.values())), strict=True):
        model = _read(form, text)
        if form == "tables":
            original = model
            own = _words(model, text)
            baseline = _print(binary, model, file)
        if form in ("tables", "inline"):
            file.write_text(text)
            for mode, expected in zip(("layout", "python", "rust", "typescript"), baseline, strict=True):
                assert subprocess.check_output([binary, mode, file]) == expected, (park, form, mode)
        assert model == original, (park, form)
        assert _print(binary, model, file) == baseline, (park, form)
        lines = text.splitlines()
        print(
            park,
            form,
            len(lines),
            len(text),
            tokens,
            own,
            f"{1 - own / len(text):.1%}",
            max(map(len, lines)),
            json.loads(baseline[0])["digest"],
            _edits(park, form, text),
        )


# Explicit answers independent of the syntax cards and saved responses.
EXPECTED = {
    "seats": dict(holds="whole number", about="Seats still fitted."),
    "staffed": dict(holds="yes or no", about="Keeper present."),
    "width": dict(holds="Length", unit="cm", about="Door width."),
    "spare": dict(holds="Mass", unit="kg", may_be_none=True, about="Spare ballast."),
    "state": dict(choice=["open", "on-loan", "shut"], about="Use at noon."),
    "berth": dict(link="Dock", may_be_none=True, about="Reserved berth."),
    "calls": dict(links="Dock", at_least=2, about="Calls in order."),
    "fleet": dict(links="Boat", reverse="home", about="Boats kept here."),
    "route": dict(
        holds="line_maybe_z",
        required=True,
        unit="mm",
        datum="east-sill",
        height_severity="warning",
        about="Walk to the water.",
    ),
    "ticket": dict(holds="text", about='Keeper\'s "open" sign.'),
}


def _score(binary: str, file: Path) -> None:
    frames = {
        "tables": '[kind.Hut]\nabout = "Store."\n{}',
        "classes": 'class Hut(Kind):\n    "Store."\n    {}',
        "park": "kind Hut | Store.\n  {}",
        "cue": 'kind: {{Hut: {{about: "Store."\n{}\n}}}}',
    }
    for form in FORMS:
        answers = (HERE / "trials" / (form + ".answers")).read_text().strip().split("\n---\n")
        for (name, wanted), answer in zip(EXPECTED.items(), answers, strict=True):
            text = frames.get(form, frames["tables"]).format(answer)
            kind = _read(form, text)["kind"]["Hut"]
            assert kind == {"about": "Store.", name: wanted}, (form, name, kind)
            data = {
                "name": "Lake",
                "version": 1,
                "crs": "OGC:CRS84",
                "quantity": {"Mass": {"units": {"g": 1, "kg": 1000}}},
                "kind": {
                    "Hut": kind,
                    "Boat": {"about": "Skiff.", "home": {"link": "Hut", "about": "Home."}},
                    "Dock": {"about": "Berth."},
                },
            }
            _print(binary, data, file)
        print(form, len(answers), "matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    with TemporaryDirectory() as directory:
        exe = parser.parse_args().binary
        scratch = Path(directory) / "test.toml"
        _compare(exe, scratch)
        _score(exe, scratch)
