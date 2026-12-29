# How the [release](publishing.md) works

One PR updates the manifests, locks, installation examples and notices.
GitHub generates notes from merged PR titles. Only a published stable
release tagged `vX.Y.Z` can upload. A tag push alone does nothing.
Rehearse any branch with `gh workflow run release.yml --ref BRANCH`.

We trust protected main and version tags, reviewed workflows and GitHub's
Actions records. The gate requires main ancestry and the latest successful
`ci.yml` main push for that exact SHA, including its `ci-passed` job on the
latest attempt. Missing, failed or unreadable evidence stops the build.
Retry after that exact push passes. A PR result cannot substitute for it.

Live releases share one concurrency group. GitHub leaves the running
release alone but can replace a pending one. Dry runs have a separate group.
At the gate and before each upload, compare versions with the newest stable
versions on PyPI and npm. Check the original release by ID, including edits,
and resolve its live tag to the build SHA. Never move a tag. Registry uploads
and GitHub reads are separate operations.

Six native builds run together with fifteen isolated installs. The npm
consumer uses the Linux x86-64 stable ABI wheel while ARM builds. We ruled
out a second dispatch, rebuilding at publish time and dropping platforms.
The owner timed dry run 52560801612 at 6.7 minutes before these extra checks.

A bare environment starts unasked. Each publisher checks for the sole
required owner and an approval for that environment ID. GitHub's
[review history](https://docs.github.com/rest/actions/workflow-runs#get-the-review-history-for-a-workflow-run)
gives no attempt number, time or guaranteed order. Any conflicting answer
stops the run. Fresh approval depends on the environment rule with bypass
disabled. Only publishers receive OIDC.

A full retry selects all seven artifacts from one attempt or rebuilds all
seven before publication starts. PyPI must have exactly the six tested
SHA-256 digests before npm. Check npm's SHA-512 before [Rust](publishing-crates.md).
A mismatch, unexpected PyPI file or yanked wheel stops the run.
