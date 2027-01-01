"""Exercise just the installed wheel and its long description from an empty uv project."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from array import array
from importlib.metadata import distribution
from pathlib import Path


def lox(*args: str, status: int = 0) -> str:
    """Check the command's real status, with no external toolchains on PATH."""
    result = subprocess.run(["lox", *args], capture_output=True, text=True)
    if result.returncode != status:
        raise AssertionError(f"lox {args} returned {result.returncode}\n{result.stdout}\n{result.stderr}")
    return result.stdout if not status else result.stdout + result.stderr


def main() -> None:
    """Read the same four files that the README asks a new user to write."""
    assert ".".join(map(str, sys.version_info[:2])) == sys.argv[1]
    os.environ["PATH"] = str(Path(sys.executable).parent)
    # Exercise the buffer API through the stable ABI without installing NumPy.
    from loxodrome import _loxodrome_rs

    zero = array("d", [0.0])
    assert _loxodrome_rs.geodesic_distance_batch(zero, zero, zero, zero, None) == [0.0]
    package = distribution("loxodrome")
    paths = package.files or []
    assert not any({"tests", "__pycache__"} & set(path.parts) or path.suffix == ".pyc" for path in paths)
    files = {path.name for path in paths}
    assert {"LICENSE", "THIRD_PARTY.txt", "COPYRIGHT-library.html", "rule.toml", "py.typed", "core.pyi"} <= files
    extension = Path(_loxodrome_rs.__file__).read_bytes()
    roots = [os.environ.get(name) for name in ("LOX_BUILD_ROOT", "CARGO_HOME", "CARGO_TARGET_DIR")]
    roots.extend(["/io/target", "/root/.cargo", "/usr/local/cargo", "/home/runner", "/Users/runner"])
    for root in roots:
        if root:
            assert os.fsencode(root + "/") not in extension, f"native extension contains the build path {root}"
    for path in paths:
        if "sboms" in path.parts:
            assert "path+file://" not in path.read_text(), f"{path} contains a local crate path"
    assert "wasmtime v" in next(path.read_text() for path in paths if path.name == "THIRD_PARTY.txt")
    readme = package.metadata["Description"]
    assert f"uv add loxodrome=={package.version}" in readme
    rule = "rules/tree_load.py"
    for name in ("schema.toml", rule, "rules/tree_load.toml", "data/rows.json"):
        text = readme.split(f"`{name}`\n\n```", 1)[1].split("\n", 1)[1].split("```", 1)[0]
        path = Path(name)
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    # The consumer can use a different mypy configuration for the rest of its project.
    with Path("pyproject.toml").open("a", encoding="utf-8") as project:
        project.write("\n[tool.mypy]\nnamespace_packages = false\n")
    before = {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file() and ".venv" not in p.parts}
    explain = json.loads(lox("explain", "tree.load/B", "--json"))
    assert explain["status"] == "finding" and explain["occurrences"][0]["changes"][0]["delta"] == -1
    assert before == {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file() and ".venv" not in p.parts}
    assert "nothing is wrong" in lox("try", rule, "--text")
    change = json.loads(lox("schema-change", ".", "schema.toml", "--json"))
    assert [r["status"] for r in change["rules"]] == ["FITS"] and not change["data"]
    assert not json.loads(lox("try", rule, "--json")).get("wrong")
    said = json.loads(lox("judge", ".", "--json"))
    assert not said["stopped"] and not said["findings"] and not said["tried"]["stopped"], said
    assert [one["measured"] for one in said["tried"]["findings"]] == [4], said
    assert [one["reason"] for one in said["tried"]["gaps"]] == ["missing_value"], said
    lox("compile", rule, "--text", "-o", "out/tree.wasm")
    assert Path("out/tree.wasm").read_bytes() == Path("target/try/tree_load.wasm").read_bytes()
    layout = json.loads(lox("layout", ".", "--json"))
    assert layout.pop("cli")["ok"]
    assert json.loads(Path("out/schema.json").read_text()) == layout
    assert json.loads(lox("profile", rule, "--json"))["rules"]
    assert Path(f"target/profile/{Path(rule).name}.last.wasm").is_file()
    for end in ("rs", "ts"):
        foreign = Path(rule).with_suffix(f".{end}")
        foreign.touch()
        assert "wheel compiles Python" in lox("try", str(foreign), "--text", status=2)
    # A wrong example fails try. A rule on trial stays separate, even on failure.
    source = Path(rule)
    source.write_text(source.read_text().replace('fails("B", 4', 'fails("B", 99'))
    assert "wrong" in lox("try", rule, "--json", status=1)
    assert json.loads(lox("judge", "--json"))["tried"]["stopped"]
    settings = source.with_suffix(".toml")
    settings.write_text(re.sub(r"trial = true", "trial = false", settings.read_text()))
    assert "stopped" in lox("judge", "--text", status=1)
    # No release is built with the feature flat-maps.
    Path("lawn").mkdir()
    flat = 'name = "lawn"\nversion = 1\ncrs = { flat = "mower", resolution = "1 mm" }\n'
    Path("lawn/schema.toml").write_text(flat + '[kind.Post]\nabout = "It stands in the lawn."\n')
    assert "Flat maps are not built yet" in lox("check", "lawn", "--text", status=2)
    print(f"loxodrome {package.version} on {sys.version}")


if __name__ == "__main__":
    main()
