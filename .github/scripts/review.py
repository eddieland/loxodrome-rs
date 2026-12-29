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


def live_release() -> None:
    """Match the published event to the release by ID and the live tag to the build SHA."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    original = event["release"]
    tag = original["tag_name"]
    if (
        os.environ["GITHUB_REPOSITORY"] != REPO
        or event["action"] != "published"
        or original["draft"] is not False
        or original["prerelease"] is not False
        or not original["published_at"]
        or not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", tag)
        or os.environ["GITHUB_REF"] != f"refs/tags/{tag}"
        or os.environ["GITHUB_REF_NAME"] != tag
    ):
        sys.exit("Publish a stable release with a tag such as v1.2.3.")

    live = _api(f"releases/{original['id']}")
    fields = ("id", "tag_name", "target_commitish", "draft", "prerelease", "published_at", "updated_at", "name", "body")
    if any(live[key] != original[key] for key in fields):
        sys.exit(f"Release {tag} changed after publication. Stop and check it on GitHub.")
    target = _api(f"git/ref/tags/{tag}")["object"]
    if target["type"] == "tag":  # Annotated tag
        target = _api(f"git/tags/{target['sha']}")["object"]
    if target["type"] != "commit" or target["sha"] != os.environ["GITHUB_SHA"]:
        sys.exit(f"Tag {tag} no longer points to the release commit.")


def check_ci(sha: str) -> None:
    """Check the latest push, including its latest attempt, without filtering out failures."""
    runs = _api(f"actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1")
    if not runs["workflow_runs"]:
        sys.exit(f"No ci.yml push on main for {sha}. Wait for that commit's CI and re-run this release.")
    run = runs["workflow_runs"][0]
    if not (
        run["head_repository"]["full_name"] == REPO
        and run["path"] == ".github/workflows/ci.yml"
        and run["head_branch"] == "main"
        and run["event"] == "push"
        and _passed(run, sha)
    ):
        sys.exit(f"Expected a successful ci.yml push on main for {sha}, got {run['html_url']}")
    attempt = f"actions/runs/{run['id']}/attempts/{run['run_attempt']}"
    page = _api(f"{attempt}/jobs?per_page=100")
    jobs = [job for job in page["jobs"] if job["name"] == "ci-passed"]
    if page["total_count"] != len(page["jobs"]) or len(jobs) != 1 or not _passed(jobs[0], sha):
        sys.exit(f"Missing or unsuccessful ci-passed on {sha} in {run['html_url']}")
    print(f"Using ci-passed for {sha} from {run['html_url']} attempt {run['run_attempt']}")


def approved(name: str) -> None:
    """An unprotected environment starts automatically. Require the rule and the actual review."""
    environment = _api(f"environments/{name}")
    owner = int(os.environ["GITHUB_REPOSITORY_OWNER_ID"])
    reviewers = [
        entry
        for rule in environment["protection_rules"]
        if rule["type"] == "required_reviewers"
        for entry in rule["reviewers"]
    ]
    if (
        environment["name"] != name
        or len(reviewers) != 1
        or reviewers[0]["type"] != "User"
        or reviewers[0]["reviewer"]["id"] != owner
    ):
        sys.exit(f"Set eddieland as the sole required reviewer of {name}")
    reviews = _api(f"actions/runs/{os.environ['GITHUB_RUN_ID']}/approvals")
    # GitHub exposes run history without attempt IDs, timestamps or a guaranteed order.
    # The protected environment prompts per attempt. Never let a past yes mask a rejection.
    answers = [
        review
        for review in reviews
        if any(env["id"] == environment["id"] and env["name"] == name for env in review["environments"])
    ]
    if not answers or any(answer["state"] != "approved" or answer["user"]["id"] != owner for answer in answers):
        sys.exit(f"Missing or conflicting approval by eddieland for {name} in this run")


def _passed(record: dict[str, Any], sha: str) -> bool:
    return bool(record["head_sha"] == sha and record["status"] == "completed" and record["conclusion"] == "success")


def _api(path: str) -> Any:
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"]))


if __name__ == "__main__":
    from registry import check_order
    from version import main as check_version

    match sys.argv[1:]:
        case ["ci"]:
            check_ci(os.environ["GITHUB_SHA"])
        case [("pypi" | "npm" | "crates-io") as name]:
            approved(name)
        case _:
            sys.exit("Choose ci, pypi, npm or crates-io")
    tag = os.environ["GITHUB_REF_NAME"]
    check_version("check", tag)
    check_order(tag.removeprefix("v"))
    live_release()
