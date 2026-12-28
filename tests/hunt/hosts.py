"""Compare whole snapshots, checked pieces and interpreted Python, with passes."""

import json
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Loaded
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

from .check import PARK

OUT = Path("target/hunt")
ENGINE = Path("target/wasm32-unknown-unknown/small/loxodrome_engine.wasm")
MEASURES = Path("tests/park/measures/park-measures.wasm")
LAYOUT = OUT / "schema.json"


def generated() -> Iterator[Loaded]:
    """Vary the query and limit independently of the park's rules."""
    for name, expression, limit, clear, fault in [
        (
            "hits",
            "sum(len(crossings(chute, slide)) for slide in near(Slide, chute, meters(1)))"
            " + sum(len(crossings(chute, other)) for other in near(Chute, chute, meters(1)))",
            1,
            "[(1,-1),(1,1)]",
            "[(1,-1),(1,1),(2,-1)]",
        ),
        ("count", "len(near(Slide, chute.start(), mm(1.411)))", 0, "[(0,1),(3,1)]", "[(0,0),(3,0)]"),
        ("math", 'round(logarithm(square_root(chute.length().count("m") - 1.0, chute), chute))', 0, "[]", "[]"),
        ("turns", "len(own_crossings(chute))", 0, "[]", "[]"),
    ]:
        start = "[(0,0),(3,0)]"
        bad = "[(0,0),(3,0),(0.5,0)]" if name == "turns" else start

        if name == "math":
            bad = "[(0,0),(5,0)]"

        def other(xy: str) -> str:
            return "" if xy == "[]" else f', draw(Slide, "S", {xy})'

        reach = "" if name in ("turns", "math") else (", reach=meters(1)" if name == "hits" else ", reach=mm(1.411)")
        src = f'''from loxodrome.rules import AtMost, Example, Measured, draw, fails, logarithm, meters, mm, near, rule, square_root
from tests.park.kinds import Chute, Slide, crossings, own_crossings

@rule("hunt.{name}",version=1,limit=AtMost("max_count"){reach})
def hunt_{name}(chute: Chute) -> Measured:
    """Count the events under test."""
    return Measured({expression})

EXAMPLES=[
    Example("At most", [draw(Chute, "C", {start}){other(clear)}]),
    Example("One over", [draw(Chute, "C", {bad}){other(fault)}], fails("C",{limit + 1}, at=(0,0))),
]
'''
        yield load(name, src, f"max_count = {limit}")
    yield load(
        "below",
        '''from loxodrome.rules import AtLeast, Example, Measured, draw, emit, fails, meters, mm, near, nearest_gap, rule
from tests.park.kinds import Slide

@rule("hunt.below",version=1,limit=AtLeast("min_share"),reach=meters(2))
def hunt_below(slide: Slide) -> Measured:
    """Some part of the walk must be closer than the threshold."""
    for neighbor in near(Slide, slide, meters(2)):
        share = nearest_gap(slide, neighbor).share_below(mm(1000.5))
        emit(neighbor, Measured(round(1000 * share)))
    return Measured.nothing()

A = draw(Slide, "A", [(0,0),(3,0)])
EXAMPLES=[
    Example("Together", [A,draw(Slide, "B", [(0,1),(3,1)])]),
    Example("Apart", [A,draw(Slide, "B", [(0,1.1),(3,1.1)])], fails("A@B",0,at=(0,0)),fails("B@A",0,at=(0,1.1))),
]
''',
        "min_share = 1",
    )


def load(name: str, src: str, setting: str) -> Loaded:
    source = OUT / f"hunt_{name}.py"
    source.write_text(src)
    source.with_suffix(".toml").write_text(f'severity = "warning"\n{setting}\nwhy = "One count at a time"\n')
    module = ModuleType(f"hunt_{name}")
    module.__file__ = str(source)
    sys.modules[module.__name__] = module
    exec(compile(src, str(source), "exec"), module.__dict__)
    return Loaded(module, source)


def compile_rules(rules: list[Loaded]) -> list[Path]:
    LAYOUT.write_text(PARK.schema.layout)
    modules = []
    for rule in rules:
        said = OUT / f"{rule.file.stem}.json"
        said.write_text(rule.said(PARK.schema))
        path = said.with_suffix(".wasm")
        if core.command("compile", [str(rule.file), str(said), str(path), str(rule.times)]):
            raise AssertionError(rule.file)
        modules.append(path)
    return modules


Answers = Counter[tuple[Any, ...]]


def decisions(section: dict[str, Any]) -> Answers:
    assert not section.get("stopped"), section["stopped"]
    result: Answers = Counter(("pass", k) for k in section["passed"])
    for item in section["findings"]:
        result["finding", item["key"], item["measured"], item["unit"], item.get("bound")] += 1
    for item in section["gaps"]:
        result["gap", item["key"], item["reason"], item["about"]] += 1
    return result


class Hosts:
    def __init__(self, rules: list[Loaded], paths: list[Path], page: subprocess.Popen[str], judge: Path) -> None:
        self.judge = judge
        self.paths = paths
        self.page = page
        self.judges = [Judge(PARK.schema, rule) for rule in rules]
        self.split = Pieces(PARK.schema.layout, [p.read_bytes() for p in [*paths, MEASURES]], record_passes=True)
        self.split_count = self.count = 0

    def compare(self, rows: dict[str, Any]) -> Answers:
        self.count += 1
        data = json.dumps(rows, allow_nan=False)
        path = OUT / "last.json"
        path.write_text(data)
        cuts = [[0], [0]]
        assert self.page.stdin and self.page.stdout
        self.page.stdin.write(json.dumps(dict(data=data, cuts=cuts)) + "\n")
        self.page.stdin.flush()
        native = subprocess.run(
            [self.judge, "--record-passes", LAYOUT, path, *self.paths, MEASURES],
            capture_output=True,
            text=True,
            timeout=45,
        )
        assert native.returncode in (0, 4), (native.stdout, native.stderr)
        expected = json.loads(native.stdout)
        browser = json.loads(self.page.stdout.readline())
        work = self.split.cut(data, cuts)
        plan = work["plan"]
        self.split_count += int(len(plan["pieces"]) > 1)
        replies = [self.split.work(piece, evidence) for piece, evidence in zip(plan["pieces"], work["rows"])]
        joined = self.split.join(plan, reversed(replies))["report"]
        for other in (joined, browser):
            for section in ("findings", "gaps", "passed", "not_in_data", "tried", "stopped", "missing_tables"):
                assert expected.get(section) == other.get(section), (section, expected.get(section), other.get(section))
        on = Map.of_rows(PARK.schema, rows)
        try:
            answers: Answers = Counter()
            for trial in (False, True):
                section = expected["tried"] if trial else expected
                written = decisions(section)
                python: Answers = Counter()
                columns: Counter[str] = Counter()
                if not trial:
                    python.update(decisions(dict(findings=on.findings, gaps=[], passed=[])))
                for judge in self.judges:
                    if judge.trial == trial:
                        result = judge.all(record_passes=True)
                        python.update(decisions(vars(result)))
                        for (_, name), n in result.not_in_data.items():
                            columns[name] += n
                assert python == written, ("Python only", python - written, "compiled only", written - python)
                assert columns == Counter(section["not_in_data"]), (columns, section["not_in_data"])
                answers.update(written)
            return answers
        finally:
            on.close()


@contextmanager
def hosts(long: bool = False) -> Iterator[Hosts]:
    OUT.mkdir(exist_ok=True, parents=True)
    rules = [*PARK.rules, *generated()]
    paths = compile_rules(rules)
    print(f"Checking {len(rules)} rules", flush=True)
    with subprocess.Popen(
        ["node", "tests/hunt/page.mjs", ENGINE, LAYOUT, MEASURES, *paths],
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as node:
        try:
            runner = Hosts(rules, paths, node, Path("target") / ("release" if long else "debug") / "lox-judge")
            try:
                yield runner
            finally:
                for judge in runner.judges:
                    judge.close()
        finally:
            if node.stdin:
                node.stdin.close()
