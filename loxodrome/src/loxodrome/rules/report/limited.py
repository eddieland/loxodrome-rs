"""Fit a complete HTML document to a publisher's character limit."""

from __future__ import annotations

from loxodrome.rules.errors import SchemaError

from . import page
from .data import KEEP, Record, sample


def fit(data: Record, limit: int) -> tuple[str, Record]:
    """Return the framed page and the snapshot it shows. Leave the file edition alone."""
    content = page(data, embedded=True).decode()
    if len(content) <= limit:
        return content, data

    run = data["run"]
    places = max(len(part[name]) for part in (run, run["tried"]) for name in part["counts"])
    # Compression can be enough even below the file's usual packing threshold.
    # Recheck the final HTML each time. A smaller sample needn't compress better.
    reduced = data
    if data["context"]:
        reduced = sample(data, places)
    while True:
        content = page(reduced, embedded=True, pack=True).decode()
        if len(content) <= limit:
            return content, reduced
        # One long boundary can outweigh the entire list.
        if places <= KEEP and reduced["things"]:
            plain = sample(data, places, drawings=False)
            content = page(plain, embedded=True, pack=True).decode()
            if len(content) <= limit:
                return content, plain
        if not places:
            raise SchemaError("Even the run details exceed the page limit.")
        places = int(places * min(0.85, 0.95 * limit / len(content)))
        reduced = sample(data, places)
