# Release loxodrome

<details>
<summary>Set up trusted publishing once, before the first run</summary>

Restrict `pypi` and `npm` to `v*` tags. Require eddie-on-gh alone, allow self-review and disable bypass. Verify PyPI trusts `eddieland/loxodrome-rs`, `release.yml`, environment `pypi`. Never approve the old `v0.1.0` workflow.

Use npm 11.21.3, two-factor authentication and `npm login`. **Only if `npm view @eddieland/loxodrome` returns E404** and the name is free, verify Python 0.1.0 on PyPI and download that release’s tested `npm-local` tarball. Repeat this command without `--dry-run` only if its full `sha512-` matches the build log.

`npm publish ./eddieland-loxodrome-0.1.0.tgz --access public --ignore-scripts --dry-run --json`

Check `npm trust list @eddieland/loxodrome`. If no publisher is listed, register below. Check the list again, then `npm logout`.

`npm trust github @eddieland/loxodrome --repository eddieland/loxodrome-rs --file release.yml --environment npm --allow-publish`

</details>

**Replace every `0.1.1` below** with a version newer than both registries, including in tags and URLs.

1. On clean, current `main`, run `make since-release`. It compares the answers with the last release and must exit 0. Then run `bash .github/scripts/prepare.sh 0.1.1`. It sets Python, npm and `[workspace.package]` in `Cargo.toml`, from which every crate takes its version. Merge its PR. Wait for `ci-passed` on the merged SHA.
2. Confirm `git ls-remote --tags origin refs/tags/v0.1.1` succeeds silently. Substitute the full SHA in `gh release create v0.1.1 --target SHA --title v0.1.1 --generate-notes`. Leave the stable release and tag unchanged.
3. Check the SHA and four files in Actions. Approve `pypi`. Match all three wheel SHA-256 values at `https://pypi.org/project/loxodrome/0.1.1/#files` by filename against **Verify all four downloads**.
4. Approve `npm`. Match `npm view @eddieland/loxodrome@latest version dist.integrity` to the version and full `sha512-` in **Test npm with the Linux wheel**.

**Retry or mistaken rejection.** Choose **Re-run all jobs** within seven days. Approve afresh. Only missing files upload.

**Expiry.** Rebuild only before any upload. After a partial upload with lost files, yank the incomplete PyPI release or deprecate the affected npm version and ship a new patch.

**Overlap.** Wait for the running release. Recheck both registries before retrying. If superseded, ship a newer patch. Never reuse a tag.

[Dry runs and safeguards](release-design.md) · [Optional Rust publishing](publishing-crates.md)
