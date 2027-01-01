"""Real shell adapters and safe discovery from source and evidence."""

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LOX = Path(sys.executable).with_name("lox")


@pytest.fixture(autouse=True)
def clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", f"{LOX.parent}:{os.environ['PATH']}")


def invoke(args: str, code: int = 0, /, **env: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([LOX, *shlex.split(args)], capture_output=True, text=True, env={**os.environ, **env})
    assert result.returncode == code, (args, result.stdout, result.stderr)
    assert "Traceback" not in result.stderr and "\x1b" not in result.stdout
    return result


def test_fuzz_against_takes_an_external_program(capsys: pytest.CaptureFixture[str]) -> None:
    from loxodrome.completion import complete

    complete(["fuzz --against=", "4", "fuzz", ".", "--against", "cl"])
    assert capsys.readouterr().out == ""


def test_find_completes_layout_terms_without_guessing_measurements(capsys: pytest.CaptureFixture[str]) -> None:
    from loxodrome.completion import complete

    schema = Path(__file__).resolve().parents[1] / "example/playground/schema.toml"
    Path("schema.toml").write_text(
        schema.read_text().replace("required = true", "required = false")
        + '\n[quantity.Angle]\n[kind.Swing.length]\nholds = "Length"\nunit = "mm"\nabout = "Recorded."\n'
    )
    complete(["find --words=", "3", "find", ".", ""])
    assert set(capsys.readouterr().out.splitlines()) == {
        "Swing",
        "Swing.age_group",
        "Swing.geometry",
        "Swing.length",
        "Swing.seats",
        "angle",
        "search:near_drawn",
        "text:contains",
        "text:starts_with",
        "text:ends_with",
    }
    complete(["find --words=", "4", "find", ".", "--words", ""])
    assert capsys.readouterr().out == ""


def test_find_text_filters_from_layout(capsys: pytest.CaptureFixture[str]) -> None:
    from loxodrome.completion import complete

    for folder in ("notices", "survey"):
        shutil.copy(Path(__file__).parent / folder / "schema.toml", "schema.toml")
        complete(["find", "3", "find", ".", "text:"])
        expected = ["text:contains", "text:ends_with", "text:starts_with"] if folder == "notices" else []
        assert capsys.readouterr().out.splitlines() == expected


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_shell(shell: str) -> None:
    if not shutil.which(shell):
        pytest.skip(f"{shell} unavailable")
    page = Path(__file__).resolve().parents[1] / "skills/lox-write/references/bin.md"
    Path("rules").mkdir()
    for name, body in re.findall(r"`([^\n`]+)`\n\n```\w+\n(.*?)```", page.read_text(), re.S):
        Path(name).write_text(body)
    invoke("judge --map map.json --keep run.lox", 4)
    Path("profiles").mkdir()
    Path("profiles/winter.toml").touch()
    Path("rules/trap.py").write_text('open("touched","w").close()\n@rule("unsafe.name")\ninvalid source')
    Path("run.json").write_text('{"findings":[{"key":"other.key/2"}]}')
    for folder in ("survey", "park"):
        Path(folder).mkdir()
        shutil.copy(Path(__file__).parent / folder / "schema.toml", folder)
    script = invoke("completion " + shell).stdout
    Path("complete.rc").write_text(script)
    Path("sitecustomize.py").write_text('open("started","w").close()')
    startup = dict(os.environ, PYTHONPATH=str(Path.cwd()))
    for args, expected in [
        ("ju", "judge"),
        ("js", "json-schema"),
        ("judge --ma", "--map"),
        ("check . uns", "unsafe.name"),
        ("said . bin", "bin.fill"),
        ("profile rules/bin_fill.py --ag", "--against"),
        ("profile rules/bin_fill.py --against cl", "clean"),
        ("profile rules/bin_fill.py --js", "--json"),
        ("find . Bin.l", "Bin.level"),
        ("find survey search:near_d", "search:near_drawn"),
        ("find park ang", "angle"),
        ("find park text:st", "text:starts_with"),
        ("find park required:W", "required:Walk.kerb"),
        ("find park required:l", "required:link"),
        ("find . Bi", "Bin"),
        ("judge . --profile prof", "profiles/winter.toml"),
        ("explain --report run.lox bin.", "bin.fill/B"),
        ("explain --report run.json ot", "other.key/2"),
    ]:
        if shell == "fish":
            cmd = ["fish", "--no-config", "-c", f"source complete.rc; complete -C 'lox {args}'"]
        elif shell == "zsh":
            cmd = [
                "zsh",
                "-f",
                "-c",
                f"""autoload -Uz compinit; compinit -d .zcompdump; source complete.rc
words=(lox {args}); CURRENT=$#words; compadd() {{ print -l -- "$@" }}; _lox""",
            ]
        else:
            cmd = [
                "bash",
                "--norc",
                "-c",
                f"""source complete.rc; COMP_WORDS=(lox {args})
COMP_CWORD={len(args.split())}; _lox; printf '%s\\n' "${{COMPREPLY[@]}}" """,
            ]
        got = subprocess.check_output(cmd, env=startup, text=True)
        assert expected in got.splitlines(), (args, got)
    if shell == "fish":
        got = subprocess.check_output(
            ["fish", "--no-config", "-c", "source complete.rc; complete -C 'lox judge --map map.j'"], text=True
        )
        assert "map.json" in got.splitlines()
    assert not Path("touched").exists() and not Path("started").exists()


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_file_tab(shell: str) -> None:
    """Press Tab with the real line editor, including native file fallback."""
    import pty
    import select
    import time

    if not shutil.which(shell):
        pytest.skip(f"{shell} unavailable")
    Path("complete.rc").write_text(invoke("completion " + shell).stdout)
    shutil.copy(Path(__file__).parent / "park/schema.toml", "schema.toml")
    Path("profile").mkdir()
    Path("map-unique.json").touch()
    Path("winter map.json").touch()
    Path("profiles").mkdir()
    Path("profiles/first choice.toml").touch()
    Path("profiles/O'Brien.toml").touch()
    parent, child = pty.openpty()
    flags = ["--norc", "--noprofile"] if shell == "bash" else ["-f"]
    with subprocess.Popen(
        [shell, *flags, "-i"],
        stdin=child,
        stdout=child,
        stderr=child,
        env=dict(os.environ, TERM="dumb", HOME=str(Path.cwd()), PYTHON_COLORS="0"),
    ) as proc:
        os.close(child)
        try:
            setup = "autoload -Uz compinit; compinit -D; bindkey -e; " if shell == "zsh" else ""
            setup += 'lox() { echo "ARGS-$# <$1> <$3>"; }; '
            os.write(parent, (setup + "source complete.rc; echo READY-$((3+4))\n").encode())

            def until(needle: bytes) -> None:
                buf = b""
                deadline = time.monotonic() + 15
                while needle not in buf:
                    assert select.select([parent], [], [], max(0, deadline - time.monotonic()))[0], buf
                    buf += os.read(parent, 4096)

            until(b"READY-7")
            os.write(parent, b"lox prof\t\n")
            until(b"ARGS-1 <profile> <>")
            os.write(parent, b"lox find . required:W\t\n")
            until(b"ARGS-3 <find> <required:Walk.kerb>")
            for flag, prefix, name in (
                ("--map", "map-uni", "map-unique.json"),
                ("--map", "win", "winter map.json"),
                ("--profile", "profiles/fi", "profiles/first choice.toml"),
                ("--profile", "profiles/O", "profiles/O'Brien.toml"),
            ):
                os.write(parent, f"lox judge {flag} {prefix}\t\n".encode())
                until(f"ARGS-3 <judge> <{name}>".encode())
        finally:
            os.close(parent)
            proc.terminate()
            try:
                proc.wait(1)
            except subprocess.TimeoutExpired:
                proc.kill()
