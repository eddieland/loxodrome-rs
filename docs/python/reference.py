"""Read the Python wrappers, native signatures and command help without a wheel."""

import os
import re
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from textwrap import indent
from types import ModuleType
from unittest.mock import patch

from sphinx.application import Sphinx


def load_stubs(src: Path) -> None:
    """Resolve both native imports before Python can load a local binary."""
    sys.path.insert(0, str(src))
    for name, path in (("loxodrome._loxodrome_rs", "_loxodrome_rs.pyi"), ("loxodrome.rules.core", "rules/core.pyi")):
        stub = ModuleType(name)
        sys.modules[name] = stub
        file = src / "loxodrome" / path
        exec(compile("from __future__ import annotations\n" + file.read_text(), str(file), "exec"), vars(stub))
    # __init__ converts this constant to float at import. Never publish a dummy value.
    vars(sys.modules["loxodrome._loxodrome_rs"])["EARTH_RADIUS_METERS"] = float("nan")


def commands(app: Sphinx, name: str, source: list[str]) -> None:
    """Use the real parser, stopping before it reads arguments or dispatches a command."""
    if name != "commands":
        return
    from loxodrome.rules import command

    def help_text(*args: str) -> str:
        out = StringIO()
        with patch.object(sys, "argv", ["lox", *args, "--help"]), redirect_stdout(out):
            try:
                command.main()
            except SystemExit as status:
                if status.code:
                    raise
        return out.getvalue()

    with patch.dict(os.environ, COLUMNS="80"):
        root = help_text()
        # argparse prints the complete set of subcommands in braces in the usage line.
        choices = re.search(r"{([\w,-]+)}", root)
        if choices is None:
            raise ValueError("Could not find subcommands in lox --help")
        subcommands = choices[1].split(",")
        source[0] += "\n" + " · ".join(f"`{sub} <lox {sub}_>`_" for sub in subcommands) + "\n"
        source[0] += "\n.. code-block:: text\n\n" + indent(root, "    ")
        for sub in subcommands:
            title = f"lox {sub}"
            source[0] += f"\n{title}\n{'-' * len(title)}\n\n.. code-block:: text\n\n" + indent(help_text(sub), "    ")
