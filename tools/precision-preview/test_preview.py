"""Offline regression tests with invented readings and supplied verdicts."""

import json
import subprocess
import sys
import tomllib
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

from inventory import inventory
from preview import _exact_file, _json, _live, compare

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
        result = _run(*BASE, *PROFILE, *PAIR)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, _run(*BASE, *PROFILE, *PAIR).stdout)
        self.assertEqual(snapshot(), before)
        report = json.loads(result.stdout)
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
            case["when"] = {"wet": [True]}
            case["limits"][1].update(value=1450, exception=1, where={"wet": True})
            case["limits"][0]["upper"].update(value=1850, exception=2, where={"wet": True})
        self.assertEqual(len(compare(self.rule, slots, self.old, self.new)), 4)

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

    def test_no_partial_results(self) -> None:
        """No partial results."""
        for args in ([*PAIR], [*PROFILE, *PAIR, *PAIR], ["--write"], ["--key", "gate.clear/A@B#0:4:0"]):
            result = _run(*BASE, *args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            _json('{"a":1,"a":2}')

    def test_refuse_unknown_or_incomparable_evidence(self) -> None:
        """Refuse unknown or incomparable evidence."""
        slots = self._slots()
        for change in ({"status": "gap"}, {"bound": {}}, {"status": "off"}, {"subjects": ["Z"]},
                       {"readings": []}, {"ends": []}, {"ends": [{"cases": [{}, {}]}]}):
            report = deepcopy(self.new)
            report["occurrences"][-1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, report)
        for change in ({"measured": None}, {"measured": float("nan")}, {"comparison": "rounded"},
                       {"unit": "cm"}, {"measured": 9000}, {"bound": "lower"}):
            report = deepcopy(self.new)
            report["occurrences"][-1]["readings"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, report)
        for change in ({"map": "other"}, {"key": "other"}, {"status": "stopped"}, {"trial": True},
                       {"occurrences": self.new["occurrences"][:1]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.rule, slots, self.old, self.new | change)

    def test_identical_duplicates_and_unchanged_explicit_limit(self) -> None:
        """Identical duplicates and unchanged explicit limit."""
        self.settings["comparison"] = {"stop_mm": "rounded"}
        for report in (self.old, self.new):
            row = report["occurrences"][0]
            row["readings"][1]["comparison"] = "rounded"
            report["occurrences"] = [row, deepcopy(row)]
        rows = compare(self.rule, self._slots(), self.old, self.new)
        self.assertEqual([r["occurrence"] for r in rows if r["changed"]], [1, 2])
        self.new["occurrences"][1]["readings"][1]["comparison"] = "exact"
        with self.assertRaisesRegex(ValueError, "unexpected comparison"):
            compare(self.rule, self._slots(), self.old, self.new)

    def test_any_expansion_and_empty_band(self) -> None:
        """Any expansion and empty band."""
        self.settings["except"] = [{"any": [{"wet": True}, {"iced": True}], "low_mm": 1300}]
        self.profile["gate.clear"]["except"] = [{"where": {"wet": True}, "high_mm": 1750}]
        lower, upper = self._slots()[0]["edges"]
        self.assertEqual([x["index"] for x in lower["exceptions"]], [1, 2])
        self.assertEqual(upper["exceptions"][0]["index"], 3)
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

            def evidence(values: list[float], codes: str, mode: str, sense: str) -> dict[str, Any]:
                occurrences = []
                for value, code in zip(values, codes, strict=True):
                    reading = dict(name="max_mm", unit="mm", sense=sense, comparison=mode, measured=value)
                    case = dict(when={}, limits=[dict(name="max_mm", value=1500)])
                    occurrences.append(dict(status={"P": "pass", "F": "finding"}[code], subjects=["A", "B"],
                                            readings=[reading], ends=[dict(id="A", cases=[case])]))
                return self.old | dict(occurrences=occurrences, status=occurrences[0]["status"])

            rows = compare(rule, slots, evidence(whole, old, "rounded", sense), evidence(full, new, "exact", sense))
            self.assertEqual([r["occurrence"] for r in rows if r["changed"]], changed)

    def test_live_adapter_passes_only_in_memory_overrides(self) -> None:
        """Live adapter passes only in memory overrides."""
        original = (DATA / "gate.toml").read_text()
        profile = (DATA / "short.toml").read_text()
        core = Mock()
        core.rule_section.return_value = json.dumps(dict(format=3, rule=self.rule))
        core.explain.side_effect = [json.dumps(self.old), json.dumps(self.new)]
        args = SimpleNamespace(section=DATA / "section.json", settings=DATA / "gate.toml", profile=DATA / "short.toml",
                               schema=DATA / "section.json", map=DATA / "rounded.json", key=[self.old["key"]])
        with patch.dict(sys.modules, {"loxodrome.rules": SimpleNamespace(core=core)}):
            rule, [pair] = _live(args, original, profile)
            args.key = []
            self.assertEqual(_live(args, original, profile), (rule, []))
        self.assertEqual(len(compare(rule, self._slots(), *pair)), 4)
        a, b = [json.loads(c.args[4]) for c in core.explain.call_args_list]
        self.assertEqual(a["override"]["text"], original)
        self.assertEqual(a["profile"], b["profile"])
        self.assertEqual(tomllib.loads(b["override"]["text"]),
                         self.settings | {"comparison": {"low_mm": "exact", "stop_mm": "exact"}})
        mixed = original + '\n[comparison]\nstop_mm = "rounded"\n'
        slots = inventory(self.rule, tomllib.loads(mixed), {})
        self.assertEqual(tomllib.loads(_exact_file(mixed, slots))["comparison"],
                         {"low_mm": "exact", "stop_mm": "rounded"})


if __name__ == "__main__":
    unittest.main()
