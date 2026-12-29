"""Time rule saves through the first matching Chromium frames. Run from the root on Linux."""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from PIL import Image
from playwright.sync_api import Browser, Locator, Page, ViewportSize, sync_playwright

if __package__:
    from .instant import PARK, RULE, checkout, park
else:
    from instant import PARK, RULE, checkout, park

LOX = Path(".venv/bin/lox").absolute()
SIZE: ViewportSize = {"width": 1440, "height": 900}
Box = tuple[int, int, int, int]


def main() -> None:
    """Use the same novel literals and park as bench/instant.py."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--languages", default="py,ts,rs")
    parser.add_argument("--rows", default="32,100000")
    parser.add_argument("--turns", type=int, default=21)
    parser.add_argument("--table", action="store_true", help="median / nearest-rank p95 from JSON lines on stdin")
    args = parser.parse_args()
    if args.table:
        _table()
        return
    if not 1 <= args.turns <= 1000:
        parser.error("use 1 to 1000 saves")
    assert LOX.exists(), "run uv sync --locked"
    assert (PARK / "measures/park-measures.wasm").is_file(), "run make measures"
    chromium = shutil.which("chromium")
    assert chromium, "put chromium on PATH"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium)
        try:
            for language in args.languages.split(","):
                for rows in map(int, args.rows.split(",")):
                    if language not in ("py", "ts", "rs") or rows not in (32, 100_000):
                        parser.error("use py,ts,rs with 32 or 100000 rows")
                    with TemporaryDirectory() as tmp:
                        _run(browser, Path(tmp), language, rows, args.turns)
        finally:
            browser.close()


def _run(browser: Browser, root: Path, language: str, rows: int, turns: int) -> None:
    env = checkout(root, False)
    (root / PARK / "map.json").write_bytes(park(rows))
    source = RULE.with_suffix(f".{language}")
    command = [LOX, "watch", source, "--page"]
    page = browser.new_page(viewport=SIZE, device_scale_factor=1, color_scheme="light")
    log = root / "watch.log"
    with (
        log.open("wb") as stream,
        subprocess.Popen(
            command, cwd=root, env=dict(env, BROWSER="/bin/true"), stdout=subprocess.DEVNULL, stderr=stream
        ) as proc,
    ):
        try:
            deadline = time.monotonic() + 60
            while not (match := re.search(rb"http://127\.0\.0\.1:\d+/\S+(?=\s)", log.read_bytes())):
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("watch did not print its local address")
                time.sleep(0.02)
            page.goto(match[0].decode(), wait_until="domcontentloaded")
            page.locator("body[data-state=ready],body[data-state=error]").wait_for(timeout=300_000)
            _check(page)
            _measure(page, root, language, rows, turns)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
            page.close()


def _measure(page: Page, root: Path, language: str, rows: int, turns: int) -> None:
    browser = page.context.browser
    assert browser is not None
    source = root / RULE.with_suffix(f".{language}")
    frames: list[tuple[float, str]] = []
    cdp = page.context.new_cdp_session(page)

    def receive(frame: dict[str, Any]) -> None:
        # Chromium and the writer share CLOCK_MONOTONIC on Linux. PNG
        # encoding, transfer and verification can finish much later.
        frames.append((frame["metadata"]["monotonicTimestamp"], frame["data"]))
        cdp.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    cdp.on("Page.screencastFrame", receive)
    cdp.send("Page.startScreencast", {"format": "png", "everyNthFrame": 1})
    original = previous = "mm(300.0)" if language == "rs" else "mm(300)"
    rule = source.read_text()
    assert rule.count(original) == 1
    pending = root / "saving"
    prior = page.screenshot()
    try:
        for turn in range(1, turns + 1):
            radius = 300 + (0.30 if turn % 2 else 0.01) + turn / 10000
            current = f"mm({radius:.4f})"
            pending.write_text(rule.replace(original, current))
            frames.clear()
            start = time.monotonic()
            pending.replace(source)
            target = page.locator("body[data-state=ready] #detail[data-status=different] #after mark")
            failed = page.locator("body[data-state=error], #detail[data-status=unknown]")
            target.filter(has_text=current).or_(failed).wait_for(timeout=90_000)
            _check(page)
            assert not failed.count(), page.locator("#detail").inner_text()
            changes = page.locator("#changes")
            text = changes.inner_text().lower()
            assert all(k in text for k in ("p0", "p1", "2", "new" if turn % 2 else "gone")), text
            boxes = [
                _box(changes),
                _box(page.locator("#before mark").filter(has_text=previous)),
                _box(page.locator("#after mark").filter(has_text=current)),
                _box(page.locator(".bottom > div").first),
                _box(page.locator("#scene svg")),
            ]
            settled = page.screenshot()
            expected = _pixels(settled, boxes)
            old = _pixels(prior, boxes)
            assert expected[0] != old[0] and expected[2] != old[2], "no visible change"
            verdict = complete = None
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and complete is None:
                for stamp, encoded in sorted(frames):
                    if stamp < start:
                        continue
                    pixels = _pixels(base64.b64decode(encoded), boxes)
                    if pixels[0] == expected[0] and verdict is None:
                        verdict = (stamp - start) * 1000
                    if pixels == expected:
                        complete = (stamp - start) * 1000
                        break
                frames.clear()
                if complete is None:
                    page.wait_for_timeout(25)
            assert complete is not None and verdict is not None, "missing painted answer"
            print(
                json.dumps(
                    dict(
                        language=language,
                        rows=rows,
                        turn=turn,
                        verdict_ms=verdict,
                        detail_ms=complete,
                        chromium=browser.version,
                    )
                ),
                flush=True,
            )
            previous, prior = current, settled
    finally:
        cdp.send("Page.stopScreencast")
        cdp.remove_listener("Page.screencastFrame", receive)


def _check(page: Page) -> None:
    body = page.locator("body")
    if body.get_attribute("data-state") != "ready":
        raise RuntimeError(body.inner_text()[:1000])


def _box(element: Locator) -> Box:
    box = element.bounding_box()
    assert box and box["width"] > 0 and box["height"] > 0
    x, y = box["x"], box["y"]
    right, bottom = x + box["width"], y + box["height"]
    assert 0 <= x < right <= SIZE["width"] and 0 <= y < bottom <= SIZE["height"], box
    return math.floor(x), math.floor(y), math.ceil(right), math.ceil(bottom)


def _pixels(png: bytes, boxes: list[Box]) -> list[bytes]:
    with Image.open(BytesIO(png)) as image:
        return [image.crop(box).convert("RGB").tobytes() for box in boxes]


def _table() -> None:
    groups = defaultdict(list)
    for line in sys.stdin:
        item = json.loads(line)
        groups[item["language"], item["rows"]].append(item)
    print("language rows N verdict_ms detail_ms")
    for key, samples in groups.items():
        cells = []
        for name in ("verdict_ms", "detail_ms"):
            numbers = sorted(item[name] for item in samples)
            cells.append(f"{statistics.median(numbers):.1f}/{numbers[math.ceil(len(samples) * 0.95) - 1]:.1f}")
        print(*key, len(samples), *cells)


if __name__ == "__main__":
    main()
