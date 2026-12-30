"""After make measures, run uv run --locked python -m tests.test_watch_rust_inputs."""

import json
import os
import select
import signal
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core
from loxodrome.rules.watch_build import Compiler

from bench.instant import checkout
from tests.test_watch import LOX, PARK, RULE
from tests.test_watch_edits import _verdict


def rust_inputs(tmp: Path) -> None:
    root = tmp / "checkout"
    root.mkdir()
    checkout(root)
    env = dict(os.environ)
    source = RULE.with_suffix(".rs")
    rule = source.read_text()
    # A different key order in the declaration or a build directory hash
    # in the panic location of generated kinds also changes the Wasm bytes.
    for file in (source, source.with_name("chute_steep.rs")):
        subprocess.run(
            ["make", "-s", "foreign-plain", f"rule={file}", f"profiling={tmp}"], cwd=root, env=env, check=True
        )
        compiler = Compiler(tmp, file)
        try:
            module = compiler.build(False)
            assert compiler.rust.session and module.wasm == (tmp / f"{file.name}.plain.wasm").read_bytes()
        finally:
            compiler.close()
    ordinary = core.digest((tmp / f"{source.name}.plain.wasm").read_bytes())
    radius = PARK / "params/radius.rs"
    (root / radius.parent).mkdir()
    # The posts are 300.12 mm apart. Both enter and leave the findings together.
    posts = [dict(id="P", geometry=[0, 0]), dict(id="Q", geometry=[2696, 0])]
    (root / "park.json").write_text(json.dumps(dict(crs="OGC:CRS84", post=posts, slide=[], net=[])))
    command: list[str | Path] = [LOX, "watch", source, "--json", "--map", "park.json"]

    # The watch thinks the build finished an hour earlier than Cargo does.
    # Restore an intermediate mtime on every same-size edit.
    (tmp / "sitecustomize.py").write_text(
        "import time\nclock = time.time_ns\ntime.time_ns = lambda: clock() - 3600 * 10**9\n"
    )
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(tmp), env.get("PYTHONPATH")]))
    stamp = time.time_ns() - 1800 * 10**9

    def save(path: Path, text: str) -> None:
        pending = tmp / "saving"
        pending.write_text(text)
        os.utime(pending, ns=(stamp, stamp))
        pending.replace(root / path)

    save(source, rule)
    save(radius, "300.0\n")
    edition = PARK / "params/edition.rs"
    save(edition, "5\n")
    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE) as proc:

        def check(change: str, both: bool, version: int = 5) -> None:
            assert proc.stdout and select.select([proc.stdout], [], [], 600)[0], f"no answer after {change}"
            live = proc.stdout.readline()
            assert live and "judge" in json.loads(live), live
            fresh = subprocess.check_output([*command, "--once"], cwd=root, timeout=600)
            assert _verdict(live) == _verdict(fresh), (change, live, fresh)
            build = json.loads(live)["judge"]["builds"]["post.clear"]
            assert build["version"] == version
            if change == "start":
                assert build["module"] == ordinary, (build, ordinary)
            keys = [item["key"] for item in json.loads(live)["judge"]["findings"]]
            assert keys == (["post.clear/P", "post.clear/Q"] if both else []), (change, keys)
            print(change, "matched", flush=True)

        try:
            check("start", False)
            save(source, rule.replace("mm(300.0)", "mm(300.3)"))
            check("same-size rule edit after clock jump", True)
            save(source, rule.replace("mm(300.0)", 'mm(include!("../params/radius.rs"))'))
            check("move radius into include!", False)
            save(radius, "300.3\n")
            check("edit only the included file", True)
            # Change data actually executed by the native declaration too.
            save(source, rule.replace('"post.clear", 5,', '"post.clear", include!("../params/edition.rs"),'))
            check("include the native declaration version", False)
            save(edition, "6\n")
            check("replace just the declaration version", False, 6)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(30) == 130


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        rust_inputs(Path(directory))
