"""Save the ordinary module and report of each park rule for byte comparison.

Run make measures in each checkout and install its native package first.
Use the same interpreter with this file's absolute path in both trees.
Run make test-native first to reuse its ordinary Rust modules.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> None:
    """Write one module and its exact JSON bytes for each park source."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", nargs="+", choices=("rs", "ts", "py"), default=("py", "ts", "rs"))
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd() / "loxodrome/src"))
    from loxodrome import _loxodrome_rs as native
    from loxodrome.rules import core
    from loxodrome.rules.errors import SchemaError
    from loxodrome.rules.fuzz.builds import Builds
    from loxodrome.rules.load import printed

    assert Path(native.__file__).resolve().is_relative_to(Path.cwd())
    folder = Path("tests/park")
    out = Path("target/plain-park")
    out.mkdir(exist_ok=True, parents=True)
    scratch = Path("target/before")
    scratch.mkdir(exist_ok=True)
    layout = printed("layout", folder / "schema.toml")
    rows = (folder / "results.json").read_text()
    budgets = folder / "budgets.toml"
    multipliers = core.budgets(str(budgets))
    with TemporaryDirectory() as temp:
        build = Builds(Path(temp))
        build.stage(folder, measures=False)
        for lang in args.languages:
            for file in sorted((folder / "rules").glob(f"*.{lang}")):
                if lang == "rs":
                    path = Path("target") / (file.name + ".wasm")
                    if not path.is_file():
                        path = scratch / (file.name + ".plain.wasm")
                        if not path.is_file():
                            subprocess.run(
                                ["make", "-s", "foreign-plain", f"rule={file}", f"profiling={scratch}"], check=True
                            )
                    wasm = path.read_bytes()
                else:
                    try:
                        module = build.module(file, explain=True)
                    except SchemaError as error:
                        # The park has one intentionally unbuildable TypeScript example.
                        if file.name != "slide_early.ts" or "howMany measures only" not in str(error):
                            raise
                        (out / (file.name + ".refused")).write_text(str(error))
                        continue
                    rule = json.loads(core.rule_section(module))["rule"]["id"]
                    wasm = build.plain(file, multipliers.get(rule, (1, ""))[0])
                (out / (file.name + ".wasm")).write_bytes(wasm)
                modules: list[tuple[str, bytes, str | None, str]] = [
                    (file.with_suffix(".wasm").name, wasm, core.digest(file.read_bytes()), "")
                ]
                if json.loads(core.rule_section(wasm)).get("measures"):
                    modules.extend(
                        (f.name, f.read_bytes(), None, "") for f in sorted((folder / "measures").glob("*.wasm"))
                    )
                run = core.Kept.capture(layout, "", budgets.read_text(), True, modules, rows)
                report = run.output(False)[1].encode()
                # Deliberately faulty rules have stopped reports. Keep those
                # bytes too, including the file and line of the failure.
                if json.loads(report).get("stopped"):
                    print("stopped", file.name, flush=True)
                (out / (file.name + ".json")).write_bytes(report)
                print(file.name, flush=True)


if __name__ == "__main__":
    main()
