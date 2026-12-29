"""Replay just the selected key from two settled editions, never from the editor."""

from __future__ import annotations

import base64
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.difference import _compare, _compatible, uncertain
from loxodrome.rules.difference.record import _answers
from loxodrome.rules.difference.sites import verified
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain import _parts
from loxodrome.rules.explain.text import STATUS, condition
from loxodrome.rules.watch import _read, _Watch
from loxodrome.rules.watch_build import Module

Record = dict[str, Any]


@dataclass(frozen=True)
class Edition:
    """One checked module and the inputs that produced its report."""

    module: Module
    rows: str
    result: Record
    main: str
    sources: dict[str, str]
    files: Record
    verified_key: Record = field(default_factory=dict, compare=False)

    @classmethod
    def capture(cls, watch: _Watch, inputs: Record, result: Record) -> Edition:
        """Read before the watcher's last stamp check. Undo may have reused an older build."""
        module = watch.module
        assert module is not None
        root = Path(".") if watch.file.suffix == ".py" else watch.use
        main = str(watch.file.relative_to(root))
        sources = {}
        for name in json.loads(module.section)["files"]:
            path = root / name
            if path.stem == "kinds" or not inputs["sources"].get(str(path)):
                continue
            sources[name] = _read(path, inputs["sources"][str(path)])
        # The stage may have been changed by a trusted import. Never claim a
        # location in the editor unless its bytes match the module's source.
        if core.digest(watch.file.read_bytes()) != module.source:
            sources.clear()
        files = {}
        for layer, path in (
            ("schema", watch.use / "schema.toml"),
            ("settings", watch.settings),
            ("profile", watch.profile),
            ("override", watch.override),
        ):
            if path and inputs[layer]:
                files[layer] = {"file": str(path), "text": _read(path, inputs[layer])}
        files["rule"] = files.pop("settings")
        return cls(module, watch.raw, result, main, sources, files)

    def record(self, key: str, trial: bool, selected: bool) -> Record:
        """Require agreement with the original report and the uninstrumented replay."""
        # The previous selection often becomes the before-side of the next
        # save. Keep at most one verified record per immutable edition.
        if self.verified_key.get("key") == key and self.verified_key["evidence"]["trial"] == trial:
            return self.verified_key
        module = self.module
        if self.main not in self.sources:
            raise SchemaError("No verified source listing for this build.")
        if "override" in self.files:
            raise SchemaError("A separate build override is active. Check its settings before attributing a line.")
        if _parts(key)[0] != self.result["build"]["rule"]:
            raise SchemaError("This key does not belong to the same rule on both sides.")
        rust = self.main.endswith(".rs")
        observed = module.wasm if rust else module.observed
        if not observed or core.rule_section(observed) != module.section:
            raise SchemaError("No matching decision build for this edition.")
        measures = module.measures if json.loads(module.section).get("measures") else ()
        files = json.dumps(self.files)

        def replay(wasm: bytes, record: bool) -> Record:
            modules = [wasm, *measures]
            if selected:
                raw = core.live_decisions(
                    module.layout, key, modules, files, module.times, not rust and not measures, record
                )
            else:
                run = core.decisions if record else core.explain
                raw = run(module.layout, self.rows, key, modules, files, module.times)
            answer: Record = json.loads(raw)
            if answer.get("status") in ("stopped", "refused", "unknown_rule", "schema", "not_judged"):
                raise SchemaError(answer.get("why") or "No complete judgement for this key.")
            return answer

        evidence = replay(observed, True)
        if evidence["trial"] != trial:
            raise SchemaError("The rule changed trial status. Compare two saves with the same status.")
        if _answers(evidence) != _answers(replay(module.wasm, False)):
            raise SchemaError("The decision replay disagrees with the ordinary rule.")
        report = self.result["judge"]
        for kind in ("finding", "gap"):
            expected = [item for item in (report["tried"] if trial else report)[kind + "s"] if item["key"] == key]
            actual = [a.get(kind) for a in evidence["occurrences"] if a["status"] == kind]
            if actual != expected:
                raise SchemaError("The replay disagrees with the saved report.")
        record = {
            "key": key,
            "build": {
                "main": self.main,
                "sources": self.sources,
                "layout": module.layout,
                "files": self.files,
                "times": module.times,
                "plain": _encode(module.wasm),
                "observed": _encode(observed),
                "measures": {str(i): _encode(m) for i, m in enumerate(measures)},
            },
            "rows": self.rows,
            "evidence": evidence,
        }
        self.verified_key.clear()
        self.verified_key.update(record)
        return record


def detail(old: Edition, new: Edition, change: Record) -> Record:
    """Show excerpts and a bounded selection of the engine's projected things."""
    key, trial = change["key"], change["trial"]
    try:
        if old.module.layout != new.module.layout:
            raise SchemaError("The schema changed. Compare two saves on the same schema.")
        shared = old.rows == new.rows
        records = [old.record(key, trial, shared), new.record(key, trial, True)]
        _compatible(*records)
        diff = _compare(records, shared_map=shared)
        if diff["status"] == "same":
            return uncertain("The report changed, but the outcome stayed the same.", key)
        return _view(diff)
    except SchemaError as error:
        return uncertain(str(error), key)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError, RecursionError, SyntaxError):
        return uncertain("The decision could not be verified against both saved editions.", key)


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _view(diff: Record) -> Record:
    first = diff["first"]
    # Omit compiler housekeeping such as integer tag checks. Always keep
    # the deciding instruction, the observed reads, the exit and the limits.
    events = [s for i, s in enumerate(diff["steps"]) if i == first or s["kind"] not in ("branch", "compare")]
    first = events.index(diff["steps"][first])
    steps: list[Record] = [{"kind": s["kind"]} for s in events]
    view = dict(status="different", reason=diff["reason"], first=first, steps=steps)
    for name in ("before", "after"):
        side = diff[name]
        points = {
            (p["lon_ndeg"], p["lat_ndeg"]): p.get("xy_um")
            for thing in side["occurrence"].get("things", [])
            for p in thing["points"]
        }
        limits = []
        for step, original in zip(steps, events):
            event = original[name]
            if not event:
                step[name] = None
                continue
            entry: Record = {"label": event["label"]}
            if event.get("op", "").startswith("near_") and isinstance(event.get("value"), list):
                entry["near"] = event["value"]
                entry["radius"] = event.get("within_mm")
                if event["op"].startswith("near_place") and (at := event.get("at")):
                    entry["center"] = points.get((at["lon_ndeg"], at["lat_ndeg"]))
            if site := verified(side, event.get("code")):
                path, line = site["file"], site["line"]
                lines = side["sources"][path].split("\n")
                entry.update(file=path, line=line, lines=lines[max(0, line - 2) : line + 1])
            step[name] = entry
            if step["kind"] == "limit":
                bound: Record = {"value": event["limit"]}
                if event["upper"] is not None:
                    bound["upper"] = {"value": event["upper"]}
                limits.append(
                    dict(reading=event["display"], condition=condition(event, bound), mode=event["comparison"])
                )
        view[name] = dict(status=STATUS[side["status"]], summary=side["summary"], limits=limits)
    # Keep one local frame. A changed map must never move an old point into
    # the new drawing. The plan is context, not a proof of minimality.
    priority = []
    a, b = (steps[first][k] for k in ("before", "after"))
    if a and b and "near" in a and "near" in b:
        before, after = set(a["near"]), set(b["near"])
        joined = [i for i in b["near"] if i not in before]
        left = [i for i in a["near"] if i not in after]
        priority = joined + left
        if len(priority) == 1:
            view["reason"] = (
                f"The search now returns {joined[0]}." if joined else f"The search no longer returns {left[0]}."
            )
    view["things"] = _scene(diff, priority)
    if len(priority) == 1 and (center := b.get("center")):
        for thing in view["things"]:
            if thing["id"] == priority[0] and thing["shape"] == "point":
                mm = math.dist(thing["points"][0], center) / 1000
                b["distance"] = f"{priority[0]} is {mm:.3f} mm from the search centre on this plan."
    return view


def _scene(diff: Record, priority: list[str]) -> list[Record]:
    answer = diff["after"]["occurrence"]
    things = {t["id"]: t for t in answer.get("things", [])}
    before = diff["before"]["occurrence"]
    if before.get("origin") == answer.get("origin") and diff["after"]["map"] is None:
        for item in before.get("things", []):
            things.setdefault(item["id"], item)
    ids = [*answer.get("subjects", []), *priority]
    for name in ("before", "after"):
        event = diff["steps"][diff["first"]][name]
        if not event:
            continue
        ids.extend([event.get("id"), event.get("other")])
        if event.get("op", "").startswith("near_"):
            ids.extend(event.get("value") or [])
    ids.extend(things)
    return [
        dict(id=t["id"], kind=t["kind"], shape=t["shape"], points=[p["xy_um"] for p in t["points"]])
        for i in dict.fromkeys(ids)
        if (t := things.get(i)) and t["points"] and all(p.get("xy_um") for p in t["points"])
    ][:5]
