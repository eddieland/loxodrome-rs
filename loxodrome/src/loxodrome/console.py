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
    "check": ("Check the schema, and compile and test Python rules", "check .", "check . bin.fill", "try ."),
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
    argv = sys.argv[1:]
    flags = argv[: argv.index("--")] if "--" in argv else argv
    mode, reason = _format(flags)
    args = argv if mode == "legacy" else [a for a in flags if a not in ("--json", "--text")] + argv[len(flags) :]
    try:
        return _main(args, mode, reason)
    except BrokenPipeError:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), 1)
        return 1
    except (Exception, KeyboardInterrupt, SystemExit) as exc:
        # The last boundary also covers failures while formatting the result.
        if mode != "json":
            if isinstance(exc, KeyboardInterrupt):
                return 130
            raise
        from .output import emit, problem

        status = 130 if isinstance(exc, KeyboardInterrupt) else 1
        if isinstance(exc, SystemExit) and isinstance(exc.code, int):
            status = exc.code
        name = next((arg for arg in args if arg in COMMANDS), "lox")
        message = "Interrupted." if status == 130 else f"{type(exc).__name__}: {exc}"
        code = None
        if name == "check":
            from .rules import core

            code = core.diagnostic("Interrupted" if status == 130 else "Internal")
        suffix = f" [{code}]" if code else ""
        print(f"lox: {message}{suffix}", file=sys.stderr)
        emit(name, status, {}, issues=[problem(message, "Retry or report this error with lox --version.", code=code)])
        return status


# These commands already had a local --json. Keep the original serializers,
# whitespace, failures and streaming behaviour for callers of that spelling.
_LOCAL_JSON = {"schema-change", "try", "judge", "watch", "explain", "profile", "find", "fuzz"}


# These streams are commonly redirected to files or sourced by a shell.
_FILE_OUTPUT = {"completion", "describe", "layout", "said", "schema-change", "types", "upgrade"}


def _format(flags: list[str]) -> tuple[str, str]:
    if not flags and not sys.stdout.isatty():
        return "legacy", "default"
    formats = [word for word in flags if word in ("--text", "--json")]
    paging = any(word.partition("=")[0] in ("--limit", "--offset", "--full") for word in flags)
    if formats:
        if flags[0] in _LOCAL_JSON and not paging and "--text" not in formats:
            return "legacy", "local --json"
        return formats[-1][2:], formats[-1]
    if paging:
        return "json", "paging"
    setting = os.getenv("LOX_OUTPUT")
    if setting in ("json", "text"):
        return setting, "LOX_OUTPUT=" + setting
    if sys.stdout.isatty():
        return "legacy", "terminal"
    if flags[0] in _FILE_OUTPUT or (flags[0] == "judge" and "--record-passes" in flags):
        return "legacy", "file output"
    for key in ("OPENCODE", "CLAUDECODE", "GEMINI_CLI"):
        if os.getenv(key) == "1":
            return "json", key + "=1"
    if os.getenv("CODEX_THREAD_ID"):
        return "json", "CODEX_THREAD_ID"
    return "legacy", "default"


def _main(args: list[str], mode: str, reason: str) -> int:
    if mode != "legacy" and args and args[0] in ("-h", "--h", "--he", "--hel", "--help"):
        args[0] = "help"
    if args == ["help"] or (not args and (mode != "legacy" or sys.stdout.isatty())):
        groups = "\n".join(f"  {group:<8} {names}" for group, names in _GROUPS.items())
        help_text = (
            "Run map checks with lox COMMAND [OPTIONS].\n"
            "Empty folder? lox init   Then lox check .   Then lox judge . --map map.json\n"
            "Use trusted sources. Builds import rules and may edit them.\n\n"
            f"{groups}\n\n"
            "lox help COMMAND for examples and exits. lox help CODE for a diagnostic.\n"
            "Override with --text, --json or LOX_OUTPUT."
        )
        return help_for("lox", mode, reason, help_text)
    if len(args) == 2 and args[0] == "help" and args[1] not in COMMANDS:
        from .rules import core

        if entry := core.code_help(args[1]):
            if mode == "json":
                return help_for("help", mode, reason, entry)
            print(entry)
            return 0
    if args in (["--version"], ["-V"]):
        from .output import emit, version

        if mode == "json":
            emit("version", 0, {})
        else:
            print("lox", version())
        return 0
    from .rules.command import run

    return run(args, mode, reason)


def help_for(command: str, mode: str, reason: str, body: str) -> int:
    """State the decision even when help itself is machine readable."""
    if mode == "legacy":
        if command in ("said", "layout") or reason == "local --json":
            mode, reason = "raw JSON", "0.1.0"
        else:
            mode = "text"
    line = f"Output: {mode} ({reason})"
    if mode == "json":
        from .output import emit

        emit(command, 0, {"output": line, "help": body})
    else:
        print(line, body, sep="\n")
    return 0
