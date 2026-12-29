"""Exercise the release gates without a GitHub token, network, tags or uploads."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import shutil
import subprocess
from email.message import Message
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import pytest

ROOT = Path(__file__).resolve().parents[1]


def script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / ".github" / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review = script("review")
registry = script("registry")
version = script("version")


def test_release_versions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for file, _ in version.FILES:
        Path(file).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / file, file)
    version.main("set", "1.2.3")
    version.main("check", "v1.2.3")
    for path in ("README.md", "page/README.md", "loxodrome/README.md"):
        assert "loxodrome==1.2.3" in Path(path).read_text()
    for path in ("Cargo.lock", "uv.lock", "page/README.md"):
        original = Path(path).read_text()
        Path(path).write_text(original.replace("1.2.3", "1.2.4"))
        with pytest.raises(SystemExit, match=path):
            version.main("check", "v1.2.3")
        Path(path).write_text(original)
    for bad in ("1.2", "1.2.03", "v1.2.3rc1", "vv1.2.3"):
        with pytest.raises(SystemExit):
            version.main("set", bad)


def test_only_latest_main_ci_attempt_qualifies() -> None:
    sha = "1" * 40
    passed = {"head_sha": sha, "status": "completed", "conclusion": "success"}
    run = dict(
        passed,
        id=61,
        run_attempt=2,
        event="push",
        head_branch="main",
        path=".github/workflows/ci.yml",
        head_repository={"full_name": review.REPO},
        html_url="run",
    )
    job = dict(passed, name="ci-passed")
    jobs = {"total_count": 1, "jobs": [job]}
    api = Mock(side_effect=[{"workflow_runs": [run]}, jobs])
    with patch.object(review, "_api", api):
        review.check_ci(sha)
    assert f"ci.yml/runs?branch=main&event=push&head_sha={sha}" in api.call_args_list[0].args[0]
    assert "runs/61/attempts/2/jobs" in api.call_args_list[1].args[0]

    for invalid in (
        [],
        [dict(run, event="pull_request")],
        [dict(run, head_branch="other")],
        [dict(run, path="other.yml")],
        [dict(run, head_sha="other")],
        [dict(run, conclusion="failure"), run],
    ):
        with patch.object(review, "_api", return_value={"workflow_runs": invalid}), pytest.raises(SystemExit):
            review.check_ci(sha)
    for wrong in (
        [],
        [dict(job, head_sha="other")],
        [dict(job, name="test")],
        [job, job],
        [dict(job, status="in_progress")],
        [dict(job, conclusion="skipped")],
        [dict(job, conclusion="failure")],
    ):
        with (
            patch.object(
                review, "_api", side_effect=[{"workflow_runs": [run]}, {"total_count": len(wrong), "jobs": wrong}]
            ),
            pytest.raises(SystemExit),
        ):
            review.check_ci(sha)


def test_owner_and_environment_both_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER_ID", "10")
    monkeypatch.setenv("GITHUB_RUN_ID", "27")
    pypi = {"name": "pypi", "id": 8}
    owner = {"id": 10}
    user = {"type": "User", "reviewer": owner}
    rule = {"type": "required_reviewers", "reviewers": [user]}
    environment = dict(pypi, protection_rules=[rule])
    approved = {"user": owner, "state": "approved", "environments": [pypi]}
    with patch.object(review, "_api", side_effect=[environment, [approved]]) as api:
        review.approved("pypi")
        api.assert_called_with("actions/runs/27/approvals")
    for rules in (
        [],
        [dict(rule, reviewers=[])],
        [dict(rule, reviewers=[user, user])],
        [dict(rule, reviewers=[dict(user, type="Team")])],
    ):
        with patch.object(review, "_api", return_value=dict(pypi, protection_rules=rules)), pytest.raises(SystemExit):
            review.approved("pypi")
    for reviews in (
        [],
        [dict(approved, user={"id": 11})],
        [dict(approved, state="rejected")],
        [dict(approved, environments=[dict(pypi, id=9)])],
        [dict(approved, environments=[dict(pypi, name="npm")])],
    ):
        with patch.object(review, "_api", side_effect=[environment, reviews]), pytest.raises(SystemExit):
            review.approved("pypi")


def artifact(folder: str, filename: str) -> Path:
    path = Path("tested", folder, filename)
    path.parent.mkdir(parents=True)
    path.write_bytes(filename.encode())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_name("SHA256SUMS").write_text(f"{digest}  {filename}\n")
    return path


def test_partial_pypi_and_changed_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for target, platform in [
        ("x86_64-unknown-linux-gnu", "manylinux_2_28_x86_64"),
        ("aarch64-unknown-linux-gnu", "manylinux_2_28_aarch64"),
        ("aarch64-apple-darwin", "macosx_11_0_arm64"),
    ]:
        for abi, tag in [("cp310", "cp310-cp310"), ("abi3", "cp311-abi3")]:
            artifact(f"wheels-{target}-{abi}", f"loxodrome-1.2.3-{tag}-{platform}.whl")
    expected = registry.wheels("1.2.3")
    assert len(expected) == 6
    urls = [{"filename": p.name, "digests": {"sha256": digest}, "yanked": False} for p, digest in expected.items()]
    data = {"info": {"name": "loxodrome", "version": "1.2.3"}, "urls": urls}
    with patch.object(registry, "_get", return_value=None):
        assert registry.missing_wheels("1.2.3", expected) == list(expected)
    with patch.object(registry, "_get", return_value=data):
        assert not registry.missing_wheels("1.2.3", expected)
        urls.pop()
        assert registry.missing_wheels("1.2.3", expected) == list(expected)[-1:]
        with patch.object(registry.time, "sleep"), pytest.raises(SystemExit, match="six"):
            registry._wait_for_pypi("1.2.3", expected)
        urls[0]["yanked"] = True
        with pytest.raises(SystemExit, match="Yanked"):
            registry.missing_wheels("1.2.3", expected)
        urls[0].update(yanked=False, digests={"sha256": "different"})
        with pytest.raises(SystemExit, match="different"):
            registry.missing_wheels("1.2.3", expected)
    with pytest.raises(SystemExit):
        registry.wheels("1.2.4")
    wheel = next(iter(expected))
    wheel.write_bytes(b"changed")
    with pytest.raises(SystemExit, match="changed"):
        registry.wheels("1.2.3")
    wheel.unlink()
    with pytest.raises(SystemExit):
        registry.wheels("1.2.3")


def test_npm_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    path = artifact("npm-local", "eddieland-loxodrome-1.2.3.tgz")
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()
    data = {"name": "@eddieland/loxodrome", "version": "1.2.3", "dist": {"integrity": integrity}}
    with patch.object(registry, "_get", side_effect=[None, data, dict(data, dist={"integrity": "wrong"})]):
        assert registry.missing_npm("1.2.3")
        assert not registry.missing_npm("1.2.3")
        with pytest.raises(SystemExit, match="Different"):
            registry.missing_npm("1.2.3")


def test_only_a_404_means_missing() -> None:
    for status in (403, 404, 429, 500):
        error = HTTPError("https://example.org", status, "test", Message(), None)
        with patch.object(registry, "urlopen", side_effect=error):
            if status == 404:
                assert registry._get(error.url) is None
            else:
                with pytest.raises(HTTPError):
                    registry._get(error.url)


def test_crates_guard_and_independent_versions() -> None:
    rs = {"name": "loxodrome-rs", "version": "1.2.3", "publish": None}
    rules: dict[str, object] = {"name": "loxodrome-rules", "version": "0.0.1", "publish": []}
    metadata = {"packages": [rs, rules]}
    found = {"version": {"crate": "loxodrome-rs", "num": "1.2.3", "yanked": False}}
    with (
        patch.object(subprocess, "check_output", return_value=json.dumps(metadata)),
        patch.object(registry, "_get", return_value=found),
        pytest.raises(SystemExit, match="forbids"),
    ):
        registry.missing_crates()
    rules["publish"] = None
    with (
        patch.object(subprocess, "check_output", return_value=json.dumps(metadata)),
        patch.object(registry, "_get", side_effect=[found, None]) as lookup,
    ):
        assert registry.missing_crates() == {"rs": False, "rules": True}
        assert lookup.call_args.args[0].endswith("/loxodrome-rules/0.0.1")
