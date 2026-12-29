"""Build the native declaration and the sole Wasm library of a standard crate.

A watch owns exactly one private workspace. Cargo never has to infer that a
rule changed: remove the three local completion markers before rebuilding.
The native compiler can reuse unchanged queries. The declaration is
a program, so run it again even on a map edit.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import printed

# The two shipped schema generators differ only in watching words.rs.
# A custom build script can have arbitrary, unreported dependencies.
_GENERATORS = {
    "f62c3e64f0b271b488b788997e2ef53b797ef000144d71d05a40bb866b040ced",
    "8df3ee6d10c333f4d4f77d61f3cf7e3661139e349ef8fb919e1777ae27664dae",
}
_WASM = Path("wasm32-unknown-unknown/rule")
_NATIVE = Path("debug")
_HOME = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).absolute()


def tool_paths() -> set[Path]:
    """Pin the installed SDK and registry sources for a Linux session."""
    if sys.platform != "linux":
        return set()
    tools = {_HOME / "registry" / "src", _HOME / "registry" / "cache", Path("rust-toolchain.toml").absolute()}
    tools.add(Path(os.environ.get("RUSTUP_HOME", Path.home() / ".rustup")).absolute() / "settings.toml")
    tools.add(Path("/bin/sh"))
    for location in (_HOME, *(parent / ".cargo" for parent in Path.cwd().parents)):
        tools.update((location / "config", location / "config.toml"))
    for name in ("rustc", "cargo", "rustup", "cc", "ld"):
        for directory in os.get_exec_path():
            tools.add((Path(directory) / name).absolute())
        path = shutil.which(name)
        if path:
            tools.update((Path(path).absolute(), Path(path).resolve()))
    try:
        sysroot = Path(
            subprocess.check_output(["rustc", "--print", "sysroot"], stderr=subprocess.DEVNULL, text=True).strip()
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if not sysroot.is_absolute():
        return set()
    return tools | {sysroot / "lib", sysroot / "bin"}


class _Open(Exception):
    """The ordinary, empty-target build must decide this case."""


def _check(condition: bool, reason: str) -> None:
    if not condition:
        raise _Open(reason)


def _manifest(file: Path) -> dict[str, Any]:
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(file.read_text(encoding="utf-8"))
    raise _Open("cannot check the crate manifest")


def _stock(folder: Path, work: Path) -> None:
    _check(sys.platform == "linux", "cannot monitor the Rust tools")
    _check(Path("Cargo.lock").is_file() and Path("rust-toolchain.toml").is_file(), "no locked toolchain")
    for key in os.environ:
        if key in {"CARGO_HOME", "CARGO_BUILD_JOBS", "CARGO_PROFILE_RELEASE_LTO"}:
            continue
        if key.startswith(("CARGO_", "RUSTC", "RUSTFLAGS", "RUSTUP_TOOLCHAIN", "MAKEFLAGS", "MAKEFILES")):
            raise _Open(f"custom build option {key}")
    configs = [_HOME, *(p / ".cargo" for p in (Path.cwd(), *Path.cwd().parents, work, *work.parents))]
    _check(
        not any((p / name).exists() for p in configs for name in ("config", "config.toml")),
        "custom Cargo configuration",
    )
    _check(hashlib.sha256((folder / "build.rs").read_bytes()).hexdigest() in _GENERATORS, "custom build script")
    for local in map(Path, ("rust", "digest", "engine", "schema")):
        manifest = _manifest(local / "Cargo.toml")
        _check(
            not (local / "build.rs").exists()
            and "build" not in manifest["package"]
            and not manifest.get("lib", {}).get("proc-macro"),
            "custom dependency build",
        )
    data = _manifest(folder / "Cargo.toml")
    _check(
        data["package"].keys() <= {"name", "description", "version", "edition", "license", "publish"},
        "custom crate options",
    )
    _check(data.keys() <= {"package", "lib", "bin", "dependencies", "build-dependencies"}, "custom manifest")
    _check(data["package"]["name"] == folder.name and "build" not in data["package"], "custom crate")
    _check(data.get("lib") == {"path": "lib.rs", "crate-type": ["cdylib", "rlib"]}, "custom library")
    _check(data.get("bin") == [{"name": f"{folder.name}-says", "path": "say.rs"}], "custom binaries")
    for field, dep, relative in [
        ("dependencies", "loxodrome-rules", "rust"),
        ("build-dependencies", "loxodrome-schema", "schema"),
    ]:
        _check(data.get(field) == {dep: {"path": os.path.relpath(relative, folder)}}, "custom crate dependencies")
    _check(
        not (folder / "measures/Cargo.toml").exists() or any((folder / "measures").glob("*.wasm")),
        "build measures first",
    )


def _files(folder: Path) -> tuple[dict[Path, bytes], dict[Path, bytes]]:
    """Separate the frozen build inputs from the Rust bodies that may change."""
    manifest = _manifest(Path("Cargo.toml"))
    _check(manifest.keys() <= {"workspace", "profile"}, "custom workspace")
    members = [Path(name) for name in manifest["workspace"]["members"]]
    _check(folder in members, "not a workspace member")
    fixed = {p: p.read_bytes() for p in map(Path, ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml"))}
    wrapper = Path("rust/guest-rustc.sh")
    _check(
        wrapper.is_file() and not wrapper.is_symlink() and os.access(wrapper, os.X_OK),
        "missing, linked or non-executable guest compiler wrapper",
    )
    fixed[wrapper] = wrapper.read_bytes()
    sources = {}
    for member in (folder, Path("rust"), Path("engine"), Path("schema"), Path("digest")):
        _check(
            not member.is_absolute() and ".." not in member.parts and member.resolve() == member.absolute(),
            "linked workspace member",
        )
        for root, dirs, names in os.walk(member):
            path = Path(root)
            dirs[:] = [d for d in dirs if d not in ("target", ".git", "__pycache__") and path / d not in members]
            _check(not any((path / d).is_symlink() for d in dirs), "linked crate directory")
            for name in names:
                file = path / name
                if (
                    file.suffix not in (".rs", ".md")
                    and not (file.suffix == ".toml" and member != folder)
                    and name not in ("Cargo.toml", "schema.toml")
                    and not name.startswith("words.")
                ):
                    continue
                _check(not file.is_symlink(), "linked crate input")
                data = file.read_bytes()
                if member == folder and file.suffix == ".rs" and file != folder / "build.rs":
                    # Native declarations normally only construct data. In particular
                    # do not extend the fast path to file I/O or extra native libraries.
                    text = (
                        data.replace(b"std::sync::atomic::", b"")
                        .replace(b"std::process::ExitCode", b"")
                        .replace(b'include!(concat!(env!("OUT_DIR"), "/kinds.rs"))', b"")
                    )
                    _check(
                        not re.search(rb"\b(std|extern|unsafe|env|option_env|macro_rules|proc_macro|path)\b", text),
                        "rule crate may access outside inputs",
                    )
                    # Accept literal source includes only. A .md or .toml file
                    # could otherwise introduce unchecked executable code.
                    text = re.sub(rb'\binclude\s*!\s*\(\s*"[a-zA-Z0-9_./-]+\.rs"\s*\)', b"", text)
                    text = re.sub(rb"(?m)^\s*///.*$", b"", text)
                    text = text.replace(b'include_str!("rules.md")', b"")
                    _check(not re.search(rb"\b(include|include_str|include_bytes)\b", text), "unverified include")
                    if file in (folder / "words.rs", folder / "say.rs"):
                        fixed[file] = data
                    else:
                        sources[file] = data
                else:
                    fixed[file] = data
    return fixed, sources


def _digest(files: dict[Path, bytes]) -> bytes:
    digest = hashlib.sha256()
    for path, data in sorted(files.items()):
        digest.update(os.fsencode(path) + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.digest()


def _write(root: Path, files: dict[Path, bytes]) -> None:
    for path, data in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


# Bind the shortcut for the stock generator to its implementation, SDK,
# profiles and lockfile. A locally modified generator must execute normally.
_SDK = "50649e731f3e21e7e1fb73b0e9df26e820e55d8990f6ad94acfcf86f286cd645"


def _sdk(fixed: dict[Path, bytes]) -> bytes:
    return _digest(
        {p: b for p, b in fixed.items() if p.parts[0] in ("rust", "engine", "schema", "digest") or len(p.parts) == 1}
    )


def _vendor(root: Path) -> None:
    # Only the rule SDK and serde_json remain in the build. Supply Cargo
    # with the locked archives instead of executable code in a mutable
    # registry/src directory or a network resolver.
    crates = {
        "equivalent",
        "foldhash",
        "hashbrown",
        "indexmap",
        "itoa",
        "memchr",
        "proc-macro2",
        "quote",
        "serde",
        "serde_core",
        "serde_derive",
        "serde_json",
        "syn",
        "unicode-ident",
        "zmij",
    }
    # Only one of the locked versions is in the SDK declaration tree.
    selected = {"syn": "3.", "hashbrown": "0.17."}
    for package in _manifest(root / "Cargo.lock")["package"]:
        name, version = package["name"], package["version"]
        if name not in crates or not version.startswith(selected.get(name, "")):
            continue
        stem = f"{name}-{version}"
        paths = list((_HOME / "registry/cache").glob(f"*/{stem}.crate"))
        _check(len(paths) == 1, "missing or ambiguous locked package")
        data = paths[0].read_bytes()
        _check(hashlib.sha256(data).hexdigest() == package["checksum"], "package checksum changed")
        vendor = root / "vendor"
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for item in archive:
                if item.isdir():
                    continue
                path = Path(item.name)
                _check(item.isfile() and path.parts[0] == stem and ".." not in path.parts, "invalid package entry")
                source = archive.extractfile(item)
                _check(source is not None, "unreadable package")
                assert source is not None
                _write(vendor, {path: source.read()})
        (vendor / stem / ".cargo-checksum.json").write_text(json.dumps(dict(package=package["checksum"], files={})))
    config = b'[source.crates-io]\nreplace-with = "locked"\n[source.locked]\ndirectory = "vendor"\n'
    _write(root, {Path(".cargo/config.toml"): config})


def _workspace(root: Path, folder: Path, fixed: dict[Path, bytes]) -> None:
    _check(_sdk(fixed).hex() == _SDK, "changed generator, SDK, profile or dependency lock")
    files = {
        p: b for p, b in fixed.items() if p.is_relative_to("rust") or p.is_relative_to(folder) or len(p.parts) == 1
    }
    manifest = folder / "Cargo.toml"
    _check(b"[build-dependencies]" in files[manifest], "nonstandard generator")
    files[manifest] = files[manifest].split(b"[build-dependencies]")[0]
    # Only the guest needs a dynamic library. Its rustc command below
    # sets the crate type explicitly, leaving one native rlib to link.
    files[manifest] = re.sub(rb"(?m)^[ \t]*crate-type[ \t]*=.*$", b'crate-type = ["rlib"]', files[manifest], count=1)
    # Cargo unifies these serde_json features for the workspace's native
    # declaration. In particular, preserve_order determines the exact bytes
    # of the rule section. The ordinary Wasm build selects only this crate.
    files[Path("rust/Cargo.toml")] += b"""
[target.'cfg(not(target_arch = "wasm32"))'.dependencies.serde_json]
version = "1"
features = ["preserve_order", "float_roundtrip", "raw_value"]
"""
    members = json.dumps(["rust", str(folder)])
    files[Path("Cargo.toml")] = re.sub(
        rb"(?m)^members = .*", f"members = {members}".encode(), files[Path("Cargo.toml")]
    )
    # Run the installed schema compiler directly. The only build script
    # copies its exact output into Cargo's generated-source directory.
    files[folder / "build.rs"] = b"""fn main() {
    let out = std::env::var("OUT_DIR").unwrap();
    std::fs::copy("generated", std::path::Path::new(&out).join("kinds.rs")).unwrap();
}
"""
    _write(root, files)
    (root / "rust/guest-rustc.sh").chmod(0o700)
    expected = _manifest(manifest)
    del expected["build-dependencies"]
    expected["lib"]["crate-type"] = ["rlib"]
    _check(_manifest(root / manifest) == expected, "nonstandard crate configuration")
    (root / folder / "generated").write_text(printed("rust", root / folder / "schema.toml"), encoding="utf-8")
    _vendor(root)


class Rust:
    """One bounded target and one pair of verified artifacts per watch."""

    def __init__(self) -> None:
        self.session: TemporaryDirectory[str] | None = None
        self.base: bytes | None = None
        self.body: bytes | None = None
        self.products: bytes | None = None
        self.children: list[subprocess.Popen[bytes]] = []
        self.version: bytes | None = None

    def close(self) -> None:
        """Do not leave partial output for a subsequent build."""
        for child in self.children:
            if child.poll() is None:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()
        self.children.clear()
        if self.session:
            self.session.cleanup()
            self.session = None
        self.base = self.body = self.products = None

    def build(self, work: Path, file: Path) -> str:
        """Return a fallback reason if any input or output could not be verified."""
        try:
            self._build(work, file)
            return ""
        except _Open as problem:
            reason = str(problem)
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
            reason = "unverified inputs or build error"
        self.close()
        return reason

    def _version(self) -> bytes:
        # Inputs.guard invalidates the session on a tool or registry write.
        # Bind a new target to the versions and the actual launch programs.
        if self.version is None:
            digest = hashlib.sha256()
            for name in ("rustc", "cargo"):
                tool = shutil.which(name)
                if not tool:
                    raise _Open(f"missing {name}")
                digest.update(hashlib.sha256(Path(tool).read_bytes()).digest())
                digest.update(subprocess.check_output([tool, "-vV"], stderr=subprocess.DEVNULL))
            self.version = digest.digest()
        return self.version

    def _build(self, work: Path, file: Path) -> None:
        folder = file.parent.parent
        _stock(folder, work)
        fixed, sources = _files(folder)
        _check(file in sources, "missing rule")
        # Treat additions, deletions and moves as structural changes too.
        base = _digest({**fixed, **dict.fromkeys(sources, b""), Path("selected"): os.fsencode(file) + self._version()})
        body = _digest(sources)
        if base != self.base:
            self.close()
            self.session = TemporaryDirectory(dir=work.parent)
            _workspace(Path(self.session.name), folder, fixed)
            self.base = base
        assert self.session
        root = Path(self.session.name)
        target = root / "target"
        name = folder.name
        exe = target / _NATIVE / f"{name}-says"
        wasm = target / _WASM / f"{name}.wasm"
        if self.body != body:
            _write(root, sources)
            if self.body is not None:
                for profile, marker in [
                    (_NATIVE, f"lib-{name}"),
                    (_NATIVE, f"bin-{name}-says"),
                    (_WASM, f"lib-{name}"),
                ]:
                    markers = list((target / profile / "build" / name).glob(f"*/fingerprint/{marker}"))
                    _check(len(markers) == 1, "unknown Cargo layout")
                    markers[0].unlink()
            self.body = None
            self._compile(root, target, file)
            self._dependencies(root, target, file, sources, fixed, self.products is None)
        guest = wasm.read_bytes()
        products = _digest({exe: exe.read_bytes(), wasm: guest})
        if self.body is not None:
            _check(self.products == products, "private compiler output changed")
        self.products, self.body = products, body
        # No result of executing the native declaration survives the turn.
        child = self._start([str(exe), file.stem], root, dict(os.environ), stdout=subprocess.PIPE)
        said, _ = child.communicate()
        _check(child.returncode == 0, "declaration failed")
        self.children.clear()
        builds = Builds(work)
        builds.stage(folder, measures=False)
        staged = builds.root / file
        _check(staged.read_bytes() == sources[file], "rule changed during compilation")
        schema = staged.parent.parent / "schema.toml"
        _check(schema.read_bytes() == fixed[folder / "schema.toml"], "schema changed during compilation")
        result = core.finish_rule(str(schema), said.decode(), str(staged.with_suffix(".toml")), guest)
        (work / "rule.wasm").write_bytes(result)

    def _start(
        self, command: list[str], cwd: Path, env: dict[str, str], *, stdout: int = subprocess.DEVNULL
    ) -> subprocess.Popen[bytes]:
        child = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self.children.append(child)
        return child

    def _compile(self, root: Path, target: Path, file: Path) -> None:
        # Match the ordinary Rust recipe, including trimming panic locations.
        # Only the native declaration is incremental.
        name = file.parent.parent.name
        env = dict(
            {k: os.environ[k] for k in ("PATH", "HOME", "RUSTUP_HOME", "CARGO_BUILD_JOBS") if k in os.environ},
            CARGO_HOME=str(root / ".cargo"),
            CARGO_TARGET_DIR=str(target),
            CARGO_BUILD_BUILD_DIR=str(target),
            CARGO_BUILD_FINGERPRINT="content",
            CARGO_PROFILE_DEV_DEBUG="false",
            CARGO_INCREMENTAL="0",
        )
        command = ["cargo", "-Zchecksum-freshness"]
        if self.products is None:
            setup = self._start([*command, "generate-lockfile", "--offline"], root, env)
            _check(setup.wait() == 0, "locked packages unavailable")
            self.children.clear()
        native = dict(env, CARGO_INCREMENTAL="1", RUSTFLAGS="-Zincremental-verify-ich=yes")
        self._start([*command, "build", "-q", "--frozen", "--bin", f"{name}-says"], root, native)
        # Cargo hashes the workspace wrapper name. Use the same bare name
        # here and in Make so no private absolute path affects the guest.
        self._start(
            [
                *command,
                "rustc",
                "-q",
                "--frozen",
                "--lib",
                "--crate-type",
                "cdylib",
                "--profile",
                "rule",
                "--target",
                "wasm32-unknown-unknown",
                "-p",
                name,
            ],
            root,
            dict(
                env,
                RULE=file.stem,
                CARGO_PROFILE_RULE_TRIM_PATHS="all",
                PATH=os.pathsep.join((str(root / "rust"), env["PATH"])),
                RUSTC_WORKSPACE_WRAPPER="guest-rustc.sh",
            ),
        )
        for child in self.children:
            _check(child.wait() == 0, "isolated Cargo build failed")
        self.children.clear()

    @staticmethod
    def _dependencies(
        root: Path, target: Path, file: Path, sources: dict[Path, bytes], fixed: dict[Path, bytes], cold: bool
    ) -> None:
        # rustc reports nested include!, #[path], doc includes and generated
        # inputs. Any unknown path or dep-info format disqualifies this build.
        folder = file.parent.parent
        name = folder.name
        reports: dict[Path, dict[Path, tuple[str, str]]] = {}
        libraries = []
        for profile in (_NATIVE, _WASM):
            crate = target / profile / "build" / name
            for stem in [name, name + "_says"] if profile == _NATIVE else [name]:
                files = list(crate.glob(f"*/out/{stem}.d"))
                files.extend(crate.glob(f"*/out/{stem}-*.d"))
                _check(len(files) == 1, "unknown compiler dependency list")
                checksums: dict[Path, tuple[str, str]] = {}
                reports[files[0]] = checksums
                if stem == name:
                    libraries.append(checksums)
                else:
                    binary = checksums
        # The dependency tree is immutable within this session. Check all
        # transitive reads when accepting it, and both local builds every time.
        registry = root / "vendor"
        for report in set(target.glob("**/out/*.d")) if cold else set(reports):
            seen = False
            for line in report.read_text().splitlines():
                if not line.startswith("# checksum:"):
                    continue
                seen = True
                fields = line.split(" ", 3)
                _check(
                    len(fields) == 4
                    and re.fullmatch(r"checksum:blake3=[0-9a-f]{64}", fields[1]) is not None
                    and re.fullmatch(r"file_len:[0-9]+", fields[2]) is not None,
                    "unrecognised checksum record",
                )
                path = (root / fields[3]).resolve()
                if report not in reports and (path.is_relative_to(registry) or path.is_relative_to(target)):
                    continue
                if path.is_relative_to(target) and path.name == "kinds.rs":
                    local = folder / "generated"
                    _check(path.read_bytes() == (root / local).read_bytes(), "different generated kinds")
                else:
                    _check(path.is_relative_to(root), "outside compiler read")
                    local = path.relative_to(root)
                    _check(local in sources or local in fixed, "unstaged compiler read")
                if report in reports:
                    data = (
                        (root / local).read_bytes()
                        if local.name == "generated"
                        else (sources[local] if local in sources else fixed[local])
                    )
                    _check(fields[2] == f"file_len:{len(data)}", "unexpected compiler input length")
                    _check(local not in reports[report], "duplicate compiler input")
                    reports[report][local] = fields[1], fields[2]
            if report in reports:
                _check(seen, "compiler did not report checksums")
        # The bin entry point is fixed for the life of this target. Require
        # the native library to report exactly the same inputs and checksums
        # as the independently compiled, non-incremental guest.
        _check(set(binary) == {folder / "say.rs"}, "extra declaration inputs")
        _check(
            {file, folder / "lib.rs"} <= libraries[0].keys() and libraries[0] == libraries[1],
            "different native and Wasm compiler inputs",
        )
