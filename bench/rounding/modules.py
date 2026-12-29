"""Compile every trusted Python fixture to a separate output location, including slide.gap."""

from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.load import Use

for package in ("park", "frozen"):
    root = Path("tests") / package
    folder = Path("target/rounding") / package
    folder.mkdir(parents=True, exist_ok=True)
    use = Use(root)
    (folder / "schema.json").write_text(use.schema.layout)
    for rule in use.rules:
        said = folder / f"{rule.file.name}.json"
        said.write_text(rule.said(use.schema))
        wasm = folder / f"{rule.file.name}.wasm"
        if core.command("compile", [str(rule.file), str(said), str(wasm), str(rule.times)]):
            raise SystemExit(f"Cannot compile {rule.file}")
