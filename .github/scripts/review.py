"""Require evidence from GitHub before building a release or publishing a package."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = "eddieland/loxodrome-rs"
# The owner of the repository is an organisation, and only a person can approve.
REVIEWER = ("eddie-on-gh", 3201057)


def live_release() -> None:
    """Match the published event to the release by ID and the live tag to the build SHA."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    original = event.get("release") or {}
    tag = original.get("tag_name") or ""
    if (
        os.environ["GITHUB_REPOSITORY"] != REPO
        or event.get("action") != "published"
        or not original.get("id")
        or original.get("draft") is not False
        or original.get("prerelease") is not False
        or not original.get("published_at")
        or not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", tag)
        or os.environ["GITHUB_REF"] != f"refs/tags/{tag}"
        or os.environ["GITHUB_REF_NAME"] != tag
    ):
        sys.exit("Publish a stable release with a tag such as v1.2.3.")

    live = _api(f"releases/{original['id']}")
    fields = ["id", "tag_name", "target_commitish", "draft", "prerelease", "published_at", "name", "body"]
    if "updated_at" in original and "updated_at" in live:
        fields.append("updated_at")
    for key in fields:
        if key not in original or key not in live:
            sys.exit(f"GitHub omitted {key} for release {tag}.")
        if live[key] != original[key]:
            sys.exit(f"Release {tag} changed after publication. Stop and check it on GitHub.")
    target = _api(f"git/ref/tags/{tag}").get("object") or {}
    if target.get("type") == "tag" and target.get("sha"):  # Annotated tag
        target = _api(f"git/tags/{target['sha']}").get("object") or {}
    if target.get("type") != "commit" or target.get("sha") != os.environ["GITHUB_SHA"]:
        sys.exit(f"Tag {tag} no longer points to the release commit.")


def check_ci(sha: str) -> None:
    """Check the latest push, including its latest attempt, without filtering out failures."""
    runs = _api(f"actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1")
    if not runs.get("workflow_runs"):
        sys.exit(f"No ci.yml push on main for {sha}. Wait for that commit's CI and re-run this release.")
    run = runs["workflow_runs"][0]
    workflow = ".github/workflows/ci.yml"
    if not (
        (run.get("head_repository") or {}).get("full_name") == REPO
        and run.get("path") in (workflow, f"{workflow}@main", f"{workflow}@refs/heads/main")
        and run.get("head_branch") == "main"
        and run.get("event") == "push"
        and run.get("id")
        and run.get("run_attempt")
        and _passed(run, sha)
    ):
        sys.exit(f"GitHub did not confirm a successful ci.yml push on main for {sha}.")
    attempt = f"actions/runs/{run['id']}/attempts/{run['run_attempt']}"
    page = _api(f"{attempt}/jobs?per_page=100")
    jobs = page.get("jobs") or []
    checks = [job for job in jobs if job.get("name") == "ci-passed"]
    if page.get("total_count") != len(jobs) or len(checks) != 1 or not _passed(checks[0], sha):
        sys.exit(f"Missing or unsuccessful ci-passed on {sha} in {attempt}.")
    print(f"Using ci-passed for {sha} from {attempt}.")


def check_reviewer(name: str) -> None:
    """GitHub enforces approval. Make sure the environment still requires this person alone."""
    environment = _api(f"environments/{name}")
    reviewers = [
        entry
        for rule in environment.get("protection_rules") or []
        if rule.get("type") == "required_reviewers"
        for entry in rule.get("reviewers") or []
    ]
    if (
        environment.get("name") != name
        or len(reviewers) != 1
        or reviewers[0].get("type") != "User"
        or (reviewers[0].get("reviewer") or {}).get("id") != REVIEWER[1]
    ):
        sys.exit(f"Set {REVIEWER[0]} as the sole required reviewer of {name}.")


def _passed(record: dict[str, Any], sha: str) -> bool:
    return (
        record.get("head_sha") == sha and record.get("status") == "completed" and record.get("conclusion") == "success"
    )


def _api(path: str) -> Any:
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"]))


if __name__ == "__main__":
    from registry import check_order
    from version import main as check_version

    match sys.argv[1:]:
        case ["reviewers"]:
            # Also in a rehearsal, so that a wrong setting shows before a release exists.
            check_reviewer("pypi")
            check_reviewer("npm")
            sys.exit()
        case ["ci"]:
            check_ci(os.environ["GITHUB_SHA"])
        case [("pypi" | "npm" | "crates-io") as name]:
            check_reviewer(name)
        case _:
            sys.exit("Choose reviewers, ci, pypi, npm or crates-io")
    tag = os.environ["GITHUB_REF_NAME"]
    check_version("check", tag)
    check_order(tag.removeprefix("v"))
    live_release()
