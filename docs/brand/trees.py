"""Draw the three-tree example from its rows and the judge's recorded results."""

import json
from pathlib import Path

trees = json.loads(Path("data/rows.json").read_text())["tree"]
trial = json.loads(Path("run.json").read_text())["tried"]
[finding] = trial["findings"]
[gap] = trial["gaps"]
assert gap["reason"] == "missing_value" and gap["about"] == "apples"
assert not trial["stopped"]


def chart(ink: str, leaf: str, warning: str, paper: str) -> str:
    """Place each tree by longitude on the park's single row."""
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 128" '
        f'font-family="sans-serif" font-size="16" text-anchor="middle" fill="{ink}">',
        "<title>Trial results for tree.load</title>",
        f'<path d="M44 78H556" stroke="{ink}" opacity=".35"/>',
    ]
    for tree in trees:
        name = tree["id"]
        key = f"tree.load/{name}"
        lon, lat = tree["geometry"]
        assert lat == 0 and name in ("A", "B", "C")
        color = leaf
        if key == finding["key"]:
            assert finding["at"] == {"lon_ndeg": lon, "lat_ndeg": lat}
            assert tree["apples"] == finding["measured"]
            label = f"Finding · {finding['measured']} exceeds {finding['limit']['value']}"
            color = warning
        elif key == gap["key"]:
            assert "apples" not in tree
            label = "Gap · count missing"
            color = ink
        else:
            assert key in trial["passed"]
            label = f"Pass · {tree['apples']} apples"

        parts.extend(
            [
                f'<g transform="translate({100 + lon / 50:g} 0)">',
                f'<path stroke="{ink}" stroke-width="5" d="M0 48V78"/>',
                f'<path fill="{color}" d="M-16 61a17 17 0 0 1-9-32 25 25 0 0 1 50 0 17 17 0 0 1-9 32Z"/>',
                f'<text y="99" font-weight="bold">{name}</text>',
                f'<text y="120" fill="{color}">{label}</text>',
            ]
        )
        if "apples" in tree:
            for x, y in [(0, 21), (-17, 41), (17, 41), (0, 49)][: tree["apples"]]:
                parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{paper}"/>')
        else:
            parts.append(f'<text y="48" font-size="34" fill="{paper}">?</text>')
        parts.append("</g>")
    return "\n".join([*parts, "</svg>", ""])


folder = Path(__file__).parent
(folder / "trees.svg").write_text(chart("#02243d", "#11634f", "#b33016", "#ffffff"))
(folder / "trees-dark.svg").write_text(chart("#f7f1e6", "#78d7b9", "#ff9073", "#0d1117"))
