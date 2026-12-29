"""Replay the schema review from the repository root. See ../schema-review.md."""

import argparse
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
KINDS = """
Section Bench DrinkingTap Lamp Gate Pier Path Bridge Boat Tree Shelter Fountain
Court Fence Bin Sign Kiosk Bed Arch Maze Slide Ramp Rail Swing Dock
Raft Hut Steps Table Pond Jetty Lodge Tunnel Lookout Trail NestBox Stage
Shed Pump TunnelMouth Cairn Statue Sundial Buoy Wall Lantern Well Crossing
Canopy Deck Chute Roof Rope Ladder Ring Stand Rock Hedge Pergola Planter
""".split()
FIELDS = {
    "survey_day": ('holds = "whole number"', "Days since 2020-01-01."),
    "surveyor": ('holds = "text"', "Initials on the field sheet."),
    "state": ('choice = ["open", "closed", "work"]', "Public access that day."),
    "section": ('link = "Section", may_be_none = true', "Enclosing section. None at the root."),
    "plate": ('holds = "text"', "Inventory mark on site."),
    "lit": ('holds = "yes or no"', "Has a working light."),
    "visits": ('holds = "whole number"', "Inspections so far."),
    "width": ('holds = "Length", unit = "cm"', "Widest span in plan."),
    "repaired_day": ('holds = "whole number", may_be_none = true', "Same epoch. None if never repaired."),
    "spot": ('holds = "point", required = true', "Where the plate was read."),
}


def inventory(count: int, fields: int, *, inline: bool = False, parent: bool = False) -> str:
    """Write Quarry Park. The first section encloses the others."""
    lines = ['name = "Quarry Park"', "version = 1", 'crs = "OGC:CRS84"', 'limits_by = ["state"]']
    kinds = KINDS[:count]
    if parent:
        kinds = ["SurveyItem", *kinds]
    for kind in kinds:
        words = "".join((" " + c.lower()) if c.isupper() else c for c in kind)
        lines.extend(["", f"[kind.{kind}]", f'about = "The{words} on the inventory."'])
        if parent and kind != "SurveyItem":
            lines.append('is = "SurveyItem"')
            continue
        for name, (spec, about) in list(FIELDS.items())[:fields]:
            if inline:
                lines.append(f'{name} = {{ {spec}, about = "{about}" }}')
            else:
                lines.extend(
                    [
                        "",
                        f"[kind.{kind}.{name}]",
                        *([spec] if spec.startswith("choice") else spec.split(", ")),
                        f'about = "{about}"',
                    ]
                )
    return "\n".join(lines) + "\n"


# Each pair changes one place in Marsh Garden. An empty anchor appends a declaration.
CHANGES = [
    ('name = "Marsh Garden"', ""),
    ("version = 1", 'version = "1"'),
    ('crs = "OGC:CRS84"', ""),
    ("OGC:CRS84", "EPSG:4326"),
    ("limits_by", "limit_by"),
    ('["state"]', '["status"]'),
    ('["state"]', '["beam"]'),
    ("[quantity.Mass]", "[quantity.Length]"),
    ("g = 1,", "g = 10,"),
    ('link = "Dock"', 'link = "Dock"\nunit = "m"'),
    ('unit = "kg"', 'unit = "m"'),
    ('unit = "cm"', ""),
    ('holds = "Mass"', 'holds = "Weight"'),
    ("[kind.Dock]", "[kind.dock]"),
    ('about = "A rowing boat for hire."', ""),
    ("[kind.Dock]", '[kind.Dock]\nis = "Boat"'),
    ("[kind.Boat]", '[kind.Boat]\nis = "Boat"'),
    ("[kind.Boat.beam]", "[kind.Boat.class]"),
    ("[kind.Boat.beam]", "[kind.Boat.constructor]"),
    ("[kind.Boat.beam]", "[kind.Boat.state_]"),
    ("", '[kind.BoatState]\nabout = "Repair record."'),
    ("[kind.Boat.beam]", "[kind.Boat.home]"),
    ("at_least", "atleast"),
    ("may_be_none = true", 'may_be_none = "true"'),
    ("may_be_none = true", "required = true"),
    ('link = "Dock"', 'link = "Quay"'),
    ('links = "Boat"', 'link = "Boat"'),
    ('reverse = "home"', 'reverse = "berth"'),
    ('reverse = "home"', 'reverse = "home"\nat_least = 1'),
    ("at_least = 1", "at_least = -1"),
    ("at_least = 1", "may_be_none = true"),
    ('link = "Dock"', 'link = "Dock"\nholds = "text"'),
    ('["ready", "on-loan", "in-repair"]', "[]"),
    ('"in-repair"', '"on_loan"'),
    ('datum = "marsh-sill"', ""),
    ('unit = "mm"', 'unit = "cm"'),
    ('holds = "line_z"', 'holds = "line"'),
    ("required = true", 'required = true\nheight_severity = "warn"'),
    ("", '[kind.Boat.bow]\nholds = "point"\nabout = "Front of boat."'),
    ("", '[measure.switch]\nabout = "Test."\ntakes = { boat = "Boat" }\ngives = "Length"'),
]


def parks() -> dict[str, str]:
    """Return all inputs, including two spellings of the same inventories."""
    return {
        "grove": (HERE / "grove.toml").read_text(),
        "marsh": (HERE / "marsh.toml").read_text(),
        "quarry": inventory(25, 4),
        "inline": inventory(25, 4, inline=True),
        "parent": inventory(25, 4, parent=True),
        "large": inventory(60, 10),
        "compact": inventory(60, 10, inline=True),
    }


def mistakes(text: str) -> list[str]:
    """Return the forty attempts, then three independent errors in one file."""
    results = []
    for old, new in CHANGES:
        assert not old or text.count(old) == 1, old
        results.append(text.replace(old, new) if old else text + "\n" + new + "\n")
    assert len(set(results)) == 40
    for number in (11, 26, 36):
        text = text.replace(*CHANGES[number - 1])
    return [*results, text]


def main(binary: str, folder: Path, against: list[str]) -> None:
    """Print kind and property counts, line counts, digests and actual messages."""
    paths = [
        Path(line) for line in subprocess.check_output(["git", "ls-files", "*schema.toml"], text=True).splitlines()
    ]
    outputs = {}
    for stem, text in parks().items():
        file = folder / f"{stem}.toml"
        file.write_text(text)
        paths.append(file)
    for file in paths:
        formats = ("layout", "python", "rust", "typescript")
        result = [subprocess.check_output([binary, form, file]) for form in formats]
        for other in against:
            for form, expected in zip(formats, result, strict=True):
                assert subprocess.check_output([other, form, file]) == expected, (other, form, file)
        layout = json.loads(result[0])
        kinds = layout["kinds"]
        print(
            file,
            len(kinds),
            sum(len(k["properties"]) for k in kinds),
            layout["digest"],
            len(file.read_text().splitlines()),
            *(len(b.splitlines()) for b in result),
        )
        if file.parent == folder:
            outputs[file.stem] = result
    assert outputs["quarry"] == outputs["inline"] and outputs["large"] == outputs["compact"]
    for number, text in enumerate(mistakes(parks()["marsh"]), 1):
        file = folder / f"case{number:02}.toml"
        file.write_text(text)
        trial = subprocess.run([binary, "layout", file], capture_output=True, text=True, check=False)
        assert trial.returncode == 2, (file, trial.returncode)
        print(number, trial.stderr.strip().replace(str(folder) + "/", ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("directory", type=Path, help="new folder for the park and mistake files")
    parser.add_argument("--against", action="append", default=[], help="compare another lox-schema binary")
    args = parser.parse_args()
    args.directory.mkdir()
    main(args.binary, args.directory, args.against)
