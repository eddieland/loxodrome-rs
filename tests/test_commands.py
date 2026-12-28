"""The Makefile and the Python command use the same compiler and reports."""

import json
import subprocess
from pathlib import Path


def test_example_judge_reports_bad_profile_as_setup(tmp_path: Path) -> None:
    profile = tmp_path / "profile.toml"
    profile.write_text("[", encoding="utf-8")
    missing_map = tmp_path / "map.json"
    result = subprocess.run(
        [".venv/bin/python", "-m", "example.judge", missing_map, profile], capture_output=True, text=True
    )
    assert result.returncode == 2, result.stdout
    assert not result.stdout
    assert "profile" in result.stderr


def test_make_and_lox_agree() -> None:
    rule = "example/playground/rules/swing_room.py"
    use = "example/playground"
    profile = "example/data/busy.toml"
    for direct, via_make in [
        (["try", rule], ["try", f"rule={rule}"]),
        (["try", rule, "--json"], ["try", f"rule={rule}", "json=1"]),
        (["judge", use], ["judge", f"use={use}"]),
        (["judge", use, "--json", "--profile", profile], ["judge", f"use={use}/", "json=1", f"profile={profile}"]),
    ]:
        cmd = subprocess.run([".venv/bin/lox", *direct], capture_output=True)
        assert cmd.returncode == (4 if direct == ["judge", use] else 0), cmd.stderr
        expected = cmd.stdout
        assert subprocess.check_output(["make", "-s", *via_make]) == expected


def test_build_in_the_schema_directory(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    source = Path("example/playground")
    folder = tmp_path / "rules"
    folder.mkdir()
    (folder / "__init__.py").touch()
    for name in ("schema.toml", "words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        text = (source / name).read_text().replace("from example.playground.", "from ")
        (tmp_path / name).write_text(text)
    (tmp_path / "budgets.toml").write_text('["swing.room"]\ntimes = 2\nwhy = "A large map"\n')
    rule = "rules/swing_room.py"
    # try needs no map and must not import a broken neighbour.
    (folder / "broken.py").write_text("raise RuntimeError()")
    source_file = tmp_path / rule
    source_file.write_text("import os\n" + source_file.read_text())
    result = subprocess.run([lox, "try", rule, "--json"], cwd=tmp_path, capture_output=True, text=True, check=True)
    assert "may rewrite" in result.stderr and "unused imports" in result.stderr
    assert "import os" not in source_file.read_text()
    tried = json.loads(result.stdout)
    assert tried["budget"]["times"] == 2
    assert "wrong" not in tried
    assert any("--map FILE" in hint for hint in tried["look"])
    module = (tmp_path / "target/try/swing_room.wasm").read_bytes()
    assert b"words.py" in module and str(tmp_path).encode() not in module
    failed = subprocess.run([lox, "judge"], cwd=tmp_path, capture_output=True, text=True)
    assert failed.returncode == 2 and "--map FILE" in failed.stderr


def test_hyphen_in_python_folder_is_diagnosed_before_import(tmp_path: Path) -> None:
    folder = tmp_path / "water-park"
    (folder / "rules").mkdir(parents=True)
    (folder / "rules/test.py").write_text("raise AssertionError()")
    (folder / "schema.toml").touch()
    for command in (["check", "water-park"], ["try", "water-park/rules/test.py"]):
        result = subprocess.run(
            [Path(".venv/bin/lox").resolve(), *command], cwd=tmp_path, capture_output=True, text=True
        )
        assert result.returncode == 2
        assert "water_park" in result.stderr and "Python cannot import a folder with a hyphen" in result.stderr
        assert not (folder / "kinds.py").exists()


def _offset(tmp_path: Path) -> str:
    (tmp_path / "rules").mkdir()
    source = Path("tests/park")
    name = "rules/slide_offset.py"
    for path in ("schema.toml", "rules/slide_offset.toml"):
        (tmp_path / path).write_text((source / path).read_text())
    (tmp_path / name).write_text((source / name).read_text().replace("from tests.park.", "from "))
    return name


def test_nearest_names_the_line_and_the_point(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    name = _offset(tmp_path)
    text = (tmp_path / name).read_text()
    for bad in ("slide.geometry.nearest(post.place())", "slide.nearest(post.geometry.place())"):
        (tmp_path / name).write_text(
            text.replace("slide.distance_to(post.place())", f"{bad}.distance_to(post.place())")
        )
        result = subprocess.run([lox, "try", name], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode and "slide.nearest(post.place())" in result.stderr, result
        result = subprocess.run([lox, "check", "."], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode and "slide.nearest(post.place())" in result.stderr + result.stdout, result


def test_judge_distinguishes_absent_and_empty_tables(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").resolve()
    _offset(tmp_path)
    data = tmp_path / "rows.json"
    cmd = [str(lox), "judge", "--map", str(data)]

    def report() -> dict[str, object]:
        return dict(json.loads(subprocess.check_output([*cmd, "--json", "--record-passes"], cwd=tmp_path)))

    data.write_text(json.dumps({"crs": "OGC:CRS84"}))
    assert "slide table is absent" in subprocess.check_output(cmd, cwd=tmp_path, text=True)
    missing = report()
    assert missing.pop("missing_tables") == {"slide": ["slide.offset"]}
    assert missing["findings"] == missing["gaps"] == missing["passed"] == []
    data.write_text(json.dumps({"crs": "OGC:CRS84", "slide": []}))
    empty = report()
    assert empty.pop("map_digest") != missing.pop("map_digest")
    assert empty == missing
    slides = [dict(id=id, geometry=[[0, 0], [1000, 0]], posts=["P"]) for id in ("F", "G")]
    data.write_text(json.dumps(dict(crs="OGC:CRS84", slide=slides)))
    out = subprocess.check_output(cmd, cwd=tmp_path, text=True)
    assert "missing_tables" not in report()  # Missing only as a link destination.
    assert "without a verdict: 2" in out and out.count("post table is absent") == 1
    assert 'write "post": []' in out
    data.write_text(json.dumps(dict(crs="OGC:CRS84", slide=slides, post=[])))
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 4 and "schema.missing_target" in result.stdout
    assert "table is absent" not in result.stdout


def test_map_diagnostics_name_the_source_and_the_repair(tmp_path: Path) -> None:
    park = Path("tests/park")
    (tmp_path / "rules").mkdir()
    for path in ("schema.toml", "rules/net_tested.py", "rules/net_tested.toml"):
        (tmp_path / path).write_text((park / path).read_text().replace("from tests.park.", "from "))
    lox = Path(".venv/bin/lox").resolve()
    file = tmp_path / "garden.json"
    net = dict(id="N", geometry=[[0, 0], [10000, 0]], corner=None, age_group="all", posts=["P"], tested_with=250)
    post = dict(id="P", geometry=[0, 0])
    data = dict(crs="OGC:CRS84", units={"net": {"tested_with": "kg"}}, net=[net], post=[post])
    missing = {k: v for k, v in net.items() if k != "tested_with"}
    cases = [
        ("", 3, ["empty", "Supply"]),
        (json.dumps(dict(data, net=[missing])), 0, ["net row 1", "tested_with", "known"]),
        (json.dumps(dict(data, net=[dict(net, tested_with="250")])), 4, ["net row 1", "tested_with", "quotes"]),
        (json.dumps(dict(data, net=[dict(net, tested_with=float("nan"))])), 3, ["net row 1", "NaN", "finite"]),
        (json.dumps(dict(data, net=[dict(net, id="A", tested_with="250"), missing])), 4, ["net row 2", "known"]),
        (json.dumps(dict(data, post=[post, post])), 4, ["post row 1", "post row 2", "unique"]),
        (json.dumps(dict(data, units={"net": {"tested_with": "m"}})), 4, ["net row 1", "tested_with", "kg"]),
        (json.dumps(dict(data, rope_net=[])), 3, ["rope_net", "schema", "Convert"]),
        (json.dumps(dict(data, net=[dict(net, load_kg=250)])), 4, ["net row 1", "load_kg", "schema"]),
        ('{"crs":"OGC:CRS84","net":[{"id":"N","geometry":[[0,', 3, ["net row 1", "writing"]),
    ]
    for raw, status, clues in cases:
        file.write_text(raw)
        for args in (["judge"], ["try", "rules/net_tested.py"]):
            run = subprocess.run([lox, *args, "--map", file], cwd=tmp_path, capture_output=True, text=True)
            expected = status if args == ["judge"] else int(status == 3)
            assert run.returncode == expected, run
            message = run.stderr + run.stdout
            assert "garden.json" in message and all(word in message for word in clues), message
            assert "panicked" not in message and "Traceback" not in message
            if expected == 3:
                assert json.loads(run.stdout)["problems"][0]["fatal"]
