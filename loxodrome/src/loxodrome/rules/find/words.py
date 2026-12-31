"""Rank a rule's own words and keep the line behind the score."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.settings import read

_WEIGHT = {"id": 3, "title": 4, "message": 3, "operation": 3, "why": 2, "comment": 2, "example": 1}
_COMMON = frozenset(
    (
        "a an and are as at be by do does for from how if in is it its of on or "
        "that the there this to was what where with not around every no between"
    ).split()
)
_SETTING = re.compile(r""""(?:[^"\\]|\\.)*"|'[^']*'|(#.*)""")


@dataclass(frozen=True)
class Line:
    """A line of the declaration or settings, with a source position when available."""

    field: str
    text: str
    file: str
    line: int | None


def calls(section: Record) -> set[str]:
    """Resolved helpers, including incoming in modules without a lox.calls entry for it."""
    names = set(section.get("calls", ()))
    if any(site.get("word") == "incoming" and site["via"] == "judge" for site in section.get("sites", ())):
        names.add("incoming")
    return names


def lines(file: Path, section: Record, schema: Path) -> list[Line]:
    """The same text as said, plus comments when the settings file is present."""
    rule = section["rule"]
    result = []
    sources: dict[Path, list[str]] = {}

    def source(path: Path) -> list[str]:
        if path not in sources:
            sources[path] = (
                path.read_text(encoding="utf-8").splitlines() if path.suffix != ".wasm" and path.is_file() else []
            )
        return sources[path]

    def add(field: str, text: str, path: Path) -> None:
        for part in text.splitlines():
            if part := part.strip():
                location = next((i for i, raw in enumerate(source(path), 1) if part in raw), None)
                result.append(Line(field, part, str(path if location else file), location))

    # A lowered helper can be invisible in the author's wording. Keep the
    # evidence separate from the actual title and from map dependencies.
    helpers = calls(section)
    if "incoming" in helpers:
        add("operation", "incoming follows reverse links in row order, including repeats", file)
    if "reachable" in helpers or section.get("reachable") or re.search(r"\breachable\b", rule["text"], re.IGNORECASE):
        add(
            "operation",
            "reachable follows links downstream to connected things in breadth first order and excludes the start",
            file,
        )
    if "in_order" in helpers or section.get("in_order"):
        add("operation", "in_order: first by id, stable sort with ties by id", file)
    add("id", rule["id"], file)
    for i, part in enumerate(rule["text"].splitlines()):
        add("message" if i else "title", part, file)
    if rule.get("when"):
        add("message", rule["when"], file)
    if section.get("format") == 4:
        for literal in section.get("texts", []):
            if isinstance(literal, str):
                add("message", literal, file)
    for example in section.get("examples", []):
        add("example", example["name"], file)
    settings = read(file).path
    for item in [
        *([rule["limit"]] if "limit" in rule else []),
        *rule["numbers"],
        *rule.get("ends", []),
        *rule.get("exceptions", []),
    ]:
        if why := item.get("why"):
            add("why", why, schema if item.get("shared") else settings)
    for n, raw in enumerate(source(settings), 1):
        # A # inside a quoted why is part of the text.
        comment = next((m[1] for m in _SETTING.finditer(raw) if m[1]), None)
        if comment and (text := comment[1:].strip()):
            result.append(Line("comment", text, str(settings), n))
    return result


def tokens(text: str) -> set[str]:
    """Case-fold, split identifiers and handle simple English inflections."""
    # Keep "breadth first" distinct from "first by id" in both searches.
    text = re.sub(r"\bbreadth[\s-]+first\b", "breadth", text.casefold())
    words = set(re.findall(r"[^\W_]+", text))
    return {_stem(w) for w in words - _COMMON}


class Corpus:
    """A rare word counts more. Ten similar example names count only once."""

    def __init__(self, documents: dict[str, list[Line]]) -> None:
        self.documents = documents
        self.words = {line: tokens(line.text) for lines in documents.values() for line in lines}
        counts: Counter[str] = Counter()
        for lines in documents.values():
            counts.update({word for line in lines for word in self.words[line]})
        self.weight = {word: 1 + math.log((1 + len(documents)) / (1 + n)) for word, n in counts.items()}

    def vector(self, rule: str) -> dict[str, float]:
        """The most prominent occurrence of each stem."""
        result: dict[str, float] = {}
        for line in self.documents[rule]:
            for word in self.words[line]:
                result[word] = max(result.get(word, 0), self.weight[word] * _WEIGHT[line.field])
        return result

    def spelling(self, rule: str, stem: str) -> str:
        """Show a word as the author wrote it."""
        for line in sorted(self.documents[rule], key=lambda line: -_WEIGHT[line.field]):
            if stem in self.words[line]:
                for word in re.findall(r"[^\W_]+", line.text):
                    if _stem(word.casefold()) == stem:
                        return str(word)
        return stem

    def search(self, query: str, rule: str) -> tuple[float, Line] | None:
        """Best supporting line first, with some credit for other query words elsewhere."""
        terms = tokens(query)
        best = 0.0
        matched = None
        seen = set()
        for line in self.documents[rule]:
            hits = self.words[line] & terms
            if not hits:
                continue
            seen.update(hits)
            score = sum(self.weight[w] for w in sorted(hits)) * _WEIGHT[line.field]
            if query.casefold() == line.text.casefold():
                score *= 2
            if score > best:
                best, matched = score, line
        if not matched:
            return None
        return round(best + sum(self.weight[w] for w in sorted(seen)), 5), matched


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith(("ies", "ied")):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("sses", "ches", "shes", "xes")):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
        word = word[:-1]
    if len(word) > 5 and word.endswith("ing") and word != "swing":
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    if len(word) > 3 and word[-2:] in {"pp", "nn", "tt"}:
        word = word[:-1]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word
