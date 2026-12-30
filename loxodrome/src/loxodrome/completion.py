"""Shell adapters. Only literal source text, schemas and saved data are read on Tab."""

from __future__ import annotations

import os
import sys
import zlib

if __name__ != "__main__":
    import argparse
    from pathlib import Path

SHELLS = {
    "bash": r"""# Load in this shell with: source <(lox completion bash --text)
_lox() {
    # Only profile suggestions are file names. Bash adds / to directory matches.
    if [[ ${COMP_WORDS[COMP_CWORD-1]} == --profile ]]; then
        compopt -o filenames 2>/dev/null || :
    fi
    if type mapfile >/dev/null 2>&1; then
        mapfile -t COMPREPLY < <(RUNNER "$COMP_CWORD" "${COMP_WORDS[@]:1}")
        return
    fi
    local candidate
    COMPREPLY=()
    while IFS= read -r candidate; do
        printf -v candidate '%q' "$candidate"
        COMPREPLY+=("$candidate")
    done < <(RUNNER "$COMP_CWORD" "${COMP_WORDS[@]:1}")
}
complete -o default -F _lox lox
""",
    "zsh": r"""# After compinit: source <(lox completion zsh --text)
_lox() {
    local -a hits
    hits=("${(@f)$(RUNNER "$((CURRENT-1))" "${words[@]:1}")}")
    if [[ -n "$hits[1]" ]]; then
        compadd -- "${hits[@]}"
    else
        _files
    fi
}
compdef _lox lox
""",
    "fish": r"""# Load in this shell with: lox completion fish --text | source
function __lox
    set -l before (commandline -opc)
    set -l current (commandline -ct)
    RUNNER (count $before) $before[2..-1] "$current"
end
complete -c lox -a '(__lox)'
""",
}


def script(shell: str, commands: dict[str, argparse.ArgumentParser]) -> str:
    """Freeze option names and arities at generation time so Tab skips the parser."""
    import shlex

    # A trailing '=' marks options that consume another word.
    records = []
    for name, parser in commands.items():
        flags = [
            option + ("=" if action.nargs != 0 else "")
            for action in parser._actions
            if action.help != argparse.SUPPRESS
            for option in action.option_strings
        ]
        records.append(" ".join([name, *flags]))
    # This exact interpreter, in isolation. Ignore PYTHONPATH, startup hooks
    # and the working directory. Do not even import loxodrome to collect ids.
    runner = shlex.join([sys.executable, "-ISB", os.path.abspath(__file__), "|".join(records)])
    return SHELLS[shell].replace("RUNNER", runner)


def complete(args: list[str]) -> None:
    """Return one literal candidate per line. Never evaluate a shell word."""
    if len(args) < 2:
        return
    try:
        spec = dict(record.partition(" ")[::2] for record in args[0].split("|"))
        i = int(args[1]) - 1
        words = args[2:]
        prefix = words[i] if i < len(words) else ""
        before = [w for w in words[:i] if w not in ("--json", "--text")]
        if not before:
            values = ["--json", "--text", "--version", "--help"] if prefix.startswith("-") else [*spec, "help"]
        elif before == ["help"]:
            values = list(spec)
        else:
            options = {k.rstrip("="): k.endswith("=") for k in spec.get(before[0], "").split()}
            values = list(options) if prefix.startswith("-") else _values(before, words, options)
        # Bash splits a find filter at ':' and replaces only the suffix.
        fixed = ""
        if before[:1] == ["find"]:
            if before[-1] == ":" and len(before) >= 2:
                fixed = before[-2] + ":"
            elif prefix == ":":
                fixed, prefix = before[-1] + ":", ""
        for value in sorted(set(values)):
            if value.startswith(fixed + prefix) and value.isprintable():
                print(value[len(fixed) :])
    except (zlib.error, ValueError, OSError, IndexError, KeyError, TypeError, RecursionError, AttributeError):
        return


def _values(before: list[str], words: list[str], options: dict[str, bool]) -> list[str]:
    command, *args = before
    last = before[-1]
    if command == "completion":
        return list(SHELLS)
    positional = []
    skip = False
    for word in args:
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = options.get(word, False)
        else:
            positional.append(word)
    if skip and last not in ("--any", "--only", "--without", "--profile", "--words"):
        if last == "--against" and command == "profile":
            return ["clean"]
        return {"--jobs": ["auto"], "--to": ["louvre"]}.get(last, [])
    folder = positional[0] if positional and os.path.isdir(positional[0]) else "."
    directory = os.path.abspath(folder)
    if command in ("check", "said") and positional:
        return _ids(directory)
    if last != "--profile" and command not in ("find", "explain"):
        return []

    from pathlib import Path

    root = Path(directory)
    if last == "--profile":
        dirs = [root, root / "profiles", root / "data", root.parent / "data", Path.cwd()]
        return [
            os.path.relpath(p)
            for d in dirs
            for p in d.glob("*.toml")
            if p.name not in ("schema.toml", "budgets.toml", "pyproject.toml", "Cargo.toml", "rust-toolchain.toml")
        ]
    if command == "find" and positional:
        import json

        from loxodrome import _loxodrome_rs

        schema = json.loads(_loxodrome_rs.rules.print_schema("layout", str(root / "schema.toml")))
        terms = ["angle", "angle:turn_deg", "angle:direction_deg"]
        measurements = []
        line = False
        for kind in schema["kinds"]:
            name = kind["class"]
            terms.append(name)
            for field in kind["properties"]:
                key = f"{name}.{field['name']}"
                terms.append(key)
                if field["link"]:
                    if field.get("required"):
                        terms.extend(["required:link", "required:" + key])
                elif field["type"] in ("point", "polygon", "line", "line_z", "line_maybe_z"):
                    line |= field["type"].startswith("line")
                    if not field["required"]:
                        measurements.extend(["is_drawn", "near_drawn"])
                        terms.append("search:near_drawn")
        if line:
            measurements.append("vertex_turn_deg")
            terms.extend(["angle:vertex_turn_deg", "angle:line_direction_deg"])
        units = schema["quantities"].get("Angle", {})
        overrides = {key.title().replace("_", "") for key in schema["measures"]}
        if (
            units.get("deg") == 1000
            and units.get("mdeg") == 1
            and overrides.isdisjoint({"Turns", "AngleBetween", "VertexTurnDeg", "TurnDeg"})
        ):
            measurements.append("angle_between")
            if line:
                measurements.append("turns")
        if last == "--words":
            return measurements
        return terms + measurements + ["measure:" + m for m in measurements if m != "near_drawn"]
    if command == "explain" and not positional:
        if "--report" in words:
            paths = [Path(words[words.index("--report") + 1])]
        else:
            paths = [Path(w) for w in words if w.endswith(".lox")]
            if not paths:
                paths = [*Path.cwd().glob("*.lox"), Path("run.json"), Path("report.json")]
        return [key for path in paths if path.is_file() for key in _keys(path)]
    return []


def _ids(root: str) -> list[str]:
    ids = []
    with os.scandir(os.path.join(root, "rules")) as entries:
        for entry in entries:
            if entry.name.endswith((".py", ".rs", ".ts")) and entry.is_file():
                with open(entry.path, "rb") as stream:
                    if name := _id(stream.read(65536)):
                        ids.append(name)
    return ids


def _id(source: bytes) -> str | None:
    # The usual spelling avoids loading the regex engine for a single Tab.
    declaration = source.partition(b"@rule(")[2].lstrip()
    name = declaration[1:].partition(b'"')[0] if declaration.startswith(b'"') else b""
    if name and name.replace(b".", b"").replace(b"-", b"").replace(b"_", b"").isalnum():
        return name.decode("ascii")
    import re

    pattern = re.compile(
        rb"""(?:@(?:\w+\.)?rule\s*\(\s*(?:id\s*=\s*)?|Rule::new\s*\(\s*|\bid\s*:\s*)["']([\w.-]+)["']"""
    )
    hit = pattern.search(source)
    return hit[1].decode() if hit else None


def _keys(path: Path) -> list[str]:
    # Read just the fixed report slot. Never instantiate an archived module.
    import json

    with path.open("rb") as stream:
        limit = 16 << 20
        if path.suffix == ".lox":
            from loxodrome import _loxodrome_rs

            header = stream.readline(65537).decode()
            length = _loxodrome_rs.rules.kept_length(header)
            parts = json.loads(header)["parts"]
            start = sum(p["bytes"] for p in parts[:5])
            end = start + parts[5]["bytes"]
            if end > min(limit, length):
                return []
            raw = zlib.decompressobj().decompress(stream.read(limit), end)[start:]
        else:
            raw = stream.read(limit)
        report = json.loads(raw)
    return [f["key"] for group in (report, report.get("tried", {})) for f in group.get("findings", [])]


if __name__ == "__main__":
    # For the native schema and archive readers only.
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    complete(sys.argv[1:])
