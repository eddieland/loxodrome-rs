"""Reconstructed probes, distinct from the original review. Run with uv run python -m bench.settings_probes."""

import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Any

from loxodrome.rules import rule, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, schema_at

# Each slot takes exactly one VALUE. Include equal-looking values of different types.
SLOTS = [
    ('limit=AtMost("max_posts", value=VALUE)', 2, 1),
    ('limit=AtMost("max_posts", value=2, range=VALUE)', (1, 4), (0, 3)),
    ('limit=AtMost("max_posts", value=2, why=VALUE)', "Two posts", "One post"),
    ('limit=AtMost("max_posts", value=Shared(VALUE))', "posts", "gates"),
    ('numbers=[Input("count", value=VALUE)]', 1, True),
    ("severity=VALUE", "warning", "error"),
    ("trial=VALUE", True, 1),
    ("exceptions=[When(VALUE, off=True)]", {"staffed": True}, {"staffed": True, "covered": False}),
    ("exceptions=[When(any_of=VALUE, off=True)]", [{"staffed": True}], [{"staffed": True}, {"covered": False}]),
    ('exceptions=[When({"staffed": True}, limits=VALUE)]', {}, {"max_posts": 1}),
]
EDITS = [
    "pass",
    "VALUE = replacement",
    "(VALUE := replacement)",
    "globals()['VALUE'] = replacement",
    "vars(owner).update(VALUE=replacement)",
    "setattr(owner, 'VALUE', replacement)",
    "owner.VALUE = replacement",
    "change(owner)",
    "import probe_helper",
    "import probe_helper; restore = True",
]


def _probe(file: Path, slot: str, initial: object, replacement: object, edit: str) -> str:
    module = ModuleType("probe_rule")
    module.__file__ = str(file)
    sys.modules[module.__name__] = module
    observed = []

    def observe(*args: Any, **kwargs: Any) -> Any:
        # Record the live object independently, before any restore at the end of the module.
        observed.append(repr(module.VALUE))
        return rule(*args, **kwargs)

    def change(owner: ModuleType) -> None:
        if isinstance(replacement, dict):
            for key, value in replacement.items():
                owner.VALUE.setdefault(key, value)
        elif isinstance(replacement, list):
            owner.VALUE.append(replacement[-1])
        else:
            owner.VALUE = replacement

    args = slot if slot.startswith("limit=") else 'limit=AtMost("max_posts", value=2), ' + slot
    file.write_text(f"""
from loxodrome.rules import AtMost, Input, Measured, Shared, When
from tests.park.kinds import Frame
VALUE = {initial!r}
{edit}

@rule("frame.posts", version=1, {args})
def count(frame: Frame) -> Measured:
    "Count the posts."
    return Measured(frame.written(Frame.posts))

if restore:
    owner.VALUE = {initial!r}
""")
    vars(module).update(owner=module, rule=observe, change=change, replacement=replacement, restore=False)
    sys.modules.pop("probe_helper", None)
    exec(compile(file.read_bytes(), str(file), "exec"), vars(module))
    assert observed == [repr(initial if edit == "pass" else replacement)]
    try:
        author = settings.read(file)
        Loaded(module, file, author)
    except SchemaError as error:
        assert f"{file}:" in str(error), error
        return "refused"
    direct = file.read_text().replace(args, args.replace("VALUE", observed[0]))
    try:
        reference = settings.read(file, direct.encode())
    except SchemaError:
        return "wrong"
    return "right" if author.text == reference.text else "wrong"


def main() -> None:
    """Exercise the settings boundary before any schema validation."""
    schema_at(Path("tests/park"))
    with TemporaryDirectory() as tmp:
        sys.path.insert(0, tmp)
        file = Path(tmp) / "probe_rule.py"
        file.with_name("probe_helper.py").write_text("import probe_rule as owner\nowner.change(owner)\n")
        counts = Counter(_probe(file, *slot, edit) for slot in SLOTS for edit in EDITS)
        print(", ".join(f"{counts[k]} {k}" for k in ("right", "refused", "wrong")))
        assert counts == {"right": len(SLOTS), "refused": len(SLOTS) * (len(EDITS) - 1)}


if __name__ == "__main__":
    main()
