"""Exercise the rendered manual against the wheel a reader would install."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "target/docs-site"
PAGES = {path.stem: BeautifulSoup(path.read_text(), "html.parser") for path in SITE.glob("*.html")}
REPO = "https://github.com/eddieland/loxodrome-rs/blob/main/"


def links() -> None:
    """Check files, fragments and local assets. Check GitHub source links against this checkout."""
    for name, page in PAGES.items():
        for tag in page.select("a[href], link[href], [src]"):
            url = tag.get("href") or tag.get("src", "")
            link = urlsplit(url)
            if link.netloc:
                assert tag.name == "a", url
                if url.startswith(REPO):
                    assert (ROOT / unquote(url.removeprefix(REPO))).is_file(), url
                else:
                    assert url == "https://github.com/pradyunsg/furo", url
                continue
            target = SITE / (unquote(link.path) or f"{name}.html")
            assert target.is_file(), (name, url)
            if link.fragment and target.suffix == ".html":
                assert PAGES[target.stem].find(id=unquote(link.fragment)), (name, url)


def shell(folder: Path, script: str, expected: int = 0) -> None:
    """Use the reader's working directory and check even nonzero verdicts."""
    print(folder.name, script, flush=True)
    result = subprocess.run(["bash", "-ec", script], cwd=folder)
    assert result.returncode == expected, script


def page(name: str, folder: Path) -> None:
    """Save named files. Run the other blocks in reading order, sharing Python imports."""
    session = ""
    for pre in PAGES[name].select("article pre"):
        block = pre.parent.parent
        code = pre.get_text()
        label = block.find_previous_sibling()
        filename = label.get_text(strip=True) if label and label.name == "p" else ""
        if re.fullmatch(r"[\w/]+\.(py|toml|json)", filename):
            (folder / filename).write_text(code)
        elif "highlight-bash" in block["class"]:
            if session:
                subprocess.run(["uv", "run", "python", "-c", session], cwd=folder, check=True)
                session = ""
            shell(folder, code, 4 if name == "judge" else 0)
        elif "highlight-python" in block["class"]:
            session += code + "\n"
        else:
            raise AssertionError((name, code))
    if session:
        subprocess.run(["uv", "run", "python", "-c", session], cwd=folder, check=True)


def commands(folder: Path) -> None:
    """Compare every help block with the actual executable in the wheel."""
    for pre in PAGES["commands"].select("article pre"):
        heading = pre.find_previous("h2")
        command = heading.get_text().rstrip("¶") if heading else "lox"
        help_text = subprocess.check_output(["uv", "run", *command.split(), "--help"], cwd=folder, text=True)
        assert pre.get_text().strip() == help_text.strip(), command


def examples(folder: Path, wheel: Path) -> None:
    """Start with just the wheel and verify the evidence on the three trees."""
    shutil.copy(wheel, folder)
    page("tutorial", folder)
    trials = json.loads((folder / "run.json").read_text())["tried"]
    [finding] = trials["findings"]
    assert (finding["key"], finding["measured"], finding["limit"]["value"]) == ("tree.load/B", 4, 3)
    assert finding["at"] == {"lon_ndeg": 10000, "lat_ndeg": 0}
    assert trials["gaps"][0]["reason"] == "missing_value"
    assert (folder / "trees.html").stat().st_size
    for name in ("index", "distances", "test", "read"):
        page(name, folder)
    settings = folder / "rules/tree_load.toml"
    settings.write_text(settings.read_text().replace("trial = true\n", ""))
    page("judge", folder)
    page("compare", folder)
    commands(folder)


def main() -> None:
    """Run installation as printed. Use a separate project for the two-post example."""
    os.environ["COLUMNS"] = "80"
    links()
    build, extras = PAGES["install"].select("article pre")
    shell(ROOT, build.get_text())
    wheel = max((ROOT / "loxodrome/dist").glob("*.whl"), key=lambda p: p.stat().st_mtime_ns)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp) / "orchard"
        folder.mkdir()
        examples(folder, wheel)
        tables = Path(tmp) / "tables"
        tables.mkdir()
        shutil.copy(wheel, tables)
        shell(tables, PAGES["tutorial"].select_one("article pre").get_text())
        shell(tables, extras.get_text())
        page("tables", tables)
        shell(tables, "uv run lox check .")


if __name__ == "__main__":
    main()
