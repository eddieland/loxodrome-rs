"""Exercise the rendered manual against the wheel a reader would install."""

import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup, Tag

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "target/docs-site"
PAGES = {path.stem: BeautifulSoup(path.read_text(), "html.parser") for path in SITE.glob("*.html")}
TESTED: set[int] = set()
REPO = "https://github.com/eddieland/loxodrome-rs/blob/main/"


def blocks(name: str, selector: str = "article pre") -> list[Tag]:
    """Track each example so a new code block cannot go untested."""
    found = PAGES[name].select(selector)
    TESTED.update(map(id, found))
    return found


def links() -> None:
    """Check files, fragments and local assets. Check GitHub source links against this checkout."""
    for name, page in PAGES.items():
        for tag in page.select("a[href], link[href], [src]"):
            url = tag.get("href") or tag.get("src", "")
            assert isinstance(url, str)
            link = urlsplit(url)
            if link.netloc:
                assert tag.name == "a", url
                if url.startswith(REPO):
                    assert (ROOT / unquote(url.removeprefix(REPO))).is_file(), url
                else:
                    assert url == "https://github.com/pradyunsg/furo", url
                continue
            if tag.find_parent("nav", class_="channels"):
                assert url in {"/en/latest/", "/en/stable/"}, url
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
    for pre in blocks(name):
        assert pre.parent and pre.parent.parent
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
            shell(folder, code, 4 if "> active.json" in code else 0)
        elif "highlight-python" in block["class"]:
            session += code + "\n"
        else:
            raise AssertionError((name, code))
    if session:
        subprocess.run(["uv", "run", "python", "-c", session], cwd=folder, check=True)


def commands(folder: Path) -> None:
    """Compare every help block with the actual executable in the wheel."""
    for pre in blocks("commands"):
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
    for name in ("index", "distances", "rounding", "test", "read"):
        page(name, folder)
    settings = folder / "rules/tree_load.toml"
    settings.write_text(settings.read_text().replace("trial = true\n", ""))
    page("judge", folder)
    page("compare", folder)
    commands(folder)


def reference(folder: Path) -> None:
    """Check declared exports and run the interactive examples from the HTML."""

    anchors = set()
    for document in PAGES.values():
        for tag in document.select("article dt.sig[id]"):
            description = tag.find_next_sibling("dd")
            assert description and description.get_text(strip=True), tag["id"]
            anchors.add(tag["id"])
    base = ROOT / "loxodrome/src"
    for file in (base / "loxodrome").rglob("*.py"):
        module = ".".join(file.relative_to(base).with_suffix("").parts).removesuffix(".__init__")
        for node in ast.parse(file.read_text()).body:
            if not isinstance(node, ast.Assign) or not any(
                isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
            ):
                continue
            for name in ast.literal_eval(node.value):
                # Public aliases resolve at the package root or their defining module.
                paths = {f"{module}.{name}"}
                if module in {"loxodrome.geometry", "loxodrome.ops", "loxodrome.errors"}:
                    paths.add(f"loxodrome.{name}")
                if module.startswith("loxodrome.rules."):
                    paths.add(f"loxodrome.rules.{name}")
                if name == "Links":
                    paths.add("loxodrome.rules.schema.Links")
                assert anchors & paths, (module, name)
    for name in PAGES:
        examples = blocks(name, "article .doctest pre")
        if examples:
            path = folder / f"{name}.txt"
            path.write_text("\n\n".join(block.get_text() for block in examples))
            shell(folder, f"uv run python -m doctest {path.name}")


def coverage(folder: Path) -> None:
    """Use the guide's actual cut and the park's two-metre search."""
    [cut] = blocks("promises")
    python = folder / ".venv/bin/python"
    subprocess.run(
        [
            python,
            "-c",
            """
import sys
from contextlib import closing
from pathlib import Path
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

park = Use(Path("tests/park"), Path("tests/park/rules/post_pair.py"))
with closing(Map.of_rows(park.schema, sys.stdin.read())) as on:
    assert not on.findings
    with closing(Judge(park.schema, park.rule("post.pair"))) as judge:
        [gap] = judge.all().gaps
        assert (gap["key"], gap["reason"]) == ("post.pair/P", "outside_coverage")
""",
        ],
        cwd=ROOT,
        input=cut.get_text(),
        text=True,
        check=True,
    )


def main() -> None:
    """Run installation as printed. Use a separate project for the two-post example."""
    os.environ.pop("VIRTUAL_ENV", None)
    os.environ["COLUMNS"] = "80"
    os.environ.setdefault("UV_LINK_MODE", "copy")
    links()
    build, extras = blocks("install")
    shell(ROOT, build.get_text())
    wheel = max((ROOT / "loxodrome/dist").glob("*.whl"), key=lambda p: p.stat().st_mtime_ns)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp) / "orchard"
        folder.mkdir()
        examples(folder, wheel)
        for name in ("landing", "tables"):
            project = Path(tmp) / name
            project.mkdir()
            shutil.copy(wheel, project)
            shell(project, blocks("tutorial")[0].get_text())
        page("write", Path(tmp) / "landing")
        tables = Path(tmp) / "tables"
        shell(tables, extras.get_text())
        page("tables", tables)
        shell(tables, "uv run lox check .")
        coverage(tables)
        reference(tables)
    for name, document in PAGES.items():
        for block in document.select("article pre"):
            assert id(block) in TESTED, (name, block.get_text()[:80])


if __name__ == "__main__":
    main()
