"""Remove one safeguard at a time in a private source copy. A build failure never counts."""

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

SOURCE = "engine/src/judge/pieces.rs"
WORKER = "engine/src/judge/pieces/replies.rs"
DAMAGE = "damaged_pieces_never_erase_a_job"
LINKS = "one_way_cycle_unknown_incoming_and_budget"
READS = "checking_and_execution_both_catch_unplanned_reads"
SEARCH = "search_results_can_lead_out_of_the_margin"


def main() -> None:
    Path("target").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="target") as temp:
        root = Path(temp).resolve()
        for name in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0"):
            if name and Path(name).is_file():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(name, root / name)
        run(root).check_returncode()

        def remove(path: str, before: str, after: str, test: str = DAMAGE) -> None:
            file = root / path
            text = file.read_text()
            assert text.count(before) == 1, before
            file.write_text(text.replace(before, after))
            result = run(root)
            file.write_text(text)
            failed = f"judge::pieces::tests::{test} ... FAILED"
            if not result.returncode or failed not in result.stdout or "test result: FAILED" not in result.stdout:
                raise AssertionError(f"{before} did not turn {test} red\n{result.stdout}")
            print(f"red without {before}  ({test})", flush=True)

        remove(SOURCE, "x <= p.lat_ndeg", "x < p.lat_ndeg", SEARCH)
        remove(SOURCE, "x <= p.lon_ndeg", "x < p.lon_ndeg", SEARCH)
        remove(
            SOURCE,
            "around(map.ecef(here),",
            "around(&map.ecef(here)[..1],",
            "a_line_through_ten_pieces_meets_another_far_from_every_endpoint",
        )
        remove(
            SOURCE,
            "if let Some(each) = rule.each",
            "if let Some(each) = rule.each.filter(|_| false)",
            "a_list_with_an_unknown_member_never_shrinks",
        )
        remove(
            SOURCE,
            "here == first || !anchored",
            "here == first",
            "a_list_searches_around_each_member_and_follows_parents",
        )
        remove(SOURCE, "!limit &&", "", "a_list_searches_around_each_member_and_follows_parents")
        remove(SOURCE, "search |= part.search;", "", "a_measurement_cannot_hide_a_search")
        remove(SOURCE, "if kind == NOT_HERE", "if false", "a_list_with_an_unknown_member_never_shrinks")
        remove(SOURCE, "while next < rows.len()", "while next < ends", LINKS)
        remove(SOURCE, "if seen.insert(t)", "if seen.insert(t) || true", LINKS)
        remove(SOURCE, "if rows.len() >= self.budget", "if false", LINKS)
        remove(SOURCE, "if !evidence.unknown.is_empty()", "if false", LINKS)
        remove(
            SOURCE,
            "map.silent(k, of)",
            "map.silent(k, of).take(0)",
            "a_reverse_count_needs_evidence_from_missing_and_refused_lines",
        )
        remove(WORKER, "check_links(rule)?;", "checking();", READS)
        remove(WORKER, "!contains(id)", "!contains(id) && false", READS)
        remove(WORKER, "piece.rules != stamp(&rules)", "false")
        remove(WORKER, "piece.tag != piece.signature() {\n    return", "false {\n    return")
        remove(WORKER, "piece.expected.get(id) != Some(&revision)", "false")
        # A repeated row is refused twice, across the snapshot and within a table.
        table = root / "engine/src/map.rs"
        original = table.read_text()
        table.write_text(original.replace("if !new.insert(id) {", "if !new.insert(id) && false {"))
        remove("engine/src/rows.rs", "!edited.insert(**id)", "!edited.insert(**id) && false")
        table.write_text(original)
        remove(WORKER, "job.short(&have)", "job.short(&piece.expected)")
        remove(WORKER, "plan.tag != plan.signature()", "false")
        remove(WORKER, "piece.tag != piece.signature() {\n      return", "false {\n      return")
        remove(WORKER, "receipt.run != piece.run", "false")
        remove(WORKER, "piece.expected.get(id) != Some(v)", "false")
        remove(WORKER, ".short(&receipt.have)", ".short(&piece.expected)")
        remove(
            WORKER,
            "by_owner.insert(receipt.owner, receipt).is_some()",
            "by_owner.insert(receipt.owner, receipt).is_some() && false",
        )
        remove(
            WORKER,
            "answers.insert(answer.ordinal, answer).is_some()",
            "answers.insert(answer.ordinal, answer).is_some() && false",
        )
        remove(WORKER, "a.first != job.first", "false")
        remove(WORKER, "if !answers.is_empty()", "if false")
        remove(WORKER, 'j.gap("missing_piece", j.need.clone())', "j.answer(Status::Passed)")
        remove(WORKER, 'job.gap("missing_reply", vec![])', "job.answer(Status::Passed)")
        remove(WORKER, "jobs.sort_unstable_by_key(|a| a.ordinal);", "")
        run(root).check_returncode()


def run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "cargo",
            "test",
            "--offline",
            "--locked",
            "-p",
            "loxodrome-engine",
            "--lib",
            "judge::pieces::tests",
            "--",
            "--test-threads=1",
        ],
        cwd=root,
        env={**os.environ, "CARGO_TARGET_DIR": str(Path("target/controls").resolve())},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


if __name__ == "__main__":
    main()
