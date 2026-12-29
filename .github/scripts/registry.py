"""Verify the tested files, stage only missing uploads and wait for registry visibility."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PLATFORMS = {
    "x86_64-unknown-linux-gnu": r"manylinux_2_28_x86_64",
    "aarch64-unknown-linux-gnu": r"manylinux_2_28_aarch64",
    "aarch64-apple-darwin": r"macosx_\d+_\d+_arm64",
}
ABIS = {"cp310": "cp310-cp310", "abi3": "cp311-abi3"}


def wheels(version: str) -> dict[Path, str]:
    """Require one matching wheel for every build, before inspecting the registry."""
    expected: dict[Path, str] = {}
    for target, platform in PLATFORMS.items():
        for abi, tag in ABIS.items():
            folder = Path(f"tested/wheels-{target}-{abi}")
            pattern = rf"loxodrome-{re.escape(version)}-{tag}-{platform}\.whl"
            wheel, digest = _tested(folder, pattern)
            expected[wheel] = digest
    return expected


def missing_wheels(version: str, expected: dict[Path, str]) -> list[Path]:
    """Refuse a filename collision even if some of the remaining wheels are missing."""
    data = _get(f"https://pypi.org/pypi/loxodrome/{version}/json")
    if data is None:
        return list(expected)
    if data["info"]["name"] != "loxodrome" or data["info"]["version"] != version:
        sys.exit("Unexpected PyPI project or version")
    files = {item["filename"]: item for item in data["urls"]}
    for wheel, digest in expected.items():
        if wheel.name in files:
            item = files[wheel.name]
            if item["yanked"] or item["digests"]["sha256"] != digest:
                sys.exit(f"Yanked or different file on PyPI: {wheel.name}")
    return [wheel for wheel in expected if wheel.name not in files]


def missing_npm(version: str) -> bool:
    """Compare the registry's SHA-512 integrity with the tested tarball."""
    tarball = _tarball(version)
    data = _get(f"https://registry.npmjs.org/@eddieland%2floxodrome/{version}")
    if data is None:
        return True
    digest = base64.b64encode(hashlib.sha512(tarball.read_bytes()).digest()).decode()
    if (
        data["name"] != "@eddieland/loxodrome"
        or data["version"] != version
        or data["dist"]["integrity"] != f"sha512-{digest}"
    ):
        sys.exit(f"Different tarball on npm for {version}")
    return False


def missing_crates() -> dict[str, bool]:
    """Check both manifest guards before allowing either upload. Rules has its own version."""
    metadata = subprocess.check_output(["cargo", "metadata", "--locked", "--no-deps", "--format-version=1"])
    packages = {p["name"]: p for p in json.loads(metadata)["packages"]}
    missing = {}
    for key in ("rs", "rules"):
        name = f"loxodrome-{key}"
        package = packages[name]
        if package["publish"] is not None and "crates-io" not in package["publish"]:
            sys.exit(f"{name} still forbids publication")
        version = package["version"]
        data = _get(f"https://crates.io/api/v1/crates/{name}/{version}")
        if data is not None:
            found = data["version"]
            if found["crate"] != name or found["num"] != version or found["yanked"]:
                sys.exit(f"Unexpected or yanked version for {name} {version}")
        missing[key] = data is None
    return missing


def _tarball(version: str) -> Path:
    tarball, _ = _tested(Path("tested/npm-local"), rf"eddieland-loxodrome-{re.escape(version)}\.tgz")
    return tarball


def _tested(folder: Path, pattern: str) -> tuple[Path, str]:
    files = [file for file in folder.iterdir() if file.name != "SHA256SUMS"]
    if len(files) != 1 or not re.fullmatch(pattern, files[0].name):
        sys.exit(f"Expected a single matching package in {folder}")
    file = files[0]
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    if (folder / "SHA256SUMS").read_text() != f"{digest}  {file.name}\n":
        sys.exit(f"Tested file changed: {file.name}")
    print(f"{digest}  {file.name}")
    return file, digest


def _get(url: str) -> dict[str, Any] | None:
    request = Request(url, headers={"User-Agent": "loxodrome-release (github.com/eddieland/loxodrome-rs)"})
    try:
        with urlopen(request, timeout=15) as response:
            data = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if not isinstance(data, dict):
        sys.exit(f"Invalid registry response from {url}")
    return data


def _output(key: str, value: bool) -> None:
    print(f"{key} missing: {value}")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        print(f"{key}={str(value).lower()}", file=out)


def _wait_for_pypi(version: str, expected: dict[Path, str]) -> None:
    for _ in range(12):
        if not missing_wheels(version, expected):
            return
        time.sleep(5)
    sys.exit(f"PyPI does not have all six tested wheels for {version}")


if __name__ == "__main__":
    version = os.environ["GITHUB_REF_NAME"].removeprefix("v")
    match sys.argv[1:]:
        case ["rehearse"]:
            version = json.loads(Path("page/package.json").read_text())["version"]
            wheels(version)
            _tarball(version)
        case ["pypi"]:
            _tarball(version)
            missing = missing_wheels(version, wheels(version))
            Path("dist").mkdir()
            for wheel in missing:
                shutil.copyfile(wheel, Path("dist") / wheel.name)
            _output("wheels", bool(missing))
        case ["verify"]:
            _wait_for_pypi(version, wheels(version))
        case ["npm"]:
            _wait_for_pypi(version, wheels(version))
            _output("npm", missing_npm(version))
        case ["verify-npm"]:
            for _ in range(12):
                if not missing_npm(version):
                    break
                time.sleep(5)
            else:
                sys.exit(f"npm does not have the tested tarball for {version}")
        case ["crates"]:
            for crate, needed in missing_crates().items():
                _output(crate, needed)
        case _:
            sys.exit("Choose rehearse, pypi, verify, npm, verify-npm or crates")
