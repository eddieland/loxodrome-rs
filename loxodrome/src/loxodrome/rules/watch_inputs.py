"""Wake a watch on writes, including additions, directory moves and link changes.

Events are a reason to build, never evidence that a previous build is valid.
Watch directories, since a previously failing import has no file to watch.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import stat
import struct
import sys
from contextlib import suppress
from importlib.machinery import all_suffixes
from pathlib import Path

from loxodrome import _loxodrome_rs

# Linux inotify.h. Include writes before close as well as atomic replacements.
_MODIFY, _ATTRIB, _CLOSE_WRITE = 2, 4, 8
_MOVED_FROM, _MOVED_TO, _CREATE, _DELETE = 64, 128, 256, 512
_DELETE_SELF, _MOVE_SELF, _OVERFLOW, _ISDIR = 1024, 2048, 16384, 0x40000000
_MASK = _MODIFY | _ATTRIB | _CLOSE_WRITE | _MOVED_FROM | _MOVED_TO | _CREATE | _DELETE | _DELETE_SELF | _MOVE_SELF
_EVENT = struct.Struct("iIII")
_SKIP = {".git", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}


def _digest(file: Path) -> bytes:
    try:
        with file.open("rb") as stream:
            result = hashlib.sha256()
            while data := stream.read(1024 * 1024):
                result.update(data)
            return result.digest()
    except OSError:
        return b""


class Inputs:
    """Observe a checkout and its search paths without relying on filesystem times."""

    def __init__(self, work: Path, paths: list[Path]) -> None:
        self.work = work.absolute()
        self.outputs = []
        for fd in (1, 2):
            with suppress(OSError):
                info = os.fstat(fd)
                if stat.S_ISREG(info.st_mode):
                    self.outputs.append(info)
        self.root = Path.cwd()
        self.paths = set(p.absolute() for p in paths)
        self.project = paths[0].absolute().parent.parent
        if paths[0].suffix == ".py":
            self.paths.add(self.project / "__pycache__/kinds.py.sha256")
        self.listings: set[Path] = set()
        self.search = {Path(p).absolute() for p in sys.path[1:]}
        self.search.update(Path(p).absolute() for p in os.getenv("MYPYPATH", "").split(os.pathsep) if p)
        self.host = {
            Path(sys.executable),
            Path(sys.executable).resolve(),
            Path(_loxodrome_rs.__file__),
            Path(__file__).absolute().parent.parent,
            Path(__file__).resolve().parent.parent,
            Path(sys.prefix) / "pyvenv.cfg",
            Path(sys.executable).parent / "ruff",
        }
        # Imports can traverse a linked file at any depth. Keep both the
        # logical path (retargets) and every installed target (in-place edits).
        for module in tuple(sys.modules.values()):
            if source := getattr(module, "__file__", None):
                path = Path(source).absolute()
                if path.is_file():
                    self.host.update((path, path.resolve()))
        self.startup = {p.resolve() for p in self.search if p.is_dir()}
        self.host.update(
            p / name for p in self.startup for name in ("loxodrome", "sitecustomize", "usercustomize", "mypy", "ruff")
        )
        self.parents = {parent for path in self.host for parent in path.parents}
        self.custom = {name + ext for name in ("loxodrome", "sitecustomize", "usercustomize") for ext in all_suffixes()}
        self.sdk: set[Path] = set()
        self.direct = self.paths.copy()
        self.request = 0
        self.generation = 0
        self.restart = False
        self.fd = -1
        self.dirs: dict[int, Path] = {}
        self.files: dict[int, Path] = {}
        self.names: dict[Path, set[str]] = {}
        self.trees: set[Path] = set()
        self.contents: dict[Path, bytes] = {}
        if sys.platform == "linux":
            self.lib = ctypes.CDLL(None, use_errno=True)
            self._listen()

    def close(self) -> None:
        """Release every directory subscription."""
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def guard(self, paths: set[Path]) -> None:
        """Invalidate the loaded tools on replacement, including through links."""
        if paths and not self.sdk:
            paths = paths | {p.resolve() for p in paths}
            self.sdk = paths
            self.host.update(paths)
            self.parents.update(parent for path in paths for parent in path.parents)
            self.generation += 1
            if self.fd >= 0:
                self._listen()

    def _listen(self) -> None:
        # Drain the old subscriptions too. A write to a loaded tool while
        # attaching new directories must invalidate the template.
        old, dirs, files = self.fd, self.dirs, self.files
        self.dirs, self.files = {}, {}
        self.fd = self.lib.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if self.fd >= 0:
                self._scan()
        except OSError:
            # For example, the kernel's per-user watch limit was reached.
            self.close()
        finally:
            if old >= 0:
                try:
                    self._events(old, dirs, files)
                finally:
                    os.close(old)

    def _ignore(self, path: Path) -> bool:
        if self.outputs:
            with suppress(OSError):
                info = path.stat()
                if any(os.path.samestat(info, output) for output in self.outputs):
                    return True
        return (
            path.name in _SKIP
            or path == self.project / "kinds.ts"
            or path in (self.work, self.root / "target", self.root / ".venv")
        )

    def _watch(self, folder: Path) -> None:
        if self.fd >= 0:
            wd = self.lib.inotify_add_watch(self.fd, os.fsencode(folder), _MASK)
            if wd < 0:
                raise OSError(ctypes.get_errno(), str(folder))
            self.dirs[wd] = folder

    def _file(self, path: Path) -> None:
        if self.fd < 0:
            self.contents[path] = _digest(path)
        elif path.stat().st_nlink > 1:
            # A write through an alias outside the tree only notifies the inode.
            wd = self.lib.inotify_add_watch(self.fd, os.fsencode(path), _MASK)
            if wd < 0:
                raise OSError(ctypes.get_errno(), str(path))
            self.files[wd] = path

    def _path(self, file: Path) -> None:
        # Follow one component at a time. Resolving straight to the final
        # file hides replacements of intermediate links and missing parents.
        folder = Path(file.anchor)
        protected = self._loaded(file)
        pending = list(reversed(file.parts[1:]))
        links = 0
        while pending:
            name = pending.pop()
            if name == "..":
                folder = folder.parent
                continue
            if folder not in self.trees:
                if folder not in self.names:
                    self._watch(folder)
                    self.names[folder] = set()
                self.names[folder].add(name)
            path = folder / name
            if path.is_symlink():
                if links >= 40:
                    return
                links += 1
                target = path.readlink()
                if protected:
                    self.host.add(path)
                    self.parents.update(path.parents)
                    with suppress(RuntimeError, OSError):
                        resolved = file.resolve()
                        self.host.add(resolved)
                        self.parents.update(resolved.parents)
                if self.fd < 0:
                    self.contents[path] = os.fsencode(target)
                if target.is_absolute():
                    folder = Path(target.anchor)
                    pending.extend(reversed(target.parts[1:]))
                else:
                    pending.extend(reversed(target.parts))
            elif path.is_dir():
                if self.fd < 0:
                    self.contents[path] = b"directory"
                folder = path
            else:
                if path.is_file():
                    self._file(path)
                return

    def extend(self, reads: set[Path], search: set[Path], directories: set[Path] | None = None) -> None:
        """Repeat the build after subscribing to any newly discovered external inputs."""
        new = {
            p
            for p in reads - self.paths
            if p.parent not in self.trees
            and p not in self.trees
            and not p.is_relative_to(self.work)
            and p not in self.work.parents
            and not p.is_relative_to("/dev")
            and not p.is_relative_to("/proc")
        }
        roots = {p for p in search - self.search if p not in self.trees and not p.is_relative_to(self.work)}
        listings = {
            p
            for p in (directories or set()) - self.listings
            if p not in self.trees and not p.is_relative_to(self.work) and p not in self.work.parents
        }
        if new or roots or listings:
            self.listings.update(listings)
            self.paths.update(new)
            self.search.update(roots)
            self.generation += 1
            if self.fd >= 0:
                self._listen()

    def _tree(self, folder: Path) -> None:
        if folder in self.trees:
            return
        try:
            children = os.scandir(folder)
        except (PermissionError, FileNotFoundError, NotADirectoryError):
            return
        self.trees.add(folder)
        if self.fd < 0:
            self.contents[folder] = b"directory"
        with children as entries:
            self._watch(folder)
            for entry in entries:
                if entry.name in _SKIP:
                    continue
                if entry.is_symlink():
                    path = Path(entry.path)
                    self._path(path)
                    if path.is_dir():
                        self._tree(path.resolve())
                elif entry.is_dir(follow_symlinks=False):
                    path = Path(entry.path)
                    if not self._ignore(path):
                        self._tree(path)
                elif entry.is_file(follow_symlinks=False):
                    if self.fd < 0 or entry.stat(follow_symlinks=False).st_nlink > 1:
                        path = Path(entry.path)
                        if not self._ignore(path):
                            self._file(path)

    def _scan(self) -> None:
        self.dirs.clear()
        self.files.clear()
        self.names.clear()
        self.trees.clear()
        self.contents = {}
        self._tree(self.root)
        # Explicit projects take precedence over output-directory exclusions.
        # For example, the full-size park lives under target/full/.
        if self.project.is_dir():
            self._tree(self.project.resolve())
        # Include namespace packages, optional imports, editable installs and
        # replacement tools. The first sys.path entry is the CLI's bin folder.
        for path in self.search:
            self._path(path)
            if path.is_dir():
                self._tree(path.resolve())
        for path in tuple(self.host):
            if path.is_dir():
                self._tree(path.resolve())
        for listing in self.listings:
            self._path(listing)
            if listing.is_dir() and (folder := listing.resolve()) not in self.trees:
                self._watch(folder)
                self.trees.add(folder)
                if self.fd < 0:
                    for entry in folder.iterdir():
                        self._path(entry)
        for file in [*self.paths, *self.host]:
            self._path(file.absolute())
        for name in ("node", "npm", "cargo", "rustc", "make"):
            if tool := shutil.which(name):
                self._path(Path(tool).absolute())

    def _loaded(self, path: Path) -> bool:
        if path.parent in self.startup and (path.name in self.custom or path.suffix == ".pth"):
            return True
        return path in self.host or any(p in self.host for p in path.parents) or path in self.parents

    def poll(self) -> int:
        """Drain writes. Any lost event invalidates the whole observation."""
        if self.fd < 0:
            before = self.contents
            try:
                self._scan()
            except OSError:
                # A directory may have disappeared during the walk.
                self.contents = {}
            if before != self.contents:
                self.generation += 1
                if any(before.get(p) != self.contents.get(p) for p in self.direct):
                    self.request += 1
                if before:
                    self.restart |= any(
                        self._loaded(p)
                        for p in before.keys() | self.contents.keys()
                        if before.get(p) != self.contents.get(p)
                    )
            return self.generation
        if self._events(self.fd, self.dirs, self.files):
            self._listen()
        return self.generation

    def _events(self, fd: int, dirs: dict[int, Path], files: dict[int, Path]) -> bool:
        rescan = False
        with suppress(BlockingIOError):
            while data := os.read(fd, 65536):
                at = 0
                while at < len(data):
                    wd, mask, _, size = _EVENT.unpack_from(data, at)
                    at += _EVENT.size
                    name = os.fsdecode(data[at : at + size].rstrip(b"\0"))
                    at += size
                    if mask & _OVERFLOW:
                        self.restart = True
                        self.generation += 1
                        rescan = True
                        continue
                    if wd in files:
                        self.generation += 1
                        self.request += int(files[wd] in self.direct)
                        self.restart |= self._loaded(files[wd])
                        continue
                    folder = dirs[wd]
                    path = folder / name
                    if (
                        fd == self.fd
                        and folder not in self.trees
                        and name
                        and name not in self.names.get(folder, set())
                    ):
                        continue
                    if self._ignore(path) and path not in self.host and path not in self.parents:
                        continue
                    self.generation += 1
                    self.request += int(path in self.direct)
                    self.restart |= self._loaded(path)
                    rescan |= bool(mask & (_ISDIR | _DELETE_SELF | _MOVE_SELF)) or path.is_symlink()
                    if mask & (_MOVED_TO | _CREATE | _ATTRIB) and path.is_file():
                        try:
                            self._file(path)
                        except OSError:
                            rescan = True
        return rescan
