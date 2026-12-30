"""The cheap paths through lox do not need the rule builder."""

from __future__ import annotations

import os
import sys

# One description, two examples (after init), then a next command.
COMMANDS = {
    "init": ("Write a small working project in an empty folder", "init", "init mill", "check ."),
    "describe": ("Read the schema", "describe .", "describe . > schema.md", "find ."),
    "find": ("Find rules by fields or words", "find . Bin.level", "find . --words full", "check ."),
    "said": ("Read a rule declaration and its settings", "said . bin.fill", "said . rules/bin_fill.py", "try ."),
    "check": ("Check the schema and Python examples", "check .", "check . bin.fill", "try ."),
    "try": (
        "Compile and test examples, optionally on a map",
        "try .",
        "try rules/bin_fill.py --map map.json",
        "judge . --map map.json",
    ),
    "watch": (
        "Rebuild one rule on save",
        "watch rules/bin_fill.py --map map.json",
        "watch rules/bin_fill.py --map map.json --once",
        "try .",
    ),
    "fuzz": ("Search small maps for contradictions", "fuzz .", "fuzz rules/bin_fill.py --seed 17", "try ."),
    "profile": (
        "Time one rule and locate repeated questions",
        "profile rules/bin_fill.py --map map.json",
        "profile rules/bin_fill.py --map map.json --against clean --json",
        "try .",
    ),
    "judge": (
        "Run rules on a map",
        "judge . --map map.json",
        "judge . --map map.json --keep run.lox",
        "explain bin.fill/B --map map.json",
    ),
    "explain": (
        "Trace one comparison key",
        "explain bin.fill/B --map map.json",
        "explain bin.fill/B --map map.json --html key.html",
        "try .",
    ),
    "report": (
        "Write an offline inspection page",
        "report --map map.json",
        "report --map map.json --out mill.html",
        "explain bin.fill/B --map map.json",
    ),
    "replay": (
        "Compare a kept run with fresh answers",
        "replay run.lox",
        "replay run.lox --jobs auto",
        "report run.lox",
    ),
    "compile": (
        "Build modules and schema for another host",
        "compile .",
        "compile rules/bin_fill.py -o built/bin.wasm",
        "try .",
    ),
    "types": ("Print TypeScript row types", "types .", "types . > kinds.ts", "check ."),
    "layout": ("Print the compiled schema", "layout .", "layout . > layout.json", "compile ."),
    "schema-change": (
        "Check a proposed schema against existing rules and data",
        "schema-change . schema.toml",
        "schema-change schema.toml . --json",
        "check .",
    ),
    "upgrade": ("Preview edits to older rule examples", "upgrade .", "upgrade . --write", "check ."),
    "completion": (
        "Print a shell script without editing any files",
        "completion bash --text",
        "completion fish --text",
        "help",
    ),
}
_GROUPS = {
    "Start": "init describe find said",
    "Write": "check try watch fuzz profile",
    "Inspect": "judge explain report replay",
    "Build": "compile types layout schema-change upgrade",
    "Shell": "completion",
}


def main() -> int:
    """Run the console entry point."""
    try:
        return _main(sys.argv[1:])
    except BrokenPipeError:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), 1)
        return 1
    except KeyboardInterrupt:
        return 130


def _main(argv: list[str]) -> int:
    reason = "terminal" if sys.stdout.isatty() else "default"
    mode = "legacy"
    args = argv
    if args == ["help"] or (not args and (mode != "legacy" or sys.stdout.isatty())):
        groups = "\n".join(f"  {group:<8} {names}" for group, names in _GROUPS.items())
        help_text = (
            "Run map checks with lox COMMAND [OPTIONS].\n"
            "Empty folder? lox init   Then lox check .   Then lox judge . --map map.json\n"
            "Use trusted sources. Builds import rules and may edit them.\n\n"
            f"{groups}\n\n"
            "lox help COMMAND for examples, exits and next steps."
        )
        return help_for("lox", mode, reason, help_text)
    if args in (["--version"], ["-V"]):
        from importlib.metadata import version

        print("lox", version("loxodrome"))
        return 0
    from .rules.command import run

    return run(args, mode, reason)


def help_for(command: str, mode: str, reason: str, body: str) -> int:
    """Tell the reader which output format this invocation selected."""
    mode = "text"
    if command in ("said", "layout"):
        mode, reason = "raw JSON", "declaration"
    print(f"Output: {mode} ({reason})", body, sep="\n")
    return 0
