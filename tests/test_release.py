"""Exercise the release gates without a GitHub token, network, tags or uploads."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import runpy
import shutil
import subprocess
import sys
import tomllib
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


def members() -> list[str]:
    folders: list[str] = tomllib.loads((ROOT / "Cargo.toml").read_text())["workspace"]["members"]
    return folders


def version_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    manifests = [f"{folder}/Cargo.toml" for folder in members()]
    for file in ["Cargo.lock", *manifests, *(file for file, _ in version.FILES)]:
        Path(file).parent.mkdir(parents=True, exist_ok=True)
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


def test_every_crate_takes_the_version_of_the_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    version_files(tmp_path, monkeypatch)
    lock = Path("Cargo.lock").read_text()
    local = [one["version"] for one in tomllib.loads(lock)["package"] if "source" not in one]
    assert local == ["1.2.3"] * len(members())
    for folder in members():
        manifest = Path(folder, "Cargo.toml")
        original = manifest.read_text()
        for own in ('version = "1.2.3"\n', ""):
            manifest.write_text(original.replace("version.workspace = true\n", own))
            for what in ("set", "check"):
                with pytest.raises(SystemExit, match=f"{folder}/Cargo.toml"):
                    version.main(what, "1.2.3")
        manifest.write_text(original)
    version.main("check", "1.2.3")


def test_only_latest_main_ci_attempt_qualifies() -> None:
    # GitHub REST "List workflow runs for a workflow", adapted to a successful main push here.
    sha = "acb5820ced9479c074f688cc328bf03f341a511d"
    passed = {"head_sha": sha, "status": "completed", "conclusion": "success"}
    run = dict(
        passed,
        id=30433642,
        run_attempt=1,
        event="push",
        head_branch="main",
        path=".github/workflows/ci.yml",
        head_repository={"full_name": review.REPO},
        html_url="run",
    )
    job = dict(passed, name="ci-passed")
    jobs = {"total_count": 1, "jobs": [job]}
    for suffix, attempt in (("@main", 1), ("", 2), ("@refs/heads/main", 3)):
        record = dict(run, path=f".github/workflows/ci.yml{suffix}", run_attempt=attempt)
        api = Mock(side_effect=[{"workflow_runs": [record]}, jobs])
        with patch.object(review, "_api", api):
            review.check_ci(sha)
        assert f"ci.yml/runs?branch=main&event=push&head_sha={sha}" in api.call_args_list[0].args[0]
        assert f"runs/30433642/attempts/{attempt}/jobs" in api.call_args_list[1].args[0]

    for invalid in (
        [],
        [dict(run, event="pull_request")],
        [dict(run, head_branch="other")],
        [dict(run, path="other.yml@main")],
        [dict(run, path=".github/workflows/ci.yml@other")],
        [{k: v for k, v in run.items() if k != "run_attempt"}],
        [dict(run, head_sha="other")],
        [dict(run, conclusion="failure"), run],
    ):
        with patch.object(review, "_api", return_value={"workflow_runs": invalid}), pytest.raises(SystemExit):
            review.check_ci(sha)
    for wrong in (
        [],
        [dict(job, head_sha="other")],
        [{"name": "ci-passed"}],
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


def test_only_the_environment_rule_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    # The organisation owns the repository. Comparing with it once refused the right person.
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER_ID", "117122522")
    user = {"type": "User", "reviewer": {"login": "eddie-on-gh", "id": 3201057}}
    rule = {"type": "required_reviewers", "reviewers": [user]}
    env = {"name": "pypi", "protection_rules": [rule]}
    with patch.object(review, "_api", return_value=env) as api:
        review.check_reviewer("pypi")
        api.assert_called_once_with("environments/pypi")
    for rules in (
        [],
        [dict(rule, reviewers=[])],
        [dict(rule, reviewers=[user, user])],
        [dict(rule, reviewers=[dict(user, type="Team")])],
        [dict(rule, reviewers=[dict(user, reviewer={"id": 11})])],
        [dict(rule, reviewers=[dict(user, reviewer={"login": "eddieland", "id": 117122522})])],
        [{"type": "required_reviewers"}],
        [dict(rule, reviewers=[{"type": "User"}])],
    ):
        with patch.object(review, "_api", return_value=dict(env, protection_rules=rules)), pytest.raises(SystemExit):
            review.check_reviewer("pypi")


def artifact(folder: str, filename: str) -> Path:
    path = Path("tested", "1-" + folder, filename)
    path.parent.mkdir(parents=True)
    path.write_bytes(filename.encode())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_name("SHA256SUMS").write_text(f"{digest}  {filename}\n")
    return path


def make_wheels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PACKAGE_ATTEMPT", "1")
    for target, platform in [
        ("x86_64-unknown-linux-gnu", "manylinux_2_28_x86_64"),
        ("aarch64-unknown-linux-gnu", "manylinux_2_28_aarch64"),
        ("aarch64-apple-darwin", "macosx_11_0_arm64"),
    ]:
        artifact(f"wheels-{target}", f"loxodrome-1.2.3-cp312-abi3-{platform}.whl")


@pytest.mark.parametrize("integrity", ["different", "missing", "matching", "unpublished"])
def test_check_npm_before_pypi_staging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, integrity: str) -> None:
    make_wheels(tmp_path, monkeypatch)
    tarball = artifact("npm-local", "eddieland-loxodrome-1.2.3.tgz")
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    monkeypatch.setenv("GITHUB_OUTPUT", "output")
    monkeypatch.setattr(sys, "argv", ["registry.py", "pypi"])
    digest = "sha512-" + base64.b64encode(hashlib.sha512(tarball.read_bytes()).digest()).decode()

    missing = HTTPError("https://example.org", 404, "missing", Message(), None)
    dist = {"integrity": digest if integrity == "matching" else "sha512-other"}
    data = {"name": "@eddieland/loxodrome", "version": "1.2.3", "dist": {} if integrity == "missing" else dist}
    npm = missing if integrity == "unpublished" else io.BytesIO(json.dumps(data).encode())
    script_path = str(ROOT / ".github/scripts/registry.py")
    with patch("urllib.request.urlopen", side_effect=[npm, missing]) as request:
        if integrity in ("matching", "unpublished"):
            runpy.run_path(script_path, run_name="__main__")
            assert len(list(Path("dist").glob("*.whl"))) == 3
        else:
            with pytest.raises(SystemExit, match="npm"):
                runpy.run_path(script_path, run_name="__main__")
            assert not Path("dist").exists() and not Path("output").exists()
        assert request.call_args_list[0].args[0].full_url == f"{registry.NPM}/1.2.3"


def test_partial_pypi_and_changed_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make_wheels(tmp_path, monkeypatch)
    expected = registry.wheels("1.2.3")
    assert len(expected) == 3
    urls = [{"filename": p.name, "digests": {"sha256": digest}, "yanked": False} for p, digest in expected.items()]
    data = {"info": {"name": "loxodrome", "version": "1.2.3"}, "urls": urls}
    with patch.object(registry, "_get", return_value=None):
        assert registry.missing_wheels("1.2.3", expected) == list(expected)
    with patch.object(registry, "_get", return_value={"info": data["info"]}), pytest.raises(SystemExit, match="PyPI"):
        registry.missing_wheels("1.2.3", expected)
    with patch.object(registry, "_get", return_value=data):
        assert not registry.missing_wheels("1.2.3", expected)
        urls.pop()
        assert registry.missing_wheels("1.2.3", expected) == list(expected)[-1:]
        with patch.object(registry.time, "sleep"), pytest.raises(SystemExit, match="three"):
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


def test_crates_guard() -> None:
    rs = {"name": "loxodrome-rs", "version": "1.2.3", "publish": None}
    rules: dict[str, object] = {"name": "loxodrome-rules", "version": "1.2.3", "publish": []}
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
        patch.object(registry, "_get", return_value={}),
        pytest.raises(SystemExit, match="loxodrome-rs"),
    ):
        registry.missing_crates()
    with (
        patch.object(subprocess, "check_output", return_value=json.dumps(metadata)),
        patch.object(registry, "_get", side_effect=[found, None]) as lookup,
    ):
        assert registry.missing_crates() == {"rs": False, "rules": True}
        assert lookup.call_args.args[0].endswith("/loxodrome-rules/1.2.3")


def test_only_the_original_published_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    # Fields from GitHub REST "Get a release". Its example omits updated_at.
    tag = "v1.0.0"
    live = dict(
        id=1,
        tag_name=tag,
        draft=False,
        prerelease=False,
        published_at="2013-02-27T19:35:32Z",
        target_commitish="master",
        name=tag,
        body="Description of the release",
    )
    original = dict(live, updated_at="2013-02-27T19:35:32Z")
    event = tmp_path / "event.json"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_REPOSITORY", review.REPO)
    monkeypatch.setenv("GITHUB_SHA", sha)
    monkeypatch.setenv("GITHUB_REF", f"refs/tags/{tag}")
    monkeypatch.setenv("GITHUB_REF_NAME", tag)
    event.write_text(json.dumps({"action": "published", "release": original}))
    commit = {"object": {"type": "commit", "sha": sha}}
    annotation = {"object": {"type": "tag", "sha": "b" * 40}}
    with (
        patch.object(review, "_api", side_effect=[live, {"object": {"type": "commit"}}]),
        pytest.raises(SystemExit, match="commit"),
    ):
        review.live_release()
    with patch.object(review, "_api", side_effect=[original, annotation, commit]) as api:
        review.live_release()
        assert [call.args[0] for call in api.call_args_list] == [
            "releases/1",
            f"git/ref/tags/{tag}",
            "git/tags/" + "b" * 40,
        ]
    for answer in (live, original):
        with patch.object(review, "_api", side_effect=[answer, commit]):
            review.live_release()
    with (
        patch.object(review, "_api", side_effect=[dict(live, body="edited"), commit]),
        pytest.raises(SystemExit, match="changed"),
    ):
        review.live_release()
    for key in ("id", "tag_name", "prerelease", "target_commitish", "published_at"):
        incomplete = {k: v for k, v in live.items() if k != key}
        with patch.object(review, "_api", side_effect=[incomplete, commit]), pytest.raises(SystemExit, match=key):
            review.live_release()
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
    wheels = {Path(f"tested-{i}.whl"): str(i) for i in range(3)}
    files = [{"filename": p.name, "digests": {"sha256": digest}, "yanked": False} for p, digest in wheels.items()]
    data = {"info": {"name": "loxodrome", "version": "1.2.3"}, "urls": files}
    files.append({"filename": "extra.whl", "digests": {"sha256": "extra"}, "yanked": False})
    with patch.object(registry, "_get", return_value=data), pytest.raises(SystemExit, match="extra.whl"):
        registry.missing_wheels("1.2.3", wheels)


def test_restore_one_complete_attempt_or_build_everything() -> None:
    names = [f"wheels-{target}" for target in registry.PLATFORMS] + ["npm-local"]
    saved = [{"name": "1-" + name, "expired": False} for name in names]
    assert registry.select_attempt(2, saved) == 1
    with pytest.raises(SystemExit, match="artifact"):
        registry.select_attempt(2, [{"name": "1-npm-local"}])
    for lost in range(4):
        partial = [row for i, row in enumerate(saved) if i != lost]
        assert registry.select_attempt(2, partial) == 2
        assert registry.select_attempt(2, partial + [dict(saved[lost], expired=True)]) == 2
        assert registry.select_attempt(3, partial + [{"name": "2-" + names[lost], "expired": False}]) == 3


def test_release_workflow_guards() -> None:
    workflow = (ROOT / ".github/workflows/release.yml").read_text()
    concurrency = workflow.split("concurrency:", 1)[1].split("\n\n", 1)[0]
    assert "github.ref" not in concurrency and "cancel-in-progress: false" in concurrency
    assert "review.py ci" in workflow and "registry.py plan" in workflow
    # A rehearsal has to notice a wrong reviewer, so this step has no condition.
    assert "one reviewer\n        env:" in workflow.split("  wheels:\n")[0]
    matrix = workflow.split("  wheels:\n")[1].split("\n  packages:")[0]
    assert "download-artifact@" not in matrix
    assert "github.run_attempt" in matrix and "steps.build.outputs.restored" not in matrix
    # The publishers check out only what the version check reads.
    sparse = workflow.split("sparse-checkout: |\n", 1)[1].split("\n\n", 1)[0].split()
    assert "Cargo.toml" in sparse  # in every folder
    assert {f"/{file}" for file, _ in version.FILES if file != "Cargo.toml"} | {"/Cargo.lock"} <= set(sparse)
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
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    monkeypatch.setitem(sys.modules, "version", version)
    monkeypatch.setitem(sys.modules, "registry", registry)
    owner = {"id": 3201057}
    rule = {"type": "required_reviewers", "reviewers": [{"type": "User", "reviewer": owner}]}
    for name in ("pypi", "npm", "crates-io"):
        env = {"name": name, "id": 123}
        environment = dict(env, protection_rules=[rule])
        monkeypatch.setattr(sys, "argv", ["review.py", name])
        with (
            patch.object(subprocess, "check_output", return_value=json.dumps(environment)),
            pytest.raises(SystemExit, match="page/package.json"),
        ):
            runpy.run_path(str(ROOT / ".github/scripts/review.py"), run_name="__main__")
