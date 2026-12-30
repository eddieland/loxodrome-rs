"""Import declarations in the author's tree, using the checked copy of the one rule."""

from __future__ import annotations

import os
import sys
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec, PathFinder, SourceFileLoader
from pathlib import Path
from typing import Any

from loxodrome.rules.load import Use, schema_at


class _Checked(MetaPathFinder):
    """Leave resolution, package initializers and resource paths to Python."""

    def __init__(self, source: Path, copy: Path) -> None:
        self.source, self.copy = source, copy

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        if fullname != self.source.stem and not fullname.endswith("." + self.source.stem):
            return None
        spec = PathFinder.find_spec(fullname, path)
        if spec and spec.origin == str(self.source):
            spec.loader = SourceFileLoader(fullname, str(self.copy))
            return spec
        return None


def project(origin: Path, folder: Path, file: Path) -> Use:
    """Let an arbitrary declaration see the same project that judge imports."""
    staged = Path.cwd()
    finder = _Checked(origin / file, staged / file)
    before = sys.path.copy()
    try:
        os.chdir(origin)
        sys.path.remove(str(staged))
        sys.path.insert(0, str(origin))
        # A helper may even count the generated files. Use the normal
        # guarded generator after validation, before importing the rule.
        schema_at(folder)

        def protect(event: str, args: tuple[Any, ...]) -> None:
            if event == "open" and isinstance(args[0], (str, bytes)) and args[2] & os.O_ACCMODE != os.O_RDONLY:
                path = Path(os.path.abspath(os.fsdecode(args[0])))
                if path.is_relative_to(origin) and not path.is_relative_to(staged.parent):
                    raise PermissionError(f"cannot write to {path} during watch")

        sys.addaudithook(protect)
        sys.meta_path.insert(0, finder)
        return Use(folder, file)
    finally:
        sys.path[:] = before
        os.chdir(staged)
