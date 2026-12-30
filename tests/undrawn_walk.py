"""The park's joined path on a walk with no drawing, for saved and printed reports."""

import json
import shutil
import sys
from pathlib import Path


def project(folder: Path) -> Path:
    """Keep the unlocated table cases independent of the park's drawn centre line."""
    park = Path(__file__).parent / "park"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    schema = (park / "schema.toml").read_text().split("[measure.")[0]
    before, after = schema.split("[kind.Walk.geometry]")
    (folder / "schema.toml").write_text(before + after[after.index("[kind.") :])
    return park


def pace(folder: Path) -> None:
    park = project(folder)
    source = park / "rules/walk_pace.py"
    code = source.read_text().replace("tests.park.kinds", f"{folder.name}.kinds")
    rules = folder / "rules"
    (rules / source.name).write_text(code.replace("[(0, 0), (1, 0)], ", ""))
    shutil.copy(source.with_suffix(".toml"), rules)


def prepare(folder: Path, pinned: bool) -> Path:
    """Remove the centre line so only the constructed line can supply a pin."""
    park = project(folder)
    rules = folder / "rules"
    rows = json.loads((park / "walks.json").read_text())
    for row in rows["walk"]:
        del row["geometry"]
    path = folder / "walks.json"
    path.write_text(json.dumps(rows))
    source = park / "rules/walk_middle.py"
    code = source.read_text().replace("tests.park.kinds", f"{folder.name}.kinds")
    code = code.replace("[(0, width / 2), (length, width / 2)], ", "")
    if not pinned:
        code = code.replace(".at(_half(across))", ".show(middle=_half(across))").replace("at=(", "middle=(")
    (rules / source.name).write_text(code)
    shutil.copy(source.with_suffix(".toml"), rules)
    return path


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), sys.argv[2] == "pin")
