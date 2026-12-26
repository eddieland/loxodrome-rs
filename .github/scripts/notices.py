"""Collect the license texts of the locked dependencies, including target-specific ones."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path


def output(*command: str) -> str:
    """Run a tool from the pinned Rust toolchain."""
    return subprocess.check_output(command, text=True).strip()


def licenses(folder: Path) -> list[Path]:
    """Use the files supplied with the precise crate in Cargo.lock."""
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.name.lower().startswith(("license", "licence", "copying", "copyright", "notice"))
    )


def notices(package: str) -> str:
    """List every normal dependency once. Keep build tools and tests out."""
    tree = output("cargo", "tree", "--locked", "-p", package, "-e", "normal", "--target", "all", "--prefix", "none")
    names = set(re.findall(r"^([\w-]+ v\S+)", tree, re.MULTILINE))
    crates = json.loads(output("cargo", "metadata", "--locked", "--format-version=1"))["packages"]
    folders = {crate["name"]: Path(crate["manifest_path"]).parent for crate in crates}
    rust = Path(output("rustc", "--print", "sysroot")) / "share/doc/rust/licenses"
    texts: dict[str, list[str]] = {}
    for crate in sorted(crates, key=lambda item: item["id"]):
        name = crate["name"]
        key = f"{name} v{crate['version']}"
        if key not in names:
            continue
        names.remove(key)
        if not crate["source"]:
            continue
        license_id = crate["license"]
        files = licenses(Path(crate["manifest_path"]).parent)
        # These subcrates declare their workspace license but omit the file.
        if not files and license_id == "Apache-2.0 WITH LLVM-exception":
            files = [folders["wasmtime"] / "LICENSE"]
        if not files and name == "rstar" and license_id == "MIT OR Apache-2.0":
            files = [rust / "Apache-2.0.txt"]
        if not files:
            raise ValueError(f"No license text for {key}")
        for path in files:
            text = path.read_text(encoding="utf-8").strip()
            texts.setdefault(text, []).append(f"{key} ({license_id})")
    if names:
        raise ValueError(f"No crate metadata for {sorted(names)}")
    for filename in ("MIT", "Apache-2.0", "LLVM-exception", "Unicode-3.0", "BSD-2-Clause"):
        text = (rust / f"{filename}.txt").read_text(encoding="utf-8").strip()
        texts.setdefault(text, []).append(f"Rust standard library ({filename})")
    out = ["Third-party notices", output("rustc", "--version"), "Copyright The Rust Project Developers"]
    for text, used in texts.items():
        out.extend(["", "=" * 72, *sorted(used), "", text])
    return "\n".join(line.rstrip() for line in "\n".join(out).splitlines()) + "\n"


if __name__ == "__main__":
    doc = Path(output("rustc", "--print", "sysroot")) / "share/doc/rust/COPYRIGHT-library.html"
    for package, folder in (("loxodrome-python", Path("loxodrome")), ("loxodrome-engine", Path("page"))):
        (folder / "THIRD_PARTY.txt").write_text(notices(package), encoding="utf-8")
        shutil.copyfile(doc, folder / doc.name)
    shutil.copyfile("LICENSE", "page/LICENSE")
