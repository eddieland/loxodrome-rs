"""Time to first output and a Tab over 300 literal ids. Run with each wheel's Python."""

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

lox = Path(sys.executable).with_name("lox")
env = dict(os.environ, PATH=f"{lox.parent}:{os.environ['PATH']}")
for variable in ("LOX_OUTPUT", "OPENCODE", "CLAUDECODE", "GEMINI_CLI", "CODEX_THREAD_ID"):
    env.pop(variable, None)


def measure(cwd: Path, name: str, argv: list[str], *, tab: bool = False) -> None:
    """Discard one warm-up and report eleven fresh processes."""
    times = []
    for _ in range(12):
        start = time.monotonic()
        with subprocess.Popen(argv, env=env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
            assert child.stdout
            line = child.stdout.readline()
            if tab:
                assert line.strip() == b"300", line
            times.append(1000 * (time.monotonic() - start))
            child.communicate()
            assert line and child.returncode == 0
    print(name, f"median {statistics.median(times[1:]):.1f} ms, max {max(times[1:]):.1f} ms")


def main() -> None:
    """Use the same schema and examples with both packages."""
    import re

    guide = Path(__file__).resolve().parents[1] / "skills/lox-write/references/bin.md"
    files = re.findall(r"`([^\n`]+)`\n\n```\w+\n(.*?)```", guide.read_text(), re.S)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "rules").mkdir()
        for name, body in files:
            (root / name).write_text(body)
        measure(root, "help", [str(lox), "--help"])
        measure(root, "check", [str(lox), "check", "."])
        if "--tab" not in sys.argv:
            return
        measure(root, "lox help", [str(lox), "help"])
        source = (root / "rules/bin_fill.py").read_text()
        for i in range(299):
            (root / f"rules/r{i}.py").write_text(source.replace("bin.fill", f"bin.r{i}"))
        script = subprocess.check_output([lox, "completion", "bash"], cwd=root, env=env)
        (root / "lox.bash").write_bytes(script)
        command = 'source lox.bash; COMP_WORDS=(lox check . bin.); COMP_CWORD=3; _lox; echo "${#COMPREPLY[@]}"'
        measure(root, "bash tab", ["bash", "--norc", "-c", command], tab=True)


if __name__ == "__main__":
    main()
