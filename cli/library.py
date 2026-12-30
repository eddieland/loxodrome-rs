"""Print cli/src/find/library.json: what `lox find` says about the Python library.

`lox-rs` has no Python to ask. A test in tests/test_rust_command.py compares.
"""

import json
from typing import Any

from loxodrome.rules.find import measurements


class _Names(dict[str, Any]):
    """Answer each lookup with the name that was asked for."""

    def get(self, key: str, default: Any = None) -> Any:
        return {key} if self else key


def table() -> str:
    """Give the table as the text of the file."""
    # The groups decide on two sentences. Rust adds those itself.
    words = [
        dict(
            spelling=word.rule,
            name=word.name,
            signature=word.signature,
            about=word.about.removesuffix(" Use a .").removesuffix(" Skip reverse links."),
            unit=word.unit,
            types=word.kinds,
        )
        for word in measurements._core(_Names({"": ""}), _Names())
    ]
    data = dict(aliases=measurements._ALIASES, subjects=measurements._SUBJECTS, words=words)
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    print(table(), end="")
