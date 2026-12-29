"""Exercise the release gates without a GitHub token, network, tags or uploads."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import runpy
import shutil
import subprocess
import sys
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


def version_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for file, _ in version.FILES:
        Path(file).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / file, file)
    version.main("set", "1.2.3")


def test_release_versions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    version_files(tmp_path, monkeypatch)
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
    path = Path("tested", "1-" + folder, filename)
    path.parent.mkdir(parents=True)
    path.write_bytes(filename.encode())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_name("SHA256SUMS").write_text(f"{digest}  {filename}\n")
    return path


def test_partial_pypi_and_changed_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PACKAGE_ATTEMPT", "1")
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
    monkeypatch.setenv("PACKAGE_ATTEMPT", "1")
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


def test_latest_rejection_stops_upload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER_ID", "10")
    monkeypatch.setenv("GITHUB_RUN_ID", "27")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    owner = {"id": 10}
    env = {"id": 8, "name": "pypi"}
    rule = {"type": "required_reviewers", "reviewers": [{"type": "User", "reviewer": owner}]}
    environment = dict(env, protection_rules=[rule])
    yes = {"user": owner, "state": "approved", "environments": [env]}
    no = dict(yes, state="rejected")
    # The API promises neither ordering nor an attempt number. Ambiguous history must stop.
    for answers in ([yes, no], [no, yes]):
        with patch.object(review, "_api", side_effect=[environment, answers]), pytest.raises(SystemExit):
            review.approved("pypi")
    other = dict(no, environments=[{"id": 9, "name": "npm"}])
    with patch.object(review, "_api", side_effect=[environment, [yes, other, yes]]):
        review.approved("pypi")


def test_only_the_original_published_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    tag = "v1.2.3"
    original = dict(
        id=42,
        tag_name=tag,
        draft=False,
        prerelease=False,
        published_at="then",
        updated_at="then",
        target_commitish=sha,
        name=tag,
        body="notes",
    )
    event = tmp_path / "event.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", review.REPO)
    monkeypatch.setenv("GITHUB_SHA", sha)
    monkeypatch.setenv("GITHUB_REF", f"refs/tags/{tag}")
    monkeypatch.setenv("GITHUB_REF_NAME", tag)
    event.write_text(json.dumps({"action": "published", "release": original}))
    commit = {"object": {"type": "commit", "sha": sha}}
    annotation = {"object": {"type": "tag", "sha": "b" * 40}}
    with patch.object(review, "_api", side_effect=[original, annotation, commit]) as api:
        review.live_release()
        assert [call.args[0] for call in api.call_args_list] == [
            "releases/42",
            f"git/ref/tags/{tag}",
            "git/tags/" + "b" * 40,
        ]
    for change in (
        {"draft": True},
        {"prerelease": True},
        {"tag_name": "v1.2.4"},
        {"id": 43},
        {"updated_at": "now"},
        {"body": "edited"},
        {"published_at": None},
        {"target_commitish": "other"},
    ):
        with patch.object(review, "_api", side_effect=[dict(original, **change), commit]), pytest.raises(SystemExit):
            review.live_release()
    with (
        patch.object(review, "_api", side_effect=[original, {"object": {"type": "commit", "sha": "moved"}}]),
        pytest.raises(SystemExit),
    ):
        review.live_release()
    with (
        patch.object(review, "_api", side_effect=subprocess.CalledProcessError(1, "gh")),
        pytest.raises(subprocess.CalledProcessError),
    ):
        review.live_release()
    for change in (
        {"prerelease": True},
        {"draft": True},
        {"tag_name": "vv1.2.3"},
        {"tag_name": "1.2.3"},
        {"tag_name": "v1.2.03"},
        {"tag_name": "v1.2.3-rc.1"},
        {"tag_name": "v1.2.3+test"},
    ):
        bad = dict(original, **change)
        monkeypatch.setenv("GITHUB_REF", f"refs/tags/{bad['tag_name']}")
        monkeypatch.setenv("GITHUB_REF_NAME", str(bad["tag_name"]))
        event.write_text(json.dumps({"action": "published", "release": bad}))
        with patch.object(review, "_api", side_effect=[bad, commit]), pytest.raises(SystemExit):
            review.live_release()


def test_check_both_registries_before_releasing() -> None:
    pypi = {"releases": {"0.1.9": ["file"], "0.1.10": ["file"]}}
    npm = {"dist-tags": {"latest": "0.1.8"}, "versions": {"0.1.11": {}, "0.2.0-rc.1": {}}}
    with patch.object(registry, "_get", side_effect=[pypi, npm]):
        registry.check_order("0.1.11")
    for candidate, newer in [("0.1.9", "PyPI"), ("0.1.10", "npm")]:
        with patch.object(registry, "_get", side_effect=[pypi, npm]), pytest.raises(SystemExit, match=newer):
            registry.check_order(candidate)
    with patch.object(registry, "_get", return_value=None), pytest.raises(SystemExit):
        registry.check_order("0.1.11")


def test_foreign_pypi_upload_stops_even_a_complete_release() -> None:
    wheels = {Path(f"tested-{i}.whl"): str(i) for i in range(6)}
    files = [{"filename": p.name, "digests": {"sha256": digest}, "yanked": False} for p, digest in wheels.items()]
    data = {"info": {"name": "loxodrome", "version": "1.2.3"}, "urls": files}
    files.append({"filename": "extra.whl", "digests": {"sha256": "extra"}, "yanked": False})
    with patch.object(registry, "_get", return_value=data), pytest.raises(SystemExit, match="extra.whl"):
        registry.missing_wheels("1.2.3", wheels)


def test_restore_one_complete_attempt_or_build_everything() -> None:
    names = [f"wheels-{target}-{abi}" for target in registry.PLATFORMS for abi in registry.ABIS] + ["npm-local"]
    saved = [{"name": "1-" + name, "expired": False} for name in names]
    assert registry.select_attempt(2, saved) == 1
    for lost in range(7):
        partial = [row for i, row in enumerate(saved) if i != lost]
        assert registry.select_attempt(2, partial) == 2
        assert registry.select_attempt(2, partial + [dict(saved[lost], expired=True)]) == 2
        assert registry.select_attempt(3, partial + [{"name": "2-" + names[lost], "expired": False}]) == 3


def test_release_workflow_guards() -> None:
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    concurrency = workflow.split("concurrency:", 1)[1].split("\n\n", 1)[0]
    assert "github.ref" not in concurrency and "cancel-in-progress: false" in concurrency
    assert "review.py ci" in workflow and "registry.py plan" in workflow
    matrix = workflow.split("  wheels:\n")[1].split("\n  packages:")[0]
    assert "download-artifact@" not in matrix
    assert "github.run_attempt" in matrix and "steps.build.outputs.restored" not in matrix
    for publisher, upload in (
        ("pypi", "uses: pypa/gh-action-pypi-publish@"),
        ("npm", "npm publish "),
        ("crates-io", "cargo publish --locked -p loxodrome-rs"),
        ("crates-io", "cargo publish --locked -p loxodrome-rules"),
    ):
        assert workflow.count(upload) == 1
        before = workflow.split(upload, 1)[0]
        previous_step = before.rsplit("      - name:", 2)[1]
        assert f"review.py {publisher}" in previous_step


def test_no_rebuild_over_an_expired_partial_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    monkeypatch.setenv("GITHUB_RUN_ID", "27")
    monkeypatch.setenv("GITHUB_REPOSITORY", review.REPO)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "release")
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    with patch.object(subprocess, "check_output", return_value="[]"):
        with patch.object(registry, "_get", return_value={"urls": ["wheel"]}), pytest.raises(SystemExit, match="patch"):
            registry._plan()
        assert not output.exists()
        with patch.object(registry, "_get", return_value=None):
            registry._plan()
        assert output.read_text() == "attempt=2\n"


def test_version_checked_again_after_approval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    version_files(tmp_path, monkeypatch)
    Path("page/package.json").write_text('  "version": "1.2.4"')
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER_ID", "10")
    monkeypatch.setenv("GITHUB_RUN_ID", "27")
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    monkeypatch.setitem(sys.modules, "version", version)
    monkeypatch.setitem(sys.modules, "registry", registry)
    owner = {"id": 10}
    rule = {"type": "required_reviewers", "reviewers": [{"type": "User", "reviewer": owner}]}
    for name in ("pypi", "npm", "crates-io"):
        env = {"name": name, "id": 123}
        replies = [dict(env, protection_rules=[rule]), [{"state": "approved", "user": owner, "environments": [env]}]]
        monkeypatch.setattr(sys, "argv", ["review.py", name])
        with (
            patch.object(subprocess, "check_output", side_effect=list(map(json.dumps, replies))),
            pytest.raises(SystemExit, match="page/package.json"),
        ):
            runpy.run_path(str(ROOT / ".github/scripts/review.py"), run_name="__main__")
