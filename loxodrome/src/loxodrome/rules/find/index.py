"""Read compiled folders and keep just the analysis beside their modules."""

from __future__ import annotations

import json
import os
from collections.abc import Generator, Iterator
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from loxodrome.rules import core, expectations
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.expectations import Schema
from loxodrome.rules.files import Files
from loxodrome.rules.fuzz.maps import Record


def schema_at(folder: Path) -> Schema:
    """Accept both the author's schema and the layout written by compile."""
    compiled = not (folder / "schema.toml").is_file() and (folder / "schema.json").is_file()
    try:
        return Schema("", folder, compiled=compiled)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise SchemaError(f"{folder}/schema.json: invalid compiled schema ({e})") from None


def sections(
    schema: Schema, reference: Path | None = None, table: Files | None = None
) -> Iterator[tuple[Path, Record]]:
    """Accept rules/ or the flat directory written by lox compile."""
    table = table or Files(schema.folder)
    files = expectations.rules(table) or [file for file in table.all if file.suffix == ".wasm"]
    # A page build puts the measurement modules beside the rules.
    extra = []
    rules = []
    for file in files:
        if file.suffix == ".wasm" and core.measures_in(module := file.read_bytes())[1]:
            extra.append(module)
        else:
            rules.append(file)
    cache = _Cache(schema)
    with _offline():
        if reference:
            rules = [f for f in rules if f.resolve() != reference.resolve()]
            # Compare a draft even before it has a distinct id.
            yield from expectations.sections(schema, [reference], inspect=cache.read, extra_measures=extra)
        yield from expectations.sections(schema, rules, inspect=cache.read, extra_measures=extra)
    cache.save()


@contextmanager
def _offline() -> Generator[None]:
    # Cold checkout builds can otherwise ask a package manager for tools.
    # This does not sandbox code in a trusted rule folder.
    # pnpm reads pnpm_config_* and not npm_config_*. Corepack may stand before it and download it.
    flags = dict(
        CARGO_NET_OFFLINE="true",
        pnpm_config_offline="true",
        COREPACK_ENABLE_NETWORK="0",
        UV_OFFLINE="1",
        RUSTUP_AUTO_INSTALL="0",
    )
    before = {k: os.environ.get(k) for k in flags}
    os.environ.update(flags)
    try:
        yield
    finally:
        for k, value in before.items():
            if value is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = value


class _Cache:
    # Bump this when the shape or meaning of core.expectations changes.
    version = 5

    def __init__(self, schema: Schema) -> None:
        self.path = schema.folder / ".lox-find.json"
        self.from_toml = schema.file.suffix == ".toml"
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
            if self.from_toml:
                layout = _offline_layout(layout, module, measures)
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


def _offline_layout(layout: str, module: bytes, measures: list[bytes]) -> str:
    # A TOML schema alone has no record of absent helper files. Their
    # code is already in the rule. Keep every digest the folder DOES
    # supply, including any explicit layout from compile.
    built = json.loads(layout)
    for file, digest in json.loads(core.rule_section(module)).get("words", {}).items():
        built["words"].setdefault(file, digest)
    # A flat build may have its measurement modules outside measures/.
    for data in measures:
        edition, names = core.measures_in(data)
        for name in names:
            if name in built["measures"] and not built["measures"][name].get("edition"):
                built["measures"][name]["edition"] = edition
    return json.dumps(built)
