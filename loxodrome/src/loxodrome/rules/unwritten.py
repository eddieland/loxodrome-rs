"""Ask judge's own loader, type checker and compiler about Python rules, and leave the rule files alone."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import contextmanager, suppress
from difflib import SequenceMatcher
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import build, folder
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.files import Files
from loxodrome.rules.load import Use, declared_id, project, python_folder, schema_at
from loxodrome.rules.run import Map


class Unwritten:
    """Judge lets Ruff rewrite rule files before it loads them. Keep the new texts here instead."""

    def __init__(self, private: Path) -> None:
        self.private = private
        self.project = Path.cwd()
        #: What Ruff would write, only for the files that it would change.
        self.texts: dict[Path, bytes] = {}

    def checked(self, use: Path, names: list[str]) -> folder.Folder:
        """Build all rules as judge does, or those with these ids or paths. Only rules that pass are left.

        Their modules are where judge looks for them, if that place can be written.
        """
        files = Files(use).rules(".py", empty=True)
        python_folder(use)
        # Without a rule nothing else asks the engine whether it can open the schema.
        Map(schema_at(use)).close()
        if names:
            # An id that no source spells out can be in any file.
            known = {file: {str(file), declared_id(file)} for file in files}
            if set(names) <= set().union(*known.values()):
                files = [file for file in files if known[file] & set(names)]
        settle()
        work = self.project / "target/try" / use
        with suppress(OSError):
            work.mkdir(parents=True, exist_ok=True)
        if not os.access(work, os.W_OK):
            work = self.private
        batch = folder.Folder(use, files, self.validate, self.load)
        for file in files:
            if file not in batch.errors:
                try:
                    batch.compile(file, work / file.stem, work / f"{file.stem}.wasm", False)
                except (ValueError, SchemaError) as error:
                    batch.errors[file] = str(error)
        batch.rules = {file: batch.rules[file] for file in files if file not in batch.errors}
        return batch

    def validate(self, files: list[Path]) -> int:
        """Judge type checks a file as saved, and the next time as Ruff left it. Both must pass."""
        ruff = _Ruff()
        if status := build._validate(files, ruff):
            return status
        changed = {file: text for file, text in ruff.texts.items() if text != file.read_bytes()}
        if not changed:
            return 0
        self.texts.update(changed)
        return build._validate(files, lambda ruff, _: subprocess.CompletedProcess(ruff, 0, "", ""), changed)

    def load(self, use: Path, errors: dict[Path, str]) -> Use:
        """Load, and later compile, what judge would: a rule can need Ruff's fixes for it."""
        if self.texts:
            # Keep the whole path, so that `..` leads to the same neighbours as in the project.
            rules = self.project / use / "rules"
            texts = {self.project / file: text for file, text in self.texts.items()}
            self.copied(rules).mkdir(parents=True)
            for at in (rules, *rules.parents):
                for item in at.iterdir() if os.access(at, os.R_OK) else ():
                    copy = self.copied(item)
                    if item in texts:
                        copy.write_bytes(texts[item])
                    elif (
                        (at == rules or item == rules.with_name("kinds.py"))
                        and os.access(item, os.R_OK)
                        and item.is_file()
                    ):
                        # The loader wants these below the folder that it runs in.
                        shutil.copy2(item, copy)
                    elif not copy.exists():
                        copy.symlink_to(item)
            os.chdir(self.copied(self.project))
            with project():
                return Use.collect(use, errors)
        return Use.collect(use, errors)

    def copied(self, path: Path) -> Path:
        """Where the private copy has this path of the project or beside it."""
        return self.private / "copy" / path.relative_to(path.anchor)

    def named(self, text: str) -> str:
        """Name the project's file and the author's line, not the private ones."""
        text = text.replace(str(self.copied(self.project)), str(self.project))
        for file, new in self.texts.items():
            if f"{file}:" in text:
                both = [
                    [line.strip() for line in code.splitlines()]
                    for code in (new, Path(self.project, file).read_bytes())
                ]
                # A line that Ruff wrote itself stands for about the same place in the old lines.
                lines = [
                    max(first, min(first + at - start, last - 1)) + 1
                    for _, start, end, first, last in SequenceMatcher(None, *both, autojunk=False).get_opcodes()
                    for at in range(start, end)
                ] or [1]
                text = re.sub(
                    rf"({re.escape(str(file))}:)(\d+)",
                    lambda found, lines=lines: f"{found[1]}{lines[min(int(found[2]), len(lines)) - 1]}",
                    text,
                )
        return text


class _Ruff:
    """Take the place of Ruff's command and pipe the files through it."""

    def __init__(self) -> None:
        self.texts: dict[Path, bytes] = {}

    def __call__(self, ruff: list[str], files: list[Path]) -> subprocess.CompletedProcess[str]:
        # Ask about all files at once. Only those that would change need a run of their own.
        fixes = "--fix" in ruff
        ask = [word for word in ruff if word not in ("--fix", "--output-format", "concise")]
        asked = build._rewrite([*ask, *([] if fixes else ["--check"]), "--no-cache", "--output-format", "json"], files)
        if asked.returncode and not asked.stdout.strip():
            return asked
        named = {one["filename"] for one in json.loads(asked.stdout or "[]")}
        # Should Ruff spell a path in another way, try them all.
        every = not named <= {os.path.abspath(file) for file in files}
        status, said = 0, ""
        for file in files:
            if every or file in self.texts or os.path.abspath(file) in named:
                text = self.texts[file] if file in self.texts else file.read_bytes()
                one = subprocess.run(
                    [*ruff, "--no-cache", "--stdin-filename", file, "-"], input=text, capture_output=True
                )
                status, said = max(status, one.returncode), said + one.stderr.decode()
                self.texts[file] = one.stdout
        # With a file the linter reports on stdout. Here that holds the new text.
        return subprocess.CompletedProcess(ruff, status, said if fixes else "", "" if fixes else said)


@contextmanager
def unwritten() -> Generator[Unwritten]:
    """Stay in the private copy, if there is one, until the examples have run."""
    path = sys.path.copy()
    with TemporaryDirectory(prefix="lox_check_") as private:
        one = Unwritten(Path(private).resolve())
        try:
            yield one
        except SchemaError as wrong:
            raise SchemaError(one.named(str(wrong))) from wrong
        finally:
            os.chdir(one.project)
            sys.path[:] = path
    if one.texts:
        print(
            f"lox judge will let Ruff rewrite {', '.join(map(str, sorted(one.texts)))}"
            " to format and apply lint fixes, including removing unused imports.",
            file=sys.stderr,
        )


def settle() -> None:
    """Wait for the current second to end if a source was saved in it.

    mypy takes a source with the same size and the same whole second for unchanged. Once the second
    is over, a later save has another time. This looks wherever imports can begin.
    """
    now = int(time.time())
    for top, folders, files in os.walk("."):
        folders[:] = [name for name in folders if name.isidentifier() and name not in ("target", "node_modules")]
        for name in files:
            if name.endswith((".py", ".pyi")):
                with suppress(OSError):
                    if int(os.stat(os.path.join(top, name)).st_mtime) == now:
                        time.sleep(max(0, now + 1 - time.time()))
                        return
