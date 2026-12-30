"""Transform a case in row format, keeping the schema and ids consistent."""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from typing import Any

Record = dict[str, Any]
GEOMETRY = {"point", "line", "line_maybe_z", "line_z", "polygon"}


class Layout:
    """Concrete tables, including inherited columns."""

    def __init__(self, schema: Record, sections: list[Record]) -> None:
        self.units = schema["quantities"]
        self.classes = {k["name"]: k["class"] for k in schema["kinds"]}
        self.fields = {
            k["name"]: {
                p["name"]: p | {"owner": base["class"]}
                for base in schema["kinds"]
                if base["name"] in [k["name"], *k["is"]]
                for p in base["properties"]
            }
            for k in schema["kinds"]
            if k["number"] is not None
        }
        primary = sections[0]
        self.ownership = "precedes" in primary.get("reads", [])
        self.drawn_only = bool({"near_thing_drawn", "near_place_drawn"}.intersection(primary.get("reads", [])))
        reads = {name for _, name in primary.get("properties", [])}
        self.reads = (
            reads
            | {
                p["reverse_of"]
                for fields in self.fields.values()
                for name, p in fields.items()
                if name in reads and p["reverse_of"]
            }
            | {name for exc in primary["rule"].get("exceptions", []) for name in exc["where"]}
        )
        # Native readers and custom measurements may use literal indices.
        self.opaque = not reads or bool(primary.get("measures"))
        self.fixed = {
            value
            for s in sections
            for exc in s["rule"].get("exceptions", [])
            for name, value in exc["where"].items()
            if isinstance(value, str) and any(fields.get(name, {}).get("link") for fields in self.fields.values())
        }

    def rows(self, data: Record) -> Iterator[tuple[str, int, Record]]:
        """Give each address followed by its row."""
        for table in self.fields:
            for i, row in enumerate(data[table]):
                yield table, i, row

    def vertices(self, data: Record) -> Iterator[list[Any]]:
        """Read coordinates in place, including shells."""
        for table, _, row in self.rows(data):
            yield from self._vertices(table, row)

    def _vertices(self, table: str, row: Record) -> Iterator[list[Any]]:
        for name, p in self.fields[table].items():
            value = row.get(name)
            if p["link"] or p["type"] not in GEOMETRY:
                continue
            if isinstance(value, list):
                if p["type"] == "point":
                    yield value
                else:
                    yield from value
            elif isinstance(value, dict):
                yield from value.get("shell", [])

    def window(self, data: Record, index: int) -> tuple[Record, int]:
        """Clip a small equatorial drawing at a meridian, preserving contact.

        Only remove rows provably on the far side. The equator and a
        meridian are planes through Earth's centre, even at the dateline.
        Their half-spaces contain entire segments and filled polygons with
        all vertices on that side. Elsewhere it is safe to keep extra rows.
        """
        points = {row["id"]: list(self._vertices(t, row)) for t, _, row in self.rows(data)}
        vertices = [p for shape in points.values() for p in shape]
        anchor = vertices[(index // 2) % len(vertices)] if vertices else [0, 0]
        side = 1 if index % 2 == 0 else -1
        span = 500_000_000  # half a degree, beyond a generated drawing

        def wrap(x: int) -> int:
            return (x + 180_000_000_000) % 360_000_000_000 - 180_000_000_000

        edge = anchor[0]
        if index % 4 == 2:
            # Also exercise successful searches well inside a window.
            edge = wrap(edge - side * span // 2)
        far = wrap(edge + side * span)
        low, high = -span, span
        if index % 8 == 1:
            high = anchor[1]
        elif index % 8 == 5:
            low = anchor[1]
        shell = [[edge, low], [far, low], [far, high], [edge, high]]
        keep = set()
        touches = 0
        for name, shape in points.items():
            if shape and all(side * wrap(x - edge) < 0 for x, *_ in shape):
                continue
            # Away from the equator a parallel bows. At the corner's
            # meridian the bound is exact, even for a vertical segment.
            at_edge = all(wrap(x - edge) == 0 for x, *_ in shape)
            if shape and (low == 0 or at_edge) and all(y < low for _, y, *_ in shape):
                continue
            if shape and (high == 0 or at_edge) and all(y > high for _, y, *_ in shape):
                continue
            keep.add(name)
            touches += any(wrap(x - edge) == 0 and low <= y <= high for x, y, *_ in shape)

        # Do not cut a forward link, including links from retained extras.
        links: dict[str, list[str]] = {}
        for table, _, row in self.rows(data):
            targets: list[str] = []
            for name, p in self.fields[table].items():
                if p["link"] and row.get(name) is not None:
                    targets.extend(row[name] if p["link"] == "several" else [row[name]])
            links[row["id"]] = targets
        pending = list(keep)
        while pending:
            for target in links.get(pending.pop(), []):
                if target not in keep:
                    keep.add(target)
                    pending.append(target)
        covers: Record = {"shell": shell}
        part = data | {"covers": covers}
        for table in self.fields:
            part[table] = [row for row in data[table] if row["id"] in keep]
            if index % 4 == 3 and len(part[table]) == len(data[table]):
                covers.setdefault("kinds", {})[table] = "world"
        return part, touches

    def cuts(self, data: Record) -> list[list[int]]:
        """Make distinct first vertices belong to different workers."""
        points = list(self.vertices(data))
        return [sorted({p[axis] for p in points})[1:] for axis in (0, 1)]

    def rename(self, data: Record) -> tuple[Record, dict[str, str]]:
        """Keep literal selectors fixed and preserve declared pair ownership."""
        changed = deepcopy(data)
        ids = sorted(row["id"] for _, _, row in self.rows(changed) if row["id"] not in self.fixed)
        prefix = "u"
        while any(str(v).startswith(prefix) for v in self.fixed):
            prefix += "u"
        if self.ownership:
            # Generated ids are short ASCII names. Appending the lowest
            # graphic character preserves even prefix order (t1_1, t1_10).
            names = {old: old + "!" for old in ids if old + "!" not in self.fixed}
        else:
            names = {old: f"{prefix}{i:04}" for i, old in enumerate(reversed(ids))}
        for table, _, row in self.rows(changed):
            row["id"] = names.get(row["id"], row["id"])
            for name, p in self.fields[table].items():
                val = row.get(name)
                if not p["link"] or val is None or isinstance(val, dict):
                    continue
                if p["link"] == "several":
                    row[name] = [names.get(x, x) for x in val]
                else:
                    row[name] = names.get(val, val)
        return changed, {v: k for k, v in names.items()}

    def omissions(self, data: Record) -> Iterator[tuple[str, int, str, int | None]]:
        """Only optional evidence. Keep the set of judgements fixed."""
        for table, i, row in self.rows(data):
            for name, p in self.fields[table].items():
                if name not in row or p.get("required") and p["type"] != "line_maybe_z":
                    continue
                value = row[name]
                if isinstance(value, dict) and p["type"] != "polygon":
                    continue
                if not p["link"] and p["type"] == "line_maybe_z" and value is not None:
                    for j, point in enumerate(value):
                        if point[2] is not None:
                            yield table, i, name, j
                if not p.get("required"):
                    yield table, i, name, None

    def omit(self, data: Record, index: int) -> Iterator[tuple[Record, str, str | None]]:
        """Leave out one field or survey height, never replace it with a default."""
        cells = list(self.omissions(data))
        if not self.opaque:
            cells = [c for c in cells if c[2] in self.reads or c[3] is not None]
        if cells:
            # Bound work on wide schemas. Rotate through up to four cells
            # independently, including individual unknown heights.
            for n in range(min(4, len(cells))):
                table, i, name, j = cells[(index + n) % len(cells)]
                changed = deepcopy(data)
                row = changed[table][i]
                if j is None:
                    del row[name]
                else:
                    row[name][j][2] = None
                p = self.fields[table][name]
                drawing = j is None and not p["link"] and p["type"] in GEOMETRY
                label = f"{row['id']}.{name}" + ("" if j is None else f"[{j}].height")
                yield changed, label, row["id"] if drawing else None

    def edit(self, data: Record, index: int) -> tuple[Record, Record] | None:
        """A different snapshot and a real replacement that restores this case."""
        rows = list(self.rows(data))
        if not rows:
            return None
        table, i, row = rows[index % len(rows)]
        before = deepcopy(data)
        changed = before[table][i]
        positions = list(self.vertices({k: [changed] if k == table else [] for k in self.fields}))
        if positions and index % 2 == 0:
            for point in positions:
                point[0] = (point[0] + 180_000_010_000) % 360_000_000_000 - 180_000_000_000
        else:
            candidates = [name for name in changed if name != "id" and not self.fields[table][name].get("required")]
            if candidates:
                del changed[candidates[index % len(candidates)]]
            elif positions:
                for point in positions:
                    point[1] += 1000
            elif fields := [n for n in changed if n != "id" and not self.fields[table][n]["link"]]:
                name = min(fields)
                changed[name] = 0 if changed[name] else 1
            else:
                # Removing a required target can invalidate another row.
                before[table].pop(i)
                for t, _, other in self.rows(before):
                    for name, p in self.fields[t].items():
                        if p.get("required") and p["link"]:
                            targets = other.get(name)
                            if row["id"] == targets or isinstance(targets, list) and row["id"] in targets:
                                return None
        return before, {"crs": data["crs"], "units": data["units"], table: [row]}

    def smaller(self, data: Record) -> Iterator[Record]:
        """Try closed row deletions, then columns, list members, vertices and values."""
        # Try deleting targets and their links before merging targets of
        # the same kind. Four links need not require four different posts.
        for merge in (False, True):
            for table, i, row in self.rows(data):
                if merge and len(data[table]) < 2:
                    continue
                smaller = deepcopy(data)
                smaller[table].pop(i)
                replacement = smaller[table][0]["id"] if merge else None
                used = False
                broken = False
                for t, _, other in self.rows(smaller):
                    for name, p in self.fields[t].items():
                        ids = other.get(name)
                        if p["link"] == "one" and ids == row["id"]:
                            if merge:
                                other[name] = replacement
                            else:
                                broken |= bool(p.get("required"))
                                del other[name]
                            used = True
                        elif p["link"] == "several" and isinstance(ids, list) and row["id"] in ids:
                            other[name] = [replacement if v == row["id"] else v for v in ids if merge or v != row["id"]]
                            used = True
                            broken |= bool(p.get("required") and not other[name])
                if not broken and (not merge or used):
                    yield smaller
        for table, i, row in self.rows(data):
            for name in sorted(row.keys() - {"id"}):
                if name not in self.fields[table]:
                    continue
                p, value = self.fields[table][name], row[name]
                if not p.get("required"):
                    smaller = deepcopy(data)
                    del smaller[table][i][name]
                    yield smaller
                if isinstance(value, (float, int)) and value:
                    for n in _simpler(value):
                        smaller = deepcopy(data)
                        smaller[table][i][name] = n
                        yield smaller
                vertices = value.get("shell", []) if isinstance(value, dict) else value
                if p["link"] and p.get("required") and isinstance(vertices, list) and len(vertices) <= 1:
                    continue
                if isinstance(vertices, list) and p["type"] != "point":
                    for j in range(len(vertices)):
                        if p["link"] or len(vertices) > (3 if p["type"] == "polygon" else 2):
                            smaller = deepcopy(data)
                            path = smaller[table][i][name]
                            (path["shell"] if isinstance(path, dict) else path).pop(j)
                            yield smaller
        for i, point in enumerate(self.vertices(data)):
            for axis, v in enumerate(point):
                if v:
                    for n in _simpler(v):
                        # Keep a dateline witness together. Don't move a
                        # single vertex thousands of kilometres inland.
                        if axis == 0 and abs(v) > 90_000_000_000:
                            break
                        smaller = deepcopy(data)
                        list(self.vertices(smaller))[i][axis] = n
                        yield smaller


def _simpler(value: float) -> Iterator[int | bool]:
    if isinstance(value, bool):
        yield False
        return
    yield 0
    if abs(value) > 1:
        yield 1 if value > 0 else -1
    if abs(value) >= 4:
        yield int(value / 2)
