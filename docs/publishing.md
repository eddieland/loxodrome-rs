# Release loxodrome

**Set up once.** Verify trusted publishing for `eddieland/loxodrome-rs`, `release.yml`, environment `pypi` on PyPI and `npm` on npm.
Restrict both environments to `v*` tags. Require only eddieland, allow self-review and disable bypass. Never approve the old `v0.1.0` workflow.

1. On clean, current `main`, run `bash .github/scripts/prepare.sh 0.1.1`. Merge its PR. Wait for `ci-passed` on the merged SHA.
2. Choose a version newer than both registries and an unused tag. `git ls-remote --tags origin refs/tags/v0.1.1` must succeed with no output.
3. Use the full SHA in `gh release create v0.1.1 --target SHA --title v0.1.1 --generate-notes`. Keep the release stable and the tag unchanged.
4. Check the SHA and seven files in Actions. Approve `pypi`, verify six [wheels](https://pypi.org/project/loxodrome/0.1.1/#files), then approve `npm`. Compare `npm view @eddieland/loxodrome@latest version dist.integrity` with the run.

**Retry.** Choose **Re-run all jobs** within seven days. This reuses a complete set and uploads only missing files.

**Expired files.** Before any upload, rebuild all. After a partial upload, stop. Yank the incomplete PyPI release or deprecate the affected npm version and ship a new patch. Never reuse the tag.

**Overlapping releases.** Let the running release finish. Check both registries before retrying a displaced run. If a newer version shipped first, carry missing changes into a newer patch.

[Dry runs and safeguards](release-design.md) · [Optional Rust publishing](publishing-crates.md)
