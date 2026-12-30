"""Copy healthy park rules into a new folder until it has the wanted number, each with its own id."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

PARK = Path("tests/park")
# These stop, use up their budget or do not build, and that is what they are for.
FAULTY = {"slide_late"}


def generate(folder: Path, count: int, language: str = "py") -> list[Path]:
    """Write the rules in turn. Two copies differ in their id, so no cache can take one for the other."""
    rules = folder / "rules"
    rules.mkdir(parents=True)
    (folder / "measures").mkdir()
    shutil.copy(PARK / "schema.toml", folder)
    shutil.copy(PARK / "measures/park-measures.wasm", folder / "measures")
    sources = [f for f in sorted((PARK / "rules").glob("*.py")) if f.stem not in FAULTY]
    if language == "ts":
        sources = [f.with_suffix(".ts") for f in sources if f.with_suffix(".ts").is_file()]
    module = ".".join(folder.parts)
    written = []
    for i in range(count):
        source = sources[i % len(sources)]
        name = f"r{i:04}_{source.stem}"
        text = source.read_text()
        id = source.stem.replace("_", ".", 1)
        pattern = rf'"{re.escape(id)}"'
        assert re.search(pattern, text), source
        text = re.sub(pattern, f'"{id}_{i:04}"', text, count=1)
        text = text.replace("from tests.park.kinds import", f"from {module}.kinds import")
        target = rules / f"{name}{source.suffix}"
        target.write_text(text)
        settings = source.with_suffix(".toml")
        if settings.is_file():
            shutil.copy(settings, target.with_suffix(".toml"))
        written.append(target)
    return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="a new folder below this one, such as target/speed/yard_100")
    parser.add_argument("count", type=int)
    parser.add_argument("--language", choices=("py", "ts"), default="py")
    args = parser.parse_args()
    generate(args.folder, args.count, args.language)
