"""Run from the repository root with unittest discover."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from edits import ORDER, slips

from page import page, verdict


class StudyTests(unittest.TestCase):
    """Check scope, locations and review conventions independently of the run."""

    def test_scope(self) -> None:
        """Every candidate parses and leaves the examples alone."""
        seen = set()
        for folder in ("park", "plain"):
            for path in Path(f"tests/{folder}/rules").glob("*.py"):
                source = path.read_text()
                candidates = slips(source)
                self.assertTrue(candidates, path)
                self.assertEqual(len(candidates), len({c.source for c in candidates}))
                for c in candidates:
                    compile(c.source, str(path), "exec")
                    self.assertEqual(source.split("EXAMPLES =")[-1], c.source.split("EXAMPLES =")[-1])
                    seen.add(c.kind)
        self.assertEqual(seen, set(ORDER))

    def test_typed(self) -> None:
        """One boundary decision includes all three paths through post.depth."""
        changes = slips(Path("tests/plain/rules/post_depth.py").read_text())
        (change,) = (c for c in changes if c.kind == "boundary")
        self.assertIn("Below[int]", change.source)
        self.assertEqual(change.source.count("below("), 3)
        self.assertNotIn("<= max_levels", change.source)

    def test_failure(self) -> None:
        """Keep the reason, drop the pin and stop at one decision."""
        source = """from loxodrome.rules import Fail, rule
@rule("permit.signed", version=1)
def signed(permit):
    return Fail("no signature", at=permit)
"""
        (edit,) = slips(source)
        self.assertIn("return Skip('no signature')", edit.source)

    def test_page(self) -> None:
        """No unwitnessed claim or reversal of the reference."""
        self.assertNotEqual(verdict([]), verdict([["passed", 0]]))
        failure = dict(
            map={"post": [dict(id="P", geometry=[0, 1])]},
            differences=[dict(key="P", actual=[["mm", 4]], expected=[["gap missing_value", 0]])],
        )
        row = dict(status="missed", line=7, change="used at least", failure=failure)
        text = page(dict(file="post", slips=[row, row, dict(status="unresolved", change="secret")]))
        self.assertIn("Gap missing value → Fail 4 mm", text)
        self.assertEqual(text.count("●(0,1)"), 1)
        self.assertNotIn("secret", text)

    def test_repairs(self) -> None:
        """Compile each proposed repair and check it against the uncaught slip."""
        from study import PARK, Study

        cases = {
            "post_load": (
                "link",
                None,
                'Example("Twice", [POST, draw(Slide, "S", [(0,0),(4,0)], age_group="toddlers", posts=["P","P"])]),',
            ),
            "post_passage": (
                "link",
                None,
                'Example("One slide", [POST, draw(Slide, "S", [(0,0),(4,0)], posts=["P","P"])]),',
            ),
            "slide_offset": (
                "neighbour",
                None,
                'Example("Far post", [draw(Slide, "S", [(0,0),(1,0)], posts=["P"]), '
                'draw(Post, "P", [(0,2)])], fails("S@P", mm(2000), at=(0,0))),',
            ),
            "slide_gap": (
                "neighbour",
                21,
                'Example("Far start", [POST, NET, draw(Slide, "S", [(0,2),(4,0)], posts=["P"])], '
                'fails("S", mm(2000), at=(0,2), beside=(0,0))),',
            ),
        }
        with TemporaryDirectory() as tmp:
            study = Study(Path(tmp), 64, 1)
            for name, (kind, line, example) in cases.items():
                with self.subTest(rule=name):
                    file = PARK / "rules" / f"{name}.py"
                    source = file.read_text()
                    (edit,) = [s for s in slips(source) if s.kind == kind and (not line or s.line == line)]
                    self.assertTrue(study.passes(study.compile(file, edit.source)))
                    self.assertTrue(study.replay(file, source, edit.source, dict(imports=[], example=example)))
