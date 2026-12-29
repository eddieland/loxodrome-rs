"""The companion only publishes settled editions. Replaying never rereads a saved source."""

import json
import os
import signal
import subprocess
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

from loxodrome.rules.live.server import Board, serve

from tests.test_watch import LOX, PARK, RULE, Record, park

MAP = PARK / "map.json"


def _get(url: str, resource: str = "", method: str = "GET", **headers: str) -> tuple[int, bytes]:
    addr = urlsplit(url)
    connection = HTTPConnection(addr.netloc, timeout=10)
    try:
        connection.request(method, addr.path + resource, headers=headers)
        response = connection.getresponse()
        if response.status == 200:
            assert response.headers["Cache-Control"] == "no-store"
            assert "default-src 'none'" in response.headers["Content-Security-Policy"]
            assert response.headers["Referrer-Policy"] == "no-referrer"
        return response.status, response.read()
    finally:
        connection.close()


def test_only_the_private_read_only_routes() -> None:
    board = Board(str(RULE), str(MAP))
    with serve(board) as url:
        addr = urlsplit(url)
        assert addr.hostname == "127.0.0.1" and len(addr.path) >= 40
        assert _get(url)[0] == _get(url, "live.css")[0] == _get(url, "live.js")[0] == 200
        assert _get(f"http://{addr.netloc}/")[0] == 404
        assert _get(url, "map.json")[0] == 404
        assert _get(url, "events", Host="elsewhere.invalid")[0] == 404
        assert _get(url, "events", Origin="https://elsewhere.invalid")[0] == 404
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            assert _get(url, method=method)[0] in (405, 501)
    with serve(Board("", "")) as second:
        assert addr.path != urlsplit(second).path


def test_arrow_repeats_prioritize_the_last_selection() -> None:
    board = Board("", "")
    board.publish("ready", {"changes": [{}] * 3})
    with ThreadPoolExecutor(max_workers=4) as clients:
        try:

            def select(index: int) -> None:
                with board.changed:
                    clients.submit(board.get, board.version, index)
                    assert board.changed.wait_for(lambda: board.requested(0) == index, 2)

            for index in (0, 1, 2, 1):
                select(index)
            board.provide(1, {})
            assert board.requested(0) == 2
        finally:
            board.publish("checking")
    assert board.requested(0) is None


@contextmanager
def _page(root: Path) -> Iterator[tuple[str, Callable[[], Record]]]:
    park(root)
    (root / MAP).write_bytes(MAP.read_bytes())
    with subprocess.Popen(
        [LOX, "watch", RULE, "--page"],
        cwd=root,
        env=dict(os.environ, BROWSER="/bin/true"),
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
    ) as proc:
        assert proc.stderr
        url = proc.stderr.readline().decode().strip()
        addr = urlsplit(url)
        connection = HTTPConnection(addr.netloc, timeout=20)
        try:
            connection.request("GET", addr.path + "events")
            events = connection.getresponse()
            assert events.status == 200

            def receive() -> Record:
                while line := events.readline():
                    if line.startswith(b"data: {"):
                        event: Record = json.loads(line[6:])
                        if event["state"] != "checking":
                            return event
                raise AssertionError("watch closed the stream")

            yield url, receive
        finally:
            connection.close()
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=20) == 130


def test_save_error_undo_and_moved_source(tmp_path: Path) -> None:
    original = RULE.read_text()

    def save(text: str) -> None:
        pending = tmp_path / "saving"
        pending.write_text(text)
        pending.replace(tmp_path / RULE)

    with _page(tmp_path) as (url, receive):
        assert receive()["baseline"]
        save("\n" + original.replace("mm(300)", "mm(300.3)"))
        good = receive()
        assert [(c["change"], c["key"]) for c in good["changes"]] == [
            ("new", "post.clear/East"),
            ("new", "post.clear/West"),
        ]
        resource = f"detail/{good['version']}/0"
        answer = json.loads(_get(url, resource)[1])
        assert answer["status"] == "different"
        step = answer["steps"][answer["first"]]
        assert (step["before"]["line"], step["after"]["line"]) == (29, 30)
        assert "mm(300)" in step["before"]["lines"][1]
        assert "mm(300.3)" in step["after"]["lines"][1]
        assert step["after"]["center"] == answer["things"][0]["points"][0]
        assert step["after"]["radius"] == 300.3
        assert "300.117 mm" in step["after"]["distance"]
        assert answer["before"]["status"] == "Pass" and answer["after"]["status"] == "Finding"
        assert answer["before"]["limits"][0]["reading"] == "1659 mm"
        assert answer["after"]["limits"][0]["condition"] == "at least 1500 mm"
        assert {t["id"] for t in answer["things"]} == {"West", "East", "Chute"}
        for text, why in (("def bad(", "Build failed"), (original.replace("mm(300)", "mm(400)"), "Examples failed")):
            save(text)
            old = receive()
            assert old["state"] == "error" and old["error"].startswith(why)
            assert "<frozen importlib" not in old["error"]
            assert old["edition"] == good["edition"] and old["changes"] == good["changes"]
            assert _get(url, resource)[0] == 410
        save(original)
        fixed = receive()
        assert [c["change"] for c in fixed["changes"]] == ["gone", "gone"]
        decision = json.loads(_get(url, f"detail/{fixed['version']}/1")[1])
        step = decision["steps"][decision["first"]]
        assert (step["before"]["line"], step["after"]["line"]) == (30, 29)
        assert (decision["before"]["status"], decision["after"]["status"]) == ("Finding", "Pass")
        save("\n" + original)
        assert receive()["changes"] == []


def test_refused_map_and_incompatible_build(tmp_path: Path) -> None:
    with _page(tmp_path) as (url, receive):
        first = receive()
        (tmp_path / MAP).write_text('{"crs":"wrong"}')
        failed = receive()
        assert failed["error"].startswith("Map refused") and failed["edition"] == first["edition"]
        (tmp_path / MAP).write_bytes(MAP.read_bytes())
        assert receive()["changes"] == []
        changed = RULE.read_text().replace("version=5", "version=6").replace("mm(300)", "mm(300.3)")
        (tmp_path / RULE).write_text(changed)
        ready = receive()
        assert ready["findings"] == 2
        detail = json.loads(_get(url, f"detail/{ready['version']}/1")[1])
        assert detail["status"] == "cannot tell" and "version" in detail["reason"] and "steps" not in detail


def test_deletion_does_not_prove_a_former_neighbour_moved(tmp_path: Path) -> None:
    with _page(tmp_path) as (url, receive):
        assert receive()["baseline"]
        (tmp_path / RULE).write_text(RULE.read_text().replace("mm(300)", "mm(300.3)"))
        assert receive()["findings"] == 2
        data = json.loads(MAP.read_text())
        data["post"].pop(1)
        (tmp_path / MAP).write_text(json.dumps(data))
        ready = receive()
        detail = json.loads(_get(url, f"detail/{ready['version']}/0")[1])
        assert "outside" not in detail["reason"]
        assert "West" in detail["reason"]


def test_git_refresh_and_trial_change(tmp_path: Path) -> None:
    import time

    lock = tmp_path / ".git/index.lock"
    lock.parent.mkdir()
    with _page(tmp_path) as (url, receive):
        assert receive()["baseline"]
        (tmp_path / RULE).write_text(RULE.read_text().replace("mm(300)", "mm(300.3)"))
        good = receive()
        lock.touch()
        time.sleep(0.15)
        lock.unlink()
        resource = f"detail/{good['version']}/0"
        assert _get(url, resource)[0] == 200
        settings = tmp_path / RULE.with_suffix(".toml")
        settings.write_text(settings.read_text() + "\ntrial = true\n")
        event = receive()
        assert len(event["changes"]) == 4
        for index in range(2):
            why = json.loads(_get(url, f"detail/{event['version']}/{index}")[1])
            assert why["status"] == "cannot tell" and "trial" in why["reason"]


def test_an_import_changed_the_staged_listing(tmp_path: Path) -> None:
    folder = tmp_path / RULE.parent
    folder.mkdir(parents=True)
    helper = folder / "revision.py"
    helper.write_text("REVISION = 5")
    (folder / "__init__.py").write_text(
        "from pathlib import Path\n"
        'if "mm(300.3)" in Path("tests/park/rules/post_clear.py").read_text():\n'
        '    Path("tests/park/rules/revision.py").write_text("REVISION = 6")\n'
    )
    with _page(tmp_path) as (url, receive):
        assert receive()["baseline"]
        (tmp_path / RULE).write_text(RULE.read_text().replace("mm(300)", "mm(300.3)"))
        ready = receive()
        assert ready["state"] == "ready" and len(ready["changes"]) == 2, ready.get("error")
        decision = json.loads(_get(url, f"detail/{ready['version']}/0")[1])
        assert decision["status"] == "cannot tell"
        assert "steps" not in decision
        assert helper.read_text() == "REVISION = 5"
