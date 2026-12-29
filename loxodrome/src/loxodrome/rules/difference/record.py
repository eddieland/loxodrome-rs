"""Capture a trusted build. Replay from data and WebAssembly alone."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain import _parts
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import printed

Record = dict[str, Any]
_MAX = 64 * 1024 * 1024


def compile_rule(rule: Path, make: bool = True, *, work: Path | None = None) -> Record:
    """Build both modules together. Only share Cargo output between builds."""
    rule = build._relative(rule)
    if rule.parent.name != "rules" or rule.suffix not in (".py", ".rs", ".ts") or not rule.is_file():
        raise SchemaError("Give one source file under rules/ with its schema.toml.")
    use = rule.parent.parent
    with TemporaryDirectory(prefix="lox_record_") as temp, redirect_stdout(sys.stderr):
        builds = Builds(Path(temp).resolve())
        builds.record = True
        if work:
            builds.work = work.resolve()
            builds.work.mkdir(parents=True, exist_ok=True)
        builds.stage(use, measures=make and (use / "measures/Cargo.toml").is_file())
        folder = builds.root / use
        if rule.suffix == ".py":
            # Imported helpers and declarations must come from this revision,
            # even when recording two edits of the same file in one process.
            base = builds.out / rule.name
            subprocess.run(
                [sys.executable, "-B", "-m", __name__, str(rule), str(base)],
                cwd=builds.root,
                check=True,
                stdout=sys.stderr,
            )
            observed = Path(f"{base}.wasm").read_bytes()
        else:
            observed = builds.module(rule, explain=True)
        section = json.loads(core.rule_section(observed))
        budgets = folder / "budgets.toml"
        times = core.budgets(str(budgets)).get(section["rule"]["id"], (1, ""))[0]
        plain = builds.plain(rule, times)
        if json.loads(core.rule_section(plain)) != section:
            raise SchemaError("The ordinary and observed modules have different declarations.")
        sources = {}
        for name in section["files"]:
            root = builds.root if rule.suffix == ".py" else folder
            source = root / name
            if source.stem == "kinds" or not source.is_file() or not source.resolve().is_relative_to(root):
                continue
            text = source.read_bytes()
            # Cargo builds the registered crate in the checkout. Refuse a concurrent edit.
            if rule.suffix == ".rs" and (use / name).read_bytes() != text:
                raise SchemaError(f"{name} changed during the build.")
            sources[name] = text.decode()
        main = str(rule if rule.suffix == ".py" else rule.relative_to(use))
        if main not in sources:
            raise SchemaError(f"No unambiguous author file for {rule}.")
        files = {}
        for layer, path in (("schema", use / "schema.toml"), ("rule", rule.with_suffix(".toml"))):
            if (builds.root / path).is_file():
                files[layer] = {"file": str(path), "text": (builds.root / path).read_bytes().decode()}
        return {
            "layout": printed("layout", folder / "schema.toml"),
            "files": files,
            "main": main,
            "sources": sources,
            "times": times,
            "budgets": budgets.read_bytes().decode() if budgets.is_file() else "",
            "plain": _encode(plain),
            "observed": _encode(observed),
            "measures": {
                p.name: _encode(p.read_bytes())
                for p in sorted((folder / "measures").glob("*.wasm"))
                if section.get("measures")
            },
        }


def capture(compiled: Record, key: str, rows: Path, profile: Path | None = None) -> Record:
    """Save full input bytes, ordinary report and evidence for one complete key."""
    files = dict(compiled["files"])
    if profile:
        files["profile"] = {"file": str(profile), "text": profile.read_bytes().decode()}
    record: Record = {
        "format": 1,
        "key": key,
        "build": {**compiled, "files": files},
        "rows": rows.read_bytes().decode(),
    }
    return {**record, **replay(record, record["rows"])}


def replay(record: Record, rows: str, *, collect: bool = False) -> Record:
    """Run the ordinary module first. Do not infer a pass from an absent finding."""
    key, built = record["key"], record["build"]
    rule, _ = _parts(key)
    plain, observed = (_decode(built[name]) for name in ("plain", "observed"))
    section = json.loads(core.rule_section(plain))
    if section["rule"]["id"] != rule or section != json.loads(core.rule_section(observed)):
        raise SchemaError("The key or the observed module belongs to a different rule.")
    source = built["sources"][built["main"]]
    modules: list[tuple[str, bytes, str | None, str]] = [
        (Path(built["main"]).with_suffix(".wasm").name, plain, core.digest(source.encode()), "")
    ]
    modules.extend((name, _decode(value), None, "") for name, value in built["measures"].items())
    files = built["files"]
    profile = files.get("profile", {}).get("text", "")
    run = core.Kept.capture(built["layout"], profile, built["budgets"], True, modules, rows)
    report = json.loads(run.output(False)[1])
    engine = json.loads(run.pack()[0])["engine"]
    evidence = observe(record, rows, experiment=[] if collect else None)
    extra = {"inputs": evidence.pop("experiment")["inputs"]} if collect and "experiment" in evidence else {}
    ordinary = json.loads(run.explain(rule, key, None))
    if _answers(ordinary) != _answers(evidence):
        raise SchemaError("The observed and ordinary answers disagree.")
    return {"engine": engine, "report": report, "evidence": evidence, **extra}


def observe(
    record: Record, rows: str, *, context: list[str] | None = None, experiment: list[Record] | None = None
) -> Record:
    """Run the selected key on a candidate map, with its saved settings and budgets."""
    built = record["build"]
    modules = [_decode(built["observed"]), *map(_decode, built["measures"].values())]
    files = dict(built["files"])
    if "experiment" in files or "context" in files:
        raise SchemaError("A recording cannot supply replay instructions.")
    if context:
        files["context"] = context
    if experiment is not None:
        files["experiment"] = experiment
    result: Record = json.loads(
        core.decisions(built["layout"], rows, record["key"], modules, json.dumps(files), built["times"])
    )
    return result


def stable(evidence: Record) -> Record:
    """Ignore temporary host handles in machine comparisons."""
    # Preserve raw operands in the recording. For replay compare resolved
    # rows and positions and the actual outcomes of the compiled tests.
    return {
        **evidence,
        "events": [
            {k: v for k, v in e.items() if k not in ("left", "right")} if e["kind"] == "compare" else e
            for e in evidence.get("events", [])
        ],
    }


def save(path: Path, record: Record) -> None:
    """Write atomically, with a digest over the complete recording."""
    body = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(body) > _MAX:
        raise SchemaError("The recording exceeds 64 MiB.")
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        try:
            temp.write(f"LOXDEC1 {core.digest(body)}\n".encode() + body)
            temp.close()
            Path(temp.name).replace(path)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def load(path: Path) -> Record:
    """Reject damaged recordings before opening any module. Never follow saved paths."""
    with path.open("rb") as data:
        header = data.readline(128)
        body = data.read(_MAX + 1)
    if len(body) > _MAX or header != f"LOXDEC1 {core.digest(body)}\n".encode():
        raise SchemaError(f"{path} is not an intact decision recording. Run lox record from the matching source.")
    record: Record = json.loads(body)
    if not isinstance(record, dict) or record.get("format") != 1:
        raise SchemaError("Unknown decision recording format.")
    return record


def _answers(evidence: Record) -> tuple[Any, ...]:
    # The kept snapshot has no source positions. Compare complete outcomes
    # and every reading, including duplicate links, independently of lines.
    fields = ("status", "subjects", "readings", "bound", "at", "shown", "finding", "gap")
    return (
        evidence["status"],
        evidence.get("trial"),
        [{k: a.get(k) for k in fields} for a in evidence.get("occurrences", [])],
    )


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _decode(data: str) -> bytes:
    return base64.b64decode(data, validate=True)


if __name__ == "__main__":
    file, output = map(Path, sys.argv[1:])
    sys.exit(build._compile(file.parent.parent, file, output, Path(f"{output}.wasm"), True, explain=True))
