"""Read compiled folders and keep just the analysis beside their modules."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from loxodrome.rules import core, expectations
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.expectations import Schema
from loxodrome.rules.fuzz.maps import Record


def schema_at(folder: Path) -> Schema:
    """Accept both the author's schema and the layout written by compile."""
    compiled = not (folder / "schema.toml").is_file() and (folder / "schema.json").is_file()
    try:
        return Schema("", folder, compiled=compiled)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise SchemaError(f"{folder}/schema.json: invalid compiled schema ({e})") from None


def sections(schema: Schema, reference: Path | None = None) -> Iterator[tuple[Path, Record]]:
    """Accept rules/ or the flat directory written by lox compile."""
    files = expectations.rules(schema.folder)
    if not files:
        files = sorted(schema.folder.glob("*.wasm"))
    # A page build puts the measurement modules beside the rules.
    extra = []
    rules = []
    for file in files:
        if file.suffix == ".wasm" and core.measures_in(module := file.read_bytes())[1]:
            extra.append(module)
        else:
            rules.append(file)
    if reference:
        rules = [f for f in rules if f.resolve() != reference.resolve()]
        # Compare a draft even before it has a distinct id.
        yield from expectations.sections(schema, [reference], extra_measures=extra)
    cache = _Cache(schema.folder / ".lox-find.json")
    yield from expectations.sections(schema, rules, inspect=cache.read, extra_measures=extra)
    cache.save()


class _Cache:
    # Bump this when the shape or meaning of core.expectations changes.
    version = 1

    def __init__(self, path: Path) -> None:
        self.path = path
        self.key = ""
        self.before: dict[str, str] = {}
        self.now: dict[str, str] = {}

    def read(self, layout: str, module: bytes, measures: list[bytes]) -> str:
        if not self.key:
            # Hash the full layout too. The ABI digest omits some descriptive fields.
            key = [self.version, core.WORDS_OF_CORE, layout, *(sha256(m).hexdigest() for m in measures)]
            self.key = sha256(json.dumps(key).encode()).hexdigest()
            try:
                saved = json.loads(self.path.read_bytes())
                if saved["key"] == self.key and saved["digest"] == self.digest(saved["entries"]):
                    self.before = saved["entries"]
            except (OSError, ValueError, TypeError, KeyError):
                pass
        digest = sha256(module).hexdigest()
        entry = self.before.get(digest)
        if entry is None:
            facts = json.loads(core.expectations(layout, module, measures))
            # The name is the only part of an example used by find.
            facts["examples"] = [{"name": e["name"]} for e in facts.get("examples", [])]
            entry = json.dumps(facts, separators=(",", ":"))
        self.now[digest] = entry
        return entry

    def digest(self, entries: dict[str, str]) -> str:
        return sha256(json.dumps([self.key, entries], sort_keys=True).encode()).hexdigest()

    def save(self) -> None:
        if self.now == self.before:
            return
        # Concurrent readers see the previous or the new file. Read-only folders
        # can still be searched, even with an out-of-date or partial index.
        with suppress(OSError):
            with NamedTemporaryFile(dir=self.path.parent, mode="w", encoding="utf-8", delete=False) as out:
                temp = Path(out.name)
                try:
                    json.dump(dict(key=self.key, digest=self.digest(self.now), entries=self.now), out)
                    out.close()
                    temp.replace(self.path)
                finally:
                    temp.unlink(missing_ok=True)
