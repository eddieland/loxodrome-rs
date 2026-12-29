"""Only live Rust answers may use a preview. Recheck stops before printing the diff."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from loxodrome.rules import core, watch
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.watch_build import Compiler, Module

from tests.test_watch import MAP, RULE, Record, park


def test_private_preview_and_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the actual workers and staging without requiring cargo in a unit test."""
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    file = RULE.with_suffix(".rs")
    file.write_text("// A post keeps a clear space.")
    work = Path("build").resolve()
    work.mkdir()
    fixture = Compiler(work, RULE).build(False, b"")
    Path("fixture").write_bytes(fixture.wasm)
    Path("said").write_text(fixture.section)
    Path("Makefile").write_text(
        "watch-rust foreign-lines:\n\t@echo $@ >> targets\n\t@cp fixture $(profiling)/post_clear.rs.wasm\n"
        "\t@cp said $(profiling)/post_clear.rs.said.json\n"
    )
    session = Compiler(work, file)
    session.live = True
    try:
        preview = session.build(False, b"")
        assert preview.preview
        assert json.loads(preview.section)["rule"] == json.loads(fixture.section)["rule"]
        file.write_text("// A post keeps a wider space.")
        assert session.build(False, b"").source == core.digest(file.read_bytes())
        # A stale declaration must never reach the host.
        Path("said").write_text(json.dumps(dict(json.loads(fixture.section), stamp=123)))
        with pytest.raises(SchemaError, match="built from something else"):
            session.build(False, b"")
        Path(".cargo").mkdir()
        for name in ("config.toml", "config"):
            config = Path(".cargo", name)
            config.write_text("[profile.rule]\ndebug-assertions = true\n")
            assert not session.build(False, b"").preview
            config.unlink()
    finally:
        session.close()
    final = Compiler(work, file).build(False, b"")
    assert not final.preview
    assert not final.same_code(replace(final, preview=True))
    for name, value in (
        ("CARGO_PROFILE_WATCH_OVERFLOW_CHECKS", "false"),
        ("CARGO_PROFILE_RULE_DEBUG_ASSERTIONS", "true"),
        ("CARGO_PROFILE_SMALL_DEBUG_ASSERTIONS", "true"),
        ("CARGO_PROFILE_RELEASE_DEBUG_ASSERTIONS", "true"),
        ("CARGO_ENCODED_RUSTFLAGS", "-Coverflow-checks=off"),
    ):
        with monkeypatch.context() as env:
            env.setenv(name, value)
            overridden = Compiler(work, file)
            overridden.live = True
            assert not overridden.build(False, b"").preview
    assert Path("targets").read_text().splitlines() == ["watch-rust"] * 3 + ["foreign-lines"] * 8


@pytest.mark.parametrize("failure", ["example", "stopped", "trial", "load"])
def test_recheck_before_diff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    park(tmp_path)
    monkeypatch.chdir(tmp_path)
    work = Path("build").resolve()
    work.mkdir()
    file = RULE.with_suffix(".rs")
    file.write_text("// A post keeps a clear space.")
    module = Compiler(work, RULE).build(False, b"")
    session = watch._Watch(work, file, MAP, None)
    session.compiler.live = True
    builds: list[bool] = []

    def build(compiler: Compiler, *_: object) -> Module:
        builds.append(compiler.live)
        return replace(module, preview=compiler.live)

    monkeypatch.setattr(Compiler, "build", build)
    judge = session._judge
    before = core.selected()
    try:
        first = session.evaluate(session.inputs())
        assert first["build"]["preview"]
        assert "Rust preview" in watch._text(first, [])
        assert watch._text(first, []).endswith("No change.")

        def fail_preview(current: Record) -> Record:
            result = judge(current)
            if result["build"].get("preview"):
                if failure == "load":
                    raise ValueError("guest too large")
                if failure == "example":
                    result["examples"]["Two posts"] = ["stopped"]
                else:
                    report = result["judge"]
                    (report["tried"] if failure == "trial" else report)["stopped"].append({"rule": "post.clear"})
            return result

        monkeypatch.setattr(session, "_judge", fail_preview)
        for _ in range(2):
            checked = session.evaluate(session.inputs())
            assert "preview" not in checked["build"]
            assert not watch._diff(first, checked)
        assert builds == [True, False]
        assert all(not m.preview for m in session.compiler.cache.values())
    finally:
        if session.opened is not None:
            core.drop_map(session.opened)
        core.select(before)
