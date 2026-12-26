"""The distances crate also works outside this repository."""

import json
import shutil
import subprocess
from pathlib import Path


def test_crate_alone(tmp_path: Path) -> None:
    crate = tmp_path / "loxodrome-rs"
    shutil.copytree("loxodrome-rs", crate, ignore=shutil.ignore_patterns("target", ".git"))
    manifest = str(crate / "Cargo.toml")
    metadata = subprocess.check_output(
        ["cargo", "metadata", "--offline", "--no-deps", "--format-version=1", "--manifest-path", manifest]
    )
    (package,) = json.loads(metadata)["packages"]
    assert {"bindings", "python", "bench", "criterion"} <= package["features"].keys()
