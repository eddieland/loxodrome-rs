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

PYPI = "https://pypi.org/pypi/loxodrome"
NPM = "https://registry.npmjs.org/@eddieland%2floxodrome"
PLATFORMS = {
    "x86_64-unknown-linux-gnu": r"manylinux_2_28_x86_64",
    "aarch64-unknown-linux-gnu": r"manylinux_2_28_aarch64",
    "aarch64-apple-darwin": r"macosx_\d+_\d+_arm64",
}
ABIS = {"cp310": "cp310-cp310", "abi3": "cp311-abi3"}


def check_order(version: str) -> None:
    """Allow a retry of the newest stable release, never an older patch."""
    candidate = tuple(map(int, version.split(".")))
    for name, url, key in (
        ("PyPI", f"{PYPI}/json", "releases"),
        ("npm", NPM, "versions"),
    ):
        data = _get(url)
        if data is None or not isinstance(data.get(key), dict):
            sys.exit(f"Cannot check versions on {name}.")
        stable = [tuple(map(int, v.split("."))) for v in data[key] if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v)]
        if stable and candidate < max(stable):
            newest = ".".join(map(str, max(stable)))
            sys.exit(f"{name} already has {newest}. Cannot release the older version {version}.")


def select_attempt(current: int, artifacts: list[dict[str, Any]]) -> int:
    """Use seven files from one attempt or build all seven in the current attempt."""
    required = {f"wheels-{target}-{abi}" for target in PLATFORMS for abi in ABIS} | {"npm-local"}
    if any(not item.get("name") or not isinstance(item.get("expired"), bool) for item in artifacts):
        sys.exit("GitHub omitted an artifact name or expiry status.")
    available = {item["name"] for item in artifacts if not item["expired"]}
    for attempt in range(current - 1, 0, -1):
        if all(f"{attempt}-{name}" in available for name in required):
            return attempt
    return current


def _plan() -> None:
    current = int(os.environ["GITHUB_RUN_ATTEMPT"])
    attempt = current
    if current > 1:
        path = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/artifacts"
        pages = subprocess.check_output(["gh", "api", "--paginate", "--jq", ".artifacts | @json", path], text=True)
        attempt = select_attempt(current, [item for page in pages.splitlines() for item in json.loads(page)])
        if attempt == current and os.environ["GITHUB_EVENT_NAME"] == "release":
            version = os.environ["GITHUB_REF_NAME"].removeprefix("v")
            if _get(f"{PYPI}/{version}/json") is not None or _get(f"{NPM}/{version}") is not None:
                sys.exit("The original files are incomplete and publication already started. Release a new patch.")
    print(f"Package build attempt {attempt}.")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
        print(f"attempt={attempt}", file=out)


def _folder(name: str) -> Path:
    return Path("tested") / f"{os.environ['PACKAGE_ATTEMPT']}-{name}"


def wheels(version: str) -> dict[Path, str]:
    """Require one matching wheel for every build, before inspecting the registry."""
    expected: dict[Path, str] = {}
    for target, platform in PLATFORMS.items():
        for abi, tag in ABIS.items():
            folder = _folder(f"wheels-{target}-{abi}")
            pattern = rf"loxodrome-{re.escape(version)}-{tag}-{platform}\.whl"
            wheel, digest = _tested(folder, pattern)
            expected[wheel] = digest
    return expected


def missing_wheels(version: str, expected: dict[Path, str]) -> list[Path]:
    """Refuse a filename collision even if some of the remaining wheels are missing."""
    data = _get(f"{PYPI}/{version}/json")
    if data is None:
        return list(expected)
    info = data.get("info") or {}
    if info.get("name") != "loxodrome" or info.get("version") != version:
        sys.exit("PyPI did not confirm the project and version.")
    if not isinstance(data.get("urls"), list) or any(not item.get("filename") for item in data["urls"]):
        sys.exit(f"PyPI omitted the file list or a filename for {version}.")
    files = {item["filename"]: item for item in data["urls"]}
    extra = files.keys() - {wheel.name for wheel in expected}
    if extra or len(files) != len(data["urls"]):
        sys.exit(f"Unexpected or duplicate files on PyPI for {version}: {sorted(extra)}")
    for wheel, digest in expected.items():
        if wheel.name in files:
            item = files[wheel.name]
            if item.get("yanked") is not False or (item.get("digests") or {}).get("sha256") != digest:
                sys.exit(f"Yanked, different or unverifiable file on PyPI: {wheel.name}")
    return [wheel for wheel in expected if wheel.name not in files]


def missing_npm(version: str) -> bool:
    """Compare the registry's SHA-512 integrity with the tested tarball."""
    tarball = _tarball(version)
    data = _get(f"{NPM}/{version}")
    if data is None:
        return True
    digest = base64.b64encode(hashlib.sha512(tarball.read_bytes()).digest()).decode()
    if (
        data.get("name") != "@eddieland/loxodrome"
        or data.get("version") != version
        or (data.get("dist") or {}).get("integrity") != f"sha512-{digest}"
    ):
        sys.exit(f"Different or unverifiable tarball on npm for {version}.")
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
            found = data.get("version") or {}
            if found.get("crate") != name or found.get("num") != version or found.get("yanked") is not False:
                sys.exit(f"crates.io did not confirm an unyanked {name} {version}.")
        missing[key] = data is None
    return missing


def _tarball(version: str) -> Path:
    tarball, _ = _tested(_folder("npm-local"), rf"eddieland-loxodrome-{re.escape(version)}\.tgz")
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
    for _ in range(48):  # Registries can take a few minutes to show an upload.
        if not missing_wheels(version, expected):
            return
        time.sleep(5)
    sys.exit(f"PyPI does not have all six tested wheels for {version}")


if __name__ == "__main__":
    version = os.environ["GITHUB_REF_NAME"].removeprefix("v")
    match sys.argv[1:]:
        case ["plan"]:
            _plan()
        case ["rehearse"]:
            version = json.loads(Path("page/package.json").read_text())["version"]
            wheels(version)
            _tarball(version)
        case ["pypi"]:
            missing_npm(version)  # A conflict would strand the Python release.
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
            for _ in range(48):  # Registries can take a few minutes to show an upload.
                if not missing_npm(version):
                    break
                time.sleep(5)
            else:
                sys.exit(f"npm does not have the tested tarball for {version}")
        case ["crates"]:
            for crate, needed in missing_crates().items():
                _output(crate, needed)
        case _:
            sys.exit("Choose plan, rehearse, pypi, verify, npm, verify-npm or crates")
