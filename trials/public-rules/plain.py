"""Independent CPython checks on the same prepared records. Missing keys are unknown."""

from itertools import combinations, pairwise
from math import acos, ceil, degrees, dist, floor, hypot, prod
from typing import Any

import numpy as np
from scipy.integrate import quad
from shapely import LineString, Point, Polygon, box

Row = dict[str, Any]
Result = dict[str, int | None]


class Skip(Exception):
    """The input is ineligible or incomplete."""


class Plain:
    """A dictionary index in place of engine rows and typed link access."""

    def __init__(self, rows: dict[str, list[Row]]) -> None:
        self.tables = rows
        self.rows = {r["id"]: r for table in rows.values() for r in table}

    def run(self, name: str, kind: str, link: str | None) -> Result:
        """Keep the measured failures and represent a gap by None. Passes have no entry."""
        result: Result = {}
        check = getattr(self, "_" + name)
        for row in self.tables.get(kind, []):
            subject = row["id"]
            if link and link not in row:
                result[subject] = None
                continue
            for target in row[link] if link else (None,):
                try:
                    value = check(row, self.rows[target]) if target else check(row)
                    if value is not None:
                        result[subject + "/" + target if target else subject] = value
                except (KeyError, Skip):
                    result[subject] = None
        return result

    def _xy(self, key: str) -> tuple[float, float]:
        p = self.rows[key]
        return p["x_m"], p["y_m"]

    def _xyz(self, key: str) -> tuple[float, float, float]:
        return (*self._xy(key), self.rows[key]["z_m"])

    def _path(self, key: str) -> list[tuple[float, float]]:
        return [self._xy(i) for i in self.rows[key]["vertices"]]

    def _polygon(self, key: str) -> Polygon:
        row = self.rows[key]
        return Polygon(self._path(row["shell"]), [self._path(h) for h in row["holes"]])

    def _jo15(self, r: Row) -> int | None:
        if min(r["lanes"], r["forward"] or 0, r["backward"] or 0) < 0:
            raise Skip
        excess = (r["forward"] or 0) + (r["backward"] or 0) - r["lanes"]
        return excess if excess > 0 else None

    def _id09(self, r: Row) -> int | None:
        if r["status"] == "created":
            raise Skip
        saved = r["status"] == "unchanged" or r["base_fixme"]
        return 1 if saved and r["fixme"] else None

    def _ll01(self, r: Row) -> int | None:
        refs = [self.rows[i]["id"] for i in r["refs"]]
        return 1 if any(a == b for a, b in pairwise(refs)) else None

    def _kr01(self, r: Row) -> int | None:
        location = self._xy(r["location"])
        group = {}
        for key in r["peers"]:
            peer = self.rows[key]
            if self._xy(peer["location"]) == location:
                group[self.rows[peer["location"]]["node"]] = peer["elevation"]
        if (
            len(group) > 1
            and min(group) == self.rows[r["location"]]["node"]
            and len(set(group.values()) - {None}) < len(group)
        ):
            return 1
        return None

    def _qg18(self, r: Row) -> int | None:
        length = dist(self._xy(r["a"]), self._xy(r["b"]))
        return floor(length * 1e6) if 0.1 < length < 2 else None

    def _at11(self, r: Row) -> int | None:
        a, b, c = [self._xy(r[k]) for k in "abc"]
        left, right = dist(a, b), dist(b, c)
        if not left * right:
            raise Skip
        cosine = (left**2 + right**2 - dist(a, c) ** 2) / (2 * left * right)
        if not 80 <= degrees(acos(min(1, max(-1, cosine)))) <= 140:
            return None
        samples = [
            tuple((1 - t) ** 2 * x + 2 * t * (1 - t) * y + t**2 * z for x, y, z in zip(a, b, c))
            for t in (0, 0.25, 0.5, 0.75, 1)
        ]
        d = min(dist(b, s) for s in samples)
        return ceil(d * 1e6) if d > 1 and d / (left + right) > 0.15 else None

    def _ll02(self, r: Row) -> int | None:
        points = [self._xy(r[k]) for k in "abc"]
        product = prod(dist(a, b) for a, b in combinations(points, 2))
        return 1 if product < 1e-20 or 4 * Polygon(points).area / product > 0.5 else None

    def _ll03(self, r: Row) -> int | None:
        if not r["others"]:
            raise Skip
        xy = self._xy(r["sample"])
        other = min(r["others"], key=lambda i: dist(xy, self._xy(i)))
        gap = dist(self._xyz(r["sample"]), self._xyz(other))
        return floor(gap * 1e6) if gap < 0.05 else None

    def _oi05(self, r: Row) -> int | None:
        segments = list(pairwise(self._path(r["path"])))
        if not segments or any(a == b for a, b in segments):
            raise Skip
        if len({frozenset(edge) for edge in segments}) != len(segments):
            return 2
        for (a, b), (c, d) in combinations(segments, 2):
            if {a, b} & {c, d}:
                continue
            if (b[0] - a[0]) * (d[1] - c[1]) != (b[1] - a[1]) * (d[0] - c[0]):
                if LineString([a, b]).intersects(LineString([c, d])):
                    return 1
        return None

    def _jo32(self, r: Row) -> int | None:
        a, b = self.rows[r["first"]], self.rows[r["second"]]
        one, two = [[s["a"], s["b"]] for s in (a, b)]
        lines = [LineString([self._xy(key) for key in pair]) for pair in (one, two)]
        if (a["layer"] or 0) != (b["layer"] or 0) or a["level"] != b["level"]:
            return None
        ids = [{self.rows[key]["node"] for key in pair} for pair in (one, two)]
        return 1 if not ids[0] & ids[1] and lines[0].intersects(lines[1]) else None

    def _qg16(self, r: Row) -> int | None:
        x, y = self._xy(r["spot"])
        query = box(x - 0.1, y - 0.1, x + 0.1, y + 0.1)
        for key in r["lines"]:
            vertices = self._path(key)
            if query.intersects(LineString(vertices).envelope):
                for (a, b), (c, d) in pairwise(vertices):
                    length = hypot(c - a, d - b)
                    if length and abs((x - a) * (d - b) - (y - b) * (c - a)) / length < 0.1:
                        return None
        return 1

    def _qg17(self, r: Row) -> int | None:
        x, y = self._xy(r["spot"])
        query = box(x - 0.01, y - 0.01, x + 0.01, y + 0.01)
        polygons = [self._polygon(i) for i in r["areas"]]
        hits = [p for p in polygons if query.intersects(p.envelope)]
        return None if hits and all(p.is_valid and p.contains(Point(x, y)) for p in hits) else 1

    def _os05(self, r: Row) -> int | None:
        path = self._path(r["path"])
        if not path:
            raise Skip
        pitch = Point(path[0]) if len(path) == 1 else LineString(path)
        for key in r["sites"]:
            site = self._polygon(key)
            if self.rows[key]["site"] in ("camping", "caravan") and site.is_valid and site.covers(pitch):
                return None
        return 1

    def _os01(self, r: Row) -> int | None:
        if any(self.rows[r[k]]["layer"] is not None for k in ("first", "second")):
            raise Skip
        a, b = self._polygon(r["first"]), self._polygon(r["second"])
        if not a.is_valid or not b.is_valid:
            raise Skip
        size = a.intersection(b).area
        if size > 0:
            return 2 if size / min(a.area, b.area) > 0.1 else 1
        return None

    def _os21(self, r: Row) -> int | None:
        entries = r["register"]
        if r["code"] and self.rows[r["code"]]["entries"]:
            return None
        candidates = (self.rows[i] for i in entries)
        eligible = (e for e in candidates if not e["code"] or not self.rows[e["code"]]["boxes"])
        best = min(
            ((dist(self._xy(r["spot"]), self._xy(e["spot"])), e["id"]) for e in eligible),
            default=(float("inf"), ""),
            key=lambda hit: hit[0],
        )
        return 1 if best[0] <= 50 else None

    def _coeffs(self, key: str) -> list[float]:
        return [self.rows[key][letter] for letter in "abcd"]

    def _od06(self, r: Row) -> int | None:
        _, b, c, d = self._coeffs(r["u"])
        _, f, g, h = self._coeffs(r["v"])
        length = r["length_m"]

        def speed(t: float) -> float:
            return hypot(b + 2 * c * t + 3 * d * t * t, f + 2 * g * t + 3 * h * t * t)

        measured = quad(speed, 0, 1, epsabs=1e-9, epsrel=1e-12)[0]
        return 1 if length < measured - 0.001 or length > measured + 0.001 else None

    def _od08(self, r: Row) -> int | None:
        a, b, c, d = [x - y for x, y in zip(self._coeffs(r["left"]), self._coeffs(r["right"]))]
        roots = np.roots([3 * d, 2 * c, b])
        xs = [0.0, 1.0] + [float(x.real) for x in roots if x.imag == 0]
        return 1 if any(a + b * x + c * x * x + d * x**3 < -1e-6 for x in xs) else None

    def _od27(self, r: Row, target: Row) -> int | None:
        hits = sum(dist(self._xy(r[i]), self._xy(target[j])) < 0.01 for i in "ab" for j in "ab")
        need = 2 if len(r["targets"]) == 1 else 1
        return hits - need if hits < need else None

    def _ll10(self, r: Row, link: Row) -> int | None:
        for key in self.rows[link["target"]]["immediate"]:
            back = self.rows[key]
            if back["side"] != link["side"]:
                return None if back["target"] == r["id"] else 1
        return 1

    def _walk(self, key: str, direction: str) -> set[str]:
        seen = set()
        stack = [key]
        while stack:
            here = stack.pop()
            if here not in seen:
                seen.add(here)
                stack.extend(self.rows[here][direction])
        return seen

    def _jo08(self, r: Row) -> int | None:
        component = self._walk(r["id"], "outgoing") & self._walk(r["id"], "incoming")
        if len(component) > 1 and r["node"] == min(self.rows[i]["node"] for i in component):
            return len(component)
        return None

    def _kr08(self, r: Row) -> int | None:
        if r["seed"] or r["mode"] != "road":
            return None
        todo = [r]
        seen = set()
        while todo:
            road = todo.pop()
            if road["seed"]:
                return None
            if road["id"] not in seen:
                seen.add(road["id"])
                for node in road["path"]:
                    todo.extend(
                        self.rows[i]
                        for i in self.rows[node]["ways"]
                        if self.rows[i]["mode"] in {"road", "ferry", "parking"}
                    )
        return 1

    def _at14(self, r: Row) -> int | None:
        if r["base_m"] is None:
            raise Skip
        todo = [r]
        seen = {r["id"]}
        while todo:
            part = todo.pop()
            base = part["base_m"] or 0
            if base <= 0 or part["node"] < r["node"]:
                return None
            polygon = self._polygon(part["footprint"])
            for key in part["neighbors"]:
                nxt = self.rows[key]
                if key in seen or base > nxt["top_m"] or part["top_m"] < (nxt["base_m"] or 0):
                    continue
                if polygon.relate_pattern(self._polygon(nxt["footprint"]), "T********"):
                    seen.add(key)
                    todo.append(nxt)
        return 1

    def _au03(self, r: Row) -> int | None:
        if r["planar"] or len(r["boundary"]) < 3:
            raise Skip
        data = np.array([self._xyz(i) for i in r["boundary"]])
        centre = data.mean(axis=0)
        centered = data - centre
        normal = np.linalg.eigh(centered.T @ centered)[1][:, 0]
        error = abs(np.dot(self._xyz(r["spot"]) - centre, normal))
        return ceil(error * 1e6) if error > 0.1 else None

    def _qg09(self, r: Row) -> int | None:
        face = self._polygon(r["gap"])
        if 0.01 <= face.area <= 5 and not any(self._polygon(i).covers(face) for i in r["masks"]):
            return 1
        return None
