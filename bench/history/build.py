"""Build each park source without running a formatter on it. Run inside a fresh archive."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PARK = Path("tests/park")
OUT = Path("out")
SCHEMA = "target/debug/lox-schema"


def run(*args: str | Path) -> str:
    """Read stdout, leaving compiler errors on stderr."""
    return subprocess.check_output(args, text=True)


def build(file: Path) -> None:
    """Compile one rule, retaining any error beside its build inputs."""
    base = OUT / file.name
    module = f"{base}.wasm"
    try:
        if file.suffix == ".py":
            from loxodrome.rules import core
            from loxodrome.rules.load import Use

            loaded = Use(PARK, file)
            one = loaded.rule(str(file))
            said = Path(f"{base}.json")
            said.write_text(one.said(loaded.schema))
            if core.command("compile", [str(file), str(said), module, str(one.times)]):
                raise ValueError("compiler refused the rule")
        elif file.suffix == ".ts":
            run("node", "typescript/build.mjs", OUT / "schema.json", PARK, file, base)
            said = Path(f"{base}.json")
            said.write_text(run(SCHEMA, "fill", PARK / "schema.toml", f"{base}.said.json", file.with_suffix(".toml")))
            times = run(SCHEMA, "times", PARK / "schema.toml", said).strip()
            run("target/debug/lox-compile", f"{base}.tree.json", PARK / "kinds.py", said, module, times)
        elif "option_env!" not in Path("rust/src/lib.rs").read_text():
            # Later versions build all rules at once.
            run("make", "-s", "foreign-plain", f"use={PARK}", f"rules={file}", f"profiling={OUT}")
        else:
            said = Path(f"{base}.json")
            said.write_text(run("target/debug/park-says", file.stem))
            subprocess.run(
                [
                    "cargo",
                    "build",
                    "-q",
                    "--locked",
                    "--lib",
                    "--profile",
                    "rule",
                    "--target",
                    "wasm32-unknown-unknown",
                    "-p",
                    "park",
                ],
                env={**os.environ, "RULE": file.stem},
                check=True,
            )
            run(
                SCHEMA,
                "finish",
                PARK / "schema.toml",
                said,
                file.with_suffix(".toml"),
                "target/wasm32-unknown-unknown/rule/park.wasm",
                module,
            )
    except Exception as error:
        print(file, error, flush=True)
        Path(f"{base}.error").write_text(str(error))


def main() -> None:
    """A failed example must not prevent the comparison on the maps."""
    OUT.mkdir()
    files = sorted(f for f in (PARK / "rules").iterdir() if f.suffix in (".py", ".rs", ".ts"))
    saved = {f: f.read_bytes() for f in PARK.rglob("*") if f.is_file()}
    try:
        (OUT / "schema.json").write_text(run(SCHEMA, "layout", PARK / "schema.toml"))
    except subprocess.CalledProcessError:
        (OUT / "schema.error").write_text(str(len(files)))
        return
    run("make", "measures")
    (OUT / "schema.json").write_text(run(SCHEMA, "layout", PARK / "schema.toml"))
    for language, ext in [("python", "py"), ("typescript", "ts")]:
        (PARK / f"kinds.{ext}").write_text(run(SCHEMA, language, PARK / "schema.toml"))
    run("cargo", "build", "-q", "--locked", "--bin", "park-says")
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(build, f) for f in files if f.suffix == ".ts"]
        for file in files:
            if file.suffix != ".ts":
                build(file)
        for job in jobs:
            job.result()
    assert all(f.read_bytes() == data for f, data in saved.items())
    with (OUT / "results.jsonl").open("w") as stream:
        subprocess.run(["target/debug/examples/history", *sorted(OUT.glob("*.wasm"))], stdout=stream, check=True)


if __name__ == "__main__":
    main()
