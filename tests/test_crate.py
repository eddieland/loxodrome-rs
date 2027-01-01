"""The two crates for crates.io also work outside this repository."""

import json
import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest


@pytest.mark.parametrize("folder", ["loxodrome-rs", "rust"])
def test_crate_alone(tmp_path: Path, folder: str) -> None:
    # The folder takes its version from the workspace. Only its package stands alone.
    shared = tomllib.loads(Path("Cargo.toml").read_text())["workspace"]["package"]
    name = tomllib.loads(Path(folder, "Cargo.toml").read_text())["package"]["name"]
    build = ["--offline", "--locked", "--no-verify", "--allow-dirty", "--target-dir", tmp_path / "target"]
    subprocess.run(["cargo", "package", "-q", *build, "-p", name], check=True)
    crate = f"{name}-{shared['version']}"
    with tarfile.open(tmp_path / "target/package" / f"{crate}.crate") as packed:
        packed.extractall(tmp_path, filter="data")
    manifest = tmp_path / crate / "Cargo.toml"
    assert "workspace = true" not in manifest.read_text()
    metadata = subprocess.check_output(
        ["cargo", "metadata", "--offline", "--no-deps", "--format-version=1", "--manifest-path", manifest]
    )
    (package,) = json.loads(metadata)["packages"]
    assert {key: package[key] for key in shared} == shared
    if folder == "loxodrome-rs":
        assert {"bindings", "python", "bench", "criterion"} <= package["features"].keys()
