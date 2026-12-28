"""Offline regression tests with invented readings and supplied verdicts."""

import json
import subprocess
import sys
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

from inventory import inventory
from preview import _check_measurement, _json, _preview, compare, main

HERE = Path(__file__).parent
DATA = HERE / "fixtures"
BASE = ["fixtures/section.json", "fixtures/gate.toml"]
PROFILE = ["--profile", "fixtures/short.toml"]
PAIR = ["--pair", "fixtures/rounded.json", "fixtures/exact.json"]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", "preview.py", *args], cwd=HERE, capture_output=True, text=True)


class Preview(unittest.TestCase):
    """Preserve provenance, settings and occurrence order."""

    def setUp(self) -> None:
        """Reload the invented inputs for each case."""
        self.roster = _json((DATA / "demo.json").read_text())
        self.rule = _json((DATA / "section.json").read_text())["rule"]
        self.settings = tomllib.loads((DATA / "gate.toml").read_text())
        self.profile = tomllib.loads((DATA / "short.toml").read_text())
        self.old = _json((DATA / "rounded.json").read_text())
        self.new = _json((DATA / "exact.json").read_text())

    def _slots(self) -> list[dict[str, Any]]:
        return inventory(self.rule, self.settings, self.profile)

    def test_duplicate_occurrences_and_no_writes(self) -> None:
        """Duplicate occurrences and no writes."""
        def snapshot() -> dict[Path, bytes]:
            return {p: p.read_bytes() for p in DATA.iterdir()}

        before = snapshot()
        result = _run("--demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, _run("--demo").stdout)
        self.assertEqual(snapshot(), before)
        report = json.loads(result.stdout)
        self.assertTrue(report["illustrative"])
        self.assertFalse(report["migration_verified"])
        self.assertEqual([r["id"] for r in report["occurrences"]], ["hazel", "ash", "elm", "oak"])
        self.assertEqual(report["status_changes"], 3)
        self.assertEqual(report["candidates"], ["low_mm", "stop_mm"])
        self.assertEqual((report["compared"], report["changed"]), (4, 3))
        rows = report["occurrences"]
        self.assertEqual([r["key"] for r in rows], ["gate.clear/A@B#0:4:0"] * 4)
        self.assertEqual([(r["occurrence"], r["before"], r["after"]) for r in rows], [
            (1, "pass", "finding"), (2, "finding", "pass"), (3, "pass", "pass"), (4, "pass", "finding")
        ])
        self.assertEqual(rows[1]["readings"][1]["after"], 1499.97)
        self.assertEqual(report["inventory"][0]["edges"][1]["profile"], 1800)

    def test_inventory_alone_does_not_claim_zero_changes(self) -> None:
        """Inventory alone does not claim zero changes."""
        report = json.loads(_run(*BASE).stdout)
        self.assertIsNone(report["changed"])
        self.assertEqual(report["inventory"][0]["edges"][1]["effective"], 2000)

    def test_explicit_code_file_saved_and_counts(self) -> None:
        """Explicit code file saved and counts."""
        self.rule["limit"]["exact"] = False
        self.settings["comparison"] = {"stop_mm": "exact", "bars": "exact"}
        self.assertEqual([(s["source"], s["preview"]) for s in self._slots()],
                         [("code", "rounded"), ("settings", "exact"), ("settings", "count")])
        self.assertFalse(any(s["candidate"] for s in self._slots()))
        del self.rule["limit"]["exact"]
        self.rule["comparison"] = {"low_mm": "exact", "stop_mm": "exact"}
        self.settings["comparison"] = {"stop_mm": "rounded"}
        self.assertEqual([s["current"] for s in self._slots()], ["exact", "rounded", "count"])
        self.rule["numbers"][1]["exact"] = True
        with self.assertRaisesRegex(ValueError, "conflict"):
            self._slots()

    def test_count_named_comparison(self) -> None:
        """Count named comparison."""
        rule = dict(id="r", version=1, limit=dict(name="comparison", stricter=1, value=2), numbers=[])
        [slot] = inventory(rule, dict(comparison=2, why="two", severity="info"), {})
        self.assertEqual(slot["preview"], "count")
        self.assertFalse(slot["candidate"])

    def test_secondary_band_and_filled_primary(self) -> None:
        """Secondary band and filled primary."""
        self.rule["limit"]["value"] = dict(of="Length", unit="mm", count=1500)
        del self.rule["limit"]["of"]
        self.rule["ends"] = [dict(name="high_mm", stricter=-1, of="Length", value=2000)]
        self.assertEqual(self._slots()[0]["sense"], "band")
        self.rule.pop("ends")
        self.rule["limit"].pop("value")
        self.rule["limit"]["of"] = "Length"
        self.rule["numbers"][1].update(upper="top_mm", break_at=False)
        self.settings["numbers"]["top_mm"] = dict(value=1900, why="upper")
        slots = self._slots()
        self.assertEqual([s["sense"] for s in slots], ["band", "band", "at_most"])
        self.assertEqual([e["name"] for e in slots[1]["edges"]], ["stop_mm", "top_mm"])

    def test_exceptions_are_inventory_not_guessed_selectors(self) -> None:
        """Exceptions are inventory not guessed selectors."""
        self.settings["except"] = [{"where": {"wet": True}, "stop_mm": 1450}]
        self.profile["gate.clear"]["except"] = [{"where": {"wet": True}, "high_mm": 1850}]
        slots = self._slots()
        self.assertEqual(slots[0]["edges"][1]["exceptions"][0]["source"], "profile")
        self.assertEqual(slots[1]["edges"][0]["exceptions"][0]["value"], 1450)
        for report in (self.old, self.new):
            case = report["occurrences"][0]["ends"][0]["cases"][0]
            case["when"] = {"wet": [False]}
            case["limits"][1].update(value=1450, exception=1, where={"wet": True})
            case["limits"][0]["upper"].update(value=1850, exception=2, where={"wet": True})
        with self.assertRaisesRegex(ValueError, "exception"):
            compare(self.rule, slots, self.old, self.new, self.roster)

    def test_refuse_bad_settings(self) -> None:
        """Refuse bad settings."""
        for choice in ({"high_mm": "exact"}, {"span_mm": "exact"}, {"typo": "rounded"}, {"low_mm": True}):
            self.settings["comparison"] = choice
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                self._slots()
        del self.settings["comparison"]
        for local in ({"comparison": {}}, {"version": 2}, {"high_mm": 1699}, {"span_mm": 1}, {"off": True}):
            with self.subTest(local=local), self.assertRaises(ValueError):
                inventory(self.rule, self.settings, {"gate.clear": self.profile["gate.clear"] | local})
        self.settings["numbers"]["high_mm"] = "shared_mm"
        with self.assertRaisesRegex(ValueError, "shared"):
            self._slots()

    def test_empty_exception_band(self) -> None:
        """A permitted override must still leave a whole value inside a rounded band."""
        self.settings["except"] = [{"where": {"wet": True}, "low_mm": 1799}]
        with self.assertRaisesRegex(ValueError, "band"):
            self._slots()

    def test_unrelated_upper(self) -> None:
        """A filled band must carry the matching upper declaration."""
        self.rule["limit"]["value"] = dict(of="Length", unit="mm", count=1500)
        self.rule["ends"] = [dict(name="unrelated_mm", stricter=-1, of="Length", value=2000)]
        with self.assertRaisesRegex(ValueError, "upper"):
            self._slots()

    def test_no_partial_results(self) -> None:
        """No partial results."""
        for args in ([*PROFILE, *PAIR], [*PROFILE, *PAIR, *PAIR], ["--write"], ["--demo"],
                     ["--key", "gate.clear/A@B#0:4:0"], ["--map", "demo.json"], ["--schema", "schema.json"]):
            result = _run(*BASE, *args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr)
        wasm = _run("gate.wasm", BASE[1])
        self.assertEqual(wasm.returncode, 2)
        self.assertEqual(wasm.stdout, "")
        self.assertIn("section JSON", wasm.stderr)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            _json('{"a":1,"a":2}')

    def test_no_partial_demo_on_corrupt_last_crossing(self) -> None:
        """A missing result at the very end suppresses the entire output."""
        case = self.new["occurrences"][-1]["ends"][0]["cases"][0]
        del case["limits"][-1]["result"]
        out, err = StringIO(), StringIO()
        with patch.object(sys, "argv", ["preview.py", "--demo"]), redirect_stdout(out), redirect_stderr(err):
            with patch("preview._read", side_effect=[self.roster, self.old, self.new]):
                self.assertEqual(main(), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("missing or unknown result", err.getvalue())

    def test_refuse_unknown_or_incomparable_evidence(self) -> None:
        """Refuse unknown or incomparable evidence."""
        slots = self._slots()
        for change in ({"status": "gap"}, {"bound": {}}, {"status": "off"}, {"subjects": ["Z"]},
                       {"readings": []}, {"ends": []}, {"ends": [{"cases": [{}, {}]}]}):
            report = deepcopy(self.new)
            report["occurrences"][-1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, report, self.roster)
        for change in ({"measured": None}, {"measured": float("nan")}, {"comparison": "rounded"},
                       {"unit": "cm"}, {"measured": 9000}, {"bound": "lower"}):
            report = deepcopy(self.new)
            report["occurrences"][-1]["readings"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, report, self.roster)
        for change in ({"map": "other"}, {"key": "other"}, {"status": "stopped"}, {"trial": True},
                       {"occurrences": self.new["occurrences"][:1]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, self.new | change, self.roster)

    def _compare(self) -> list[dict[str, Any]]:
        return compare(self.rule, self._slots(), self.old, self.new, self.roster)

    def test_unprovable_identity(self) -> None:
        """Even matching lengths and keys cannot prove one-to-one identity."""
        for scenario in ("swap", "both swapped", "double deletion", "missing id", "duplicate id", "wrong line"):
            with self.subTest(scenario=scenario), self.assertRaises((ValueError, KeyError)):
                a, b = deepcopy(self.old), deepcopy(self.new)
                for report in (a, b):
                    rows = report["occurrences"]
                    if scenario == "both swapped" or (scenario == "swap" and report is b):
                        rows[2:] = reversed(rows[2:])
                    elif scenario == "double deletion":
                        rows.pop()
                    elif scenario == "missing id":
                        del rows[2]["id"]
                    elif scenario == "duplicate id":
                        rows[2]["id"] = rows[3]["id"]
                    elif scenario == "wrong line":
                        rows[2]["code"]["line"] += 1
                compare(self.rule, self._slots(), a, b, self.roster)
        self.roster["crossings"][0]["id"] = "ash"
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self._compare()

    def test_distinct_ids_preserve_identical_readings(self) -> None:
        """The roster preserves multiplicity even if values and verdicts coincide."""
        for report in (self.old, self.new):
            first, _, _, last = report["occurrences"]
            last["readings"] = deepcopy(first["readings"])
            last["finding"] = deepcopy(first["finding"])
        self.roster["crossings"][3]["known"] = self.roster["crossings"][0]["known"]
        rows = self._compare()
        self.assertEqual([r["id"] for r in rows if r["changed"]], ["hazel", "ash", "oak"])

    def test_report_identity_and_provenance(self) -> None:
        """Agreement between the two sides cannot substitute for independent provenance."""
        for change in ({"profile": "other.toml"}, {"settings": "other.toml"}, {"build": "other"},
                       {"map": "other.json"}, {"version": True}, {"format": True}, {"illustrative": False}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, self._slots(), self.old | change, self.new | change, self.roster)
        for field in ("format", "profile", "map", "build", "settings"):
            a = self.old.copy()
            del a[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare(self.rule, self._slots(), a, self.new, self.roster)
        for change in ("source", "layer", "objects", "point", "unknown"):
            a, b = deepcopy(self.old), deepcopy(self.new)
            for report in (a, b):
                item = report["occurrences"][2]
                limit = item["ends"][0]["cases"][0]["limits"][0]
                if change == "source":
                    limit["source"]["line"] += 1
                elif change == "layer":
                    limit["upper"]["source"]["layer"] = "rule"
                elif change == "objects":
                    item["things"][1]["row"] += 1
                elif change == "point":
                    item["at"]["lon_ndeg"] += 1
                else:
                    item["problem"] = "unproven"
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, self._slots(), a, b, self.roster)

    def test_bundle_inputs_are_bound_by_content(self) -> None:
        """Even an unchanged filename cannot stand in for the intended bytes."""
        for changed in ("gate.toml", "section.json", "short.toml"):
            original = Path.read_bytes

            def altered(path: Path, name: str = changed) -> bytes:
                return original(path) + (b" " if path.name == name else b"")

            with self.subTest(changed=changed), patch.object(Path, "read_bytes", altered):
                with self.assertRaisesRegex(ValueError, "changed"):
                    _preview(DATA / "section.json", DATA / "gate.toml", DATA / "short.toml", True)

    def test_results_are_mandatory_and_consistent(self) -> None:
        """Reject missing, contradictory, ambiguous or ungrounded results."""
        for change in ("missing", "contradiction", "winner", "ambiguous", "unsupported", "selector", "wrong end"):
            report = deepcopy(self.new)
            item = report["occurrences"][0]
            case = item["ends"][0]["cases"][0]
            limits = case["limits"]
            if change == "missing":
                del limits[2]["result"]
            elif change == "contradiction":
                item["status"] = report["status"] = "pass"
                item["finding"] = None
            elif change == "winner":
                item["finding"]["limit"]["name"] = "stop_mm"
            elif change == "ambiguous":
                limits[1]["result"] = "finding"
            elif change == "unsupported":
                limits[0]["result"] = "gap"
            elif change == "selector":
                case["when"] = {"wet": [False]}
            else:
                item["ends"][0]["id"] = "B"
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, self._slots(), self.old, report, self.roster)
        self.rule["link"] = "rails"
        with self.assertRaisesRegex(ValueError, "linked"):
            self._compare()

    def test_fixed_count_cannot_gain_a_finding(self) -> None:
        """Even internally consistent labels must agree for an unchanged count."""
        item = self.new["occurrences"][2]
        item["status"] = "finding"
        item["finding"] = dict(limit=dict(name="bars"), measured=1, unit="")
        item["ends"][0]["cases"][0]["limits"][2]["result"] = "finding"
        with self.assertRaisesRegex(ValueError, "fixed limit"):
            self._compare()

    def test_simultaneous_profile_edges(self) -> None:
        """The default lower edge never pairs with a new profile upper on its own."""
        self.settings["range"] = [500, 2000]
        self.settings["numbers"]["high_mm"]["range"] = [1000, 2200]
        self.profile["gate.clear"].update(low_mm=1100, high_mm=1200)
        lower, upper = self._slots()[0]["edges"]
        self.assertEqual([lower["effective"], upper["effective"]], [1100, 1200])
        self.profile["gate.clear"]["except"] = [dict(where={"wet": True}, low_mm=1199)]
        with self.assertRaisesRegex(ValueError, "band"):
            self._slots()

    def test_moved_finding(self) -> None:
        """A change of winning limit survives an unchanged overall status."""
        # At the same crossing the strict stop now passes, but the band fails.
        self.roster["crossings"][1]["known"][0] = 1500.3
        second = self.new["occurrences"][1]
        second["readings"][0]["measured"] = 1500.3
        second["ends"][0]["cases"][0]["limits"][0]["result"] = "finding"
        second["finding"] = dict(limit=dict(name="low_mm"), measured=1500.3, unit="mm")
        second["status"] = "finding"
        row = self._compare()[1]
        self.assertTrue(row["changed"] and row["winner_changed"])
        self.assertFalse(row["status_changed"])
        self.assertEqual(row["finding_before"]["limit"]["name"], "stop_mm")
        self.assertEqual(row["finding_after"]["limit"]["name"], "low_mm")
        self.assertEqual([r["changed"] for r in row["readings"]], [True, True, False])

    def test_half_ties_and_fixed_modes(self) -> None:
        """A half-unit discrepancy in the wrong direction must fail."""
        for sign in (1, -1):
            with self.assertRaisesRegex(ValueError, "incompatible"):
                _check_measurement(sign * 1500.5, sign * 1500, "rounded")
            _check_measurement(sign * 1500.5, sign * 1501, "rounded")
        self.new["occurrences"][0]["readings"][0]["measured"] = 1500.5
        self.roster["crossings"][0]["known"][0] = 1500.5
        with self.assertRaisesRegex(ValueError, "incompatible"):
            self._compare()
        self.roster["crossings"][0]["known"][0] = 1500.3
        self.new["occurrences"][0]["readings"][0]["measured"] = 1500.3
        self.settings["comparison"] = {"stop_mm": "rounded"}
        with self.assertRaisesRegex(ValueError, "inconsistent reading"):
            self._compare()

    def test_any_expansion_and_empty_band(self) -> None:
        """Any expansion and empty band."""
        self.settings["except"] = [{"any": [{"wet": True}, {"iced": True}], "low_mm": 1300}]
        self.profile["gate.clear"]["except"] = [{"where": {"wet": True}, "high_mm": 1750}]
        lower, upper = self._slots()[0]["edges"]
        self.assertEqual([x["index"] for x in lower["exceptions"]], [1, 2])
        self.assertEqual(upper["exceptions"][0]["index"], 3)
        # Exercise width alone, independent of an unresolved overlap.
        del self.settings["except"]
        del self.profile["gate.clear"]["except"]
        self.settings["low_mm"] = 1799
        with self.assertRaisesRegex(ValueError, "empty band"):
            self._slots()
        self.rule["limit"]["exact"] = True
        self.assertEqual(self._slots()[0]["current"], "exact")

    def test_documented_boundary_matrix(self) -> None:
        """Documented boundary matrix."""
        # Literal columns from docs/exact-limits.md. Never derive a verdict from a reading here.
        full = [1499.6, 1499.97, 1500, 1500.03, 1500.3, 1500.5]
        whole = [1500, 1500, 1500, 1500, 1500, 1501]
        for sense, direction, strict, old, new, changed in [
            ("at_most", 1, False, "PPPPPF", "PPPFFF", [4, 5]),
            ("at_least", -1, False, "PPPPPP", "FFPPPP", [1, 2]),
            ("below", 1, True, "FFFFFF", "PPFFFF", [1, 2]),
            ("above", -1, True, "FFFFFP", "FFFPPP", [4, 5]),
        ]:
            limit = dict(name="max_mm", stricter=direction, break_at=strict, of="Length")
            rule = self.rule | dict(limit=limit, numbers=[])
            slots = inventory(rule, dict(max_mm=1500, severity="info", why="edge"), {})

            roster = deepcopy(self.roster)
            roster["sources"] = {"max_mm": roster["sources"]["low_mm"]}
            roster["crossings"] = [
                dict(id=f"edge-{i}", code=dict(file="invented.py", line=i), known=[v])
                for i, v in enumerate(full, 1)
            ]

            def evidence(values: list[float], codes: str, mode: str, sense: str) -> dict[str, Any]:
                occurrences = []
                for crossing, value, code in zip(roster["crossings"], values, codes, strict=True):
                    reading = dict(name="max_mm", unit="mm", sense=sense, comparison=mode, measured=value)
                    status = {"P": "pass", "F": "finding"}[code]
                    source = roster["sources"]["max_mm"]
                    limit = dict(name="max_mm", value=1500, result=status, source=source)
                    case = dict(when={}, limits=[limit])
                    found = dict(limit={"name": "max_mm"}, measured=value, unit="mm") if code == "F" else None
                    occurrences.append(dict(roster["location"], status=status, finding=found, id=crossing["id"],
                                            code=crossing["code"], readings=[reading],
                                            ends=[dict(id="A", cases=[case])]))
                return self.old | dict(occurrences=occurrences, status=occurrences[0]["status"])

            a, b = evidence(whole, old, "rounded", sense), evidence(full, new, "exact", sense)
            rows = compare(rule, slots, a, b, roster)
            self.assertEqual([r["occurrence"] for r in rows if r["changed"]], changed)


if __name__ == "__main__":
    unittest.main()
