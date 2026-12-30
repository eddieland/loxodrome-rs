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

Three native builds run together with nine isolated installs. The npm
consumer uses the Linux x86-64 stable ABI wheel while ARM builds. We ruled
out a second dispatch, rebuilding at publish time and dropping platforms.
The owner's dry run at `1e49270`, then with six builds, took 7.5 minutes.

A bare environment starts unasked. The gate, a rehearsal and each publisher check that eddie-on-gh
is its sole required reviewer. GitHub enforces approval on every attempt.
Keep bypass disabled. Only publishers receive OIDC.

A full retry selects all four artifacts from one attempt or rebuilds all
four before publication starts. An existing npm version must match the
tested tarball before PyPI can publish. PyPI must have exactly the three tested
SHA-256 digests before npm. Check npm's SHA-512 before [Rust](publishing-crates.md).
A mismatch, unexpected PyPI file or yanked wheel stops the run.
