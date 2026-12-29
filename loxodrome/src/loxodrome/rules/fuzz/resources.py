"""Supply files read by a declaration without linking a writable checkout into the build."""

from __future__ import annotations

import os
import shutil
import stat
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from loxodrome.rules.errors import SchemaError


class _Files:
    def __init__(self, origin: Path) -> None:
        self.root = Path.cwd()
        self.origin = origin
        self.listdir = os.listdir
        self.check = os.access
        self.stat = os.stat
        self.lstat = os.lstat
        self.readlink = os.readlink
        self.realpath = os.path.realpath
        self.problem = ""
        self.busy = False

    def source(self, name: Any) -> Path | None:
        if self.busy or not isinstance(name, (str, bytes, Path)):
            return None
        path = Path(os.fsdecode(name)).absolute()
        if path.is_relative_to(self.root):
            relative = path.relative_to(self.root)
            if Path(os.path.abspath(path)).is_relative_to(self.root):
                return self.origin / relative
        elif path != self.root.parent and path.is_relative_to(self.root.parent):
            # resolve(), abspath() and .parent can remove the ".." before
            # we ever see the name. Never mistake private outputs for data.
            if sys.pycache_prefix and path.is_relative_to(sys.pycache_prefix):
                return None
            relative = Path("..") / path.relative_to(self.root.parent)
        else:
            return None
        if not self.problem:
            self.problem = f"{relative} leaves the private build. Use an absolute path or a file in the project."
        raise SchemaError(self.problem)

    def resolve(self, filename: Any, *args: Any, **kwargs: Any) -> Any:
        # Check the entire name before realpath starts walking components.
        self.source(filename)
        return self.realpath(filename, *args, **kwargs)

    def probe(self, path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        # exists() and is_file() may decide the example before any open.
        try:
            return self.stat(path, *args, **kwargs)
        except FileNotFoundError:
            source = self.source(path)
            if source is None or kwargs.get("dir_fd") is not None:
                raise
            return self.stat(source, *args, **kwargs)

    def link(self, path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        # The source copy has already followed file links. Path.resolve()
        # must still see the original location of an imported helper.
        source = self.source(path)
        if source is not None and kwargs.get("dir_fd") is None:
            try:
                return self.lstat(source, *args, **kwargs)
            except FileNotFoundError:
                pass
        return self.lstat(path, *args, **kwargs)

    def target(self, path: Any, *args: Any, **kwargs: Any) -> Any:
        source = self.source(path)
        if source is not None and kwargs.get("dir_fd") is None:
            path = os.fsencode(source) if isinstance(path, bytes) else source
        return self.readlink(path, *args, **kwargs)

    def listing(self, operation: Callable[..., Any]) -> Callable[..., Any]:
        # A directory can contain a draft moved there only in the private
        # build. Complete the copy one level at a time so a glob sees both
        # those entries and any resources that have not been opened yet.
        def read(path: Any = ".") -> Any:
            dest = "." if path is None else path
            source = self.source(dest)
            if source is not None:
                try:
                    entries = self.listdir(source)
                except FileNotFoundError:
                    pass
                else:
                    folder = Path(os.fsdecode(dest))
                    self.supply(str(folder))
                    for entry in entries:
                        self.supply(str(folder / entry))
            return operation(path)

        return read

    def access(self, path: Any, *args: Any, **kwargs: Any) -> bool:
        # A copy in the temporary directory has different permissions.
        source = self.source(path)
        if source is not None and kwargs.get("dir_fd") is None:
            try:
                self.stat(source)
            except FileNotFoundError:
                pass
            else:
                return self.check(source, *args, **kwargs)
        return self.check(path, *args, **kwargs)

    def supply(self, name: str | bytes) -> None:
        source = self.source(name)
        if source is None:
            return
        self.busy = True
        try:
            try:
                self.stat(name)
                return
            except FileNotFoundError:
                pass
            try:
                info = self.stat(source)
            except FileNotFoundError:
                return  # A genuinely missing optional file.
            dest = Path(os.fsdecode(name))
            if stat.S_ISDIR(info.st_mode):
                dest.mkdir(parents=True, exist_ok=True)
                return
            if not stat.S_ISREG(info.st_mode):
                raise OSError("expected a regular file")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        except OSError as error:
            self.problem = f"cannot stage {source}: {error}"
            raise SchemaError(self.problem) from error
        finally:
            self.busy = False


# CPython reports open, io.open (Path and importlib.resources), and os.open
# before the system call. Install one hook, active only during declaration.
_active: _Files | None = None


def _opened(event: str, args: tuple[Any, ...]) -> None:
    if _active is not None and event == "open" and isinstance(args[0], (str, bytes)):
        if args[2] & os.O_ACCMODE != os.O_WRONLY:
            _active.supply(args[0])


sys.addaudithook(_opened)


@contextmanager
def resources(origin: Path) -> Iterator[None]:
    """Make a missing resource available on its first read, or reject the whole build."""
    global _active
    files = _Files(origin)
    _active = files
    access, listdir, scandir = os.access, os.listdir, os.scandir
    os.access, os.listdir, os.scandir = files.access, files.listing(listdir), files.listing(scandir)
    os.path.realpath = files.resolve
    os.stat, os.lstat, os.readlink = files.probe, files.link, files.target
    try:
        yield
    finally:
        os.path.realpath = files.realpath
        os.stat, os.lstat, os.readlink = files.stat, files.lstat, files.readlink
        os.access, os.listdir, os.scandir = access, listdir, scandir
        _active = None
        # A helper can catch even a failed copy and return a default.
        if files.problem:
            raise SchemaError(files.problem)
