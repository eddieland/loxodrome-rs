# How the [release](publishing.md) works

One PR updates the manifests, locks, installation examples and notices.
After merge, create the GitHub release at the reviewed SHA. GitHub generates
notes from merged PR titles. Only a published release can start uploads.
A tag push alone does nothing. To rehearse without publishing, run
`gh workflow run release.yml --ref BRANCH` and check the seven downloads.

We trust protected main and version tags, the reviewed workflows and
GitHub's Actions records. The gate checks the tag, versions and ancestry.
It requires a successful `ci.yml` push to main for that SHA and a green
`ci-passed` job on its latest attempt. A PR, a namesake or an earlier green
attempt cannot qualify. Missing or unreadable evidence stops the release
before building. Re-run after that exact push passes. Never move the tag.

Six native builds start together. All fifteen installs run outside the
checkout. The npm consumer uses the Linux x86-64 stable ABI wheel while
ARM builds. We ruled out a second dispatch, rebuilding at publish time,
sharing caches with PRs and dropping platforms. The slowest wheel took
510 seconds in run 52541602616. That leaves 90 seconds for everything
else on the critical path. Runner queues and cold builds can take longer.

Keep `pypi`, `npm` and optional [crates.io](publishing-crates.md) restricted
to `v*` tags. Require eddieland alone, allow self-review and disable bypass.
A bare environment starts unasked. Each publisher checks the rule and the
owner's approval for its environment ID. GitHub reports reviews per run,
so a fresh prompt on retry relies on the rule. Bind OIDC to
`eddieland/loxodrome-rs`, `release.yml` and the corresponding environment.
Only publishers can request tokens.

Choose **Re-run failed jobs** within seven days. The workflow reuses this
run's tested files and uploads only missing ones. It checks all six PyPI
SHA-256 digests before npm and npm's SHA-512 before Rust. A mismatch or
yanked wheel stops the run. For a bad release, yank on PyPI or deprecate
on npm and ship a new patch.
