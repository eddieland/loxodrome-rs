# Release loxodrome

Only a maintainer changes settings, tags a commit or publishes. PyPI comes first.
The [release workflow](../.github/workflows/release.yml) keeps local artifacts for seven days.
A push of a release tag rehearses the build. A release tag must point to a commit on main.
Only a manual run on a release tag in the upstream repository can reach the PyPI job.

## Check the release

1. In GitHub open **Code → main**. Verify the release commit and passing checks. For a new version use
   `python3 .github/scripts/version.py set 0.1.0` with the new number, update the README pins and lock files,
   run `python3 .github/scripts/notices.py` with the pinned toolchain and rust-docs, then review and merge the changes.
   Run `python3 .github/scripts/version.py check v0.1.0` from the repository root. The engine format and words
   have [separate versions](../contract.md#package-and-engine-versions).
2. Open **Actions → Release Publishing → Run workflow**, choose the release branch, leave
   **Upload to PyPI, only on a tag** clear and click **Run workflow**. Check the tests, the private npm tarball
   and all six wheel jobs. Each job installs its wheel in a temporary uv project
   with source builds disabled and runs the packaged README.
3. In the run summary under **Artifacts**, download the wheels for your computer. Unzip them and check
   the version, platform, license texts, included Rust notices and size. Try the [package README](../loxodrome/README.md)
   in an empty folder with the wheel path. Compare the report with the example. There is no source archive.
4. In **Releases → Draft a new release → Choose a tag**, enter `v0.1.0`, choose **Create new tag**
   and select the reviewed commit as target. Check the commit again before **Publish release**. Alternatively
   push only the annotated tag from that commit. A public release can be copied immediately. Never move or reuse
   a published tag. Wait for the tag's **Release Publishing** rehearsal and review its artifacts again.

## PyPI

1. Sign in with two-factor authentication. In **Your projects → loxodrome → Manage → Publishing** verify
   the GitHub trusted publisher. The owner is `eddieland`, repository `loxodrome-rs`, workflow `release.yml`,
   environment `pypi`. If missing, use **Add a new publisher → GitHub**, enter these values and add it.
   This authorizes releases without a stored API token. Check that the version is unused in **Releases**.
2. On GitHub open **Settings → Environments → pypi**. Before enabling publication verify **Required reviewers**
   includes a maintainer and **Deployment branches and tags → Selected branches and tags** permits only tags
   matching `v*`. Save any required protections before proceeding. A workflow can otherwise create an unprotected
   environment automatically.
3. Dispatch the workflow on the tag with `gh workflow run release.yml --ref v0.1.0 -f publish_live=true`.
   This rebuilds and retests everything. In **Actions → Release Publishing**, review the run's commit,
   all six tested wheels and the pending **PyPI** deployment.
4. Choose **Review deployments → pypi → Approve and deploy** only when ready to make them public.
   The job downloads only `wheels-*`. **Uploaded filenames cannot be replaced**, even if deleted.
   Uploads can partly succeed. Check which files arrived before retrying. For a bad release use
   **Manage → Releases → Options → Yank**, give a reason and release a new patch. Exact pins can still install a yank.
5. Check the files and README at <https://pypi.org/project/loxodrome/0.1.0/>. In a fresh folder run
   `uv init --bare`, then `uv add loxodrome==0.1.0` and the README example without a wheel path.

## npm stays off

**There is no npm publication step, token or trusted publisher in this workflow.** Download `npm-local` from
the successful run and unpack the artifact zip. Inspect the tarball with `tar -tzf loxodrome-0.1.0.tgz`.
In a fresh project use `npm install --ignore-scripts ./loxodrome-0.1.0.tgz` and follow
[the JavaScript README](../page/README.md). The tarball is private and installable locally.

For a later, separate enabling change, after PyPI is verified, the maintainer must do all of the following.

1. Confirm the package name is available or controlled by the project at npmjs.com. Sign in with two-factor
   authentication. Decide who can release it. The unscoped name is public.
2. In [page/package.json, line 3](../page/package.json#L3) remove `"private": true,`. In
   [tests/package.mjs, line 21](../tests/package.mjs#L21) replace `assert.equal(pkg.private, true)` with
   `assert.ok(!pkg.private)`. Keep the no-scripts, no-dependencies, types and Python comparisons.
   Leave the repository root package private. Update the npm README installation line to use the registry.
3. Review and merge that change. Use a new reviewed tag and a fresh rehearsal, never repoint the Python tag.
   Download and inspect the newly tested tarball. Check the exact name, version and file list with
   `npm publish ./loxodrome-0.1.0.tgz --access public --dry-run --ignore-scripts` using the actual filename.
4. For the first release, from the artifact directory use `npm login`, follow the browser prompt and verify
   `npm whoami`. Only after approval repeat the dry run command without `--dry-run`, confirm the two-factor prompt
   and check the package's **Versions** and **Code** tabs. Verify a fresh install with
   `npm install --save-exact loxodrome@0.1.0` using the released version.
   **A published name and version can never be reused.** Deprecate a faulty version with a reason and release a patch.
5. If automating subsequent releases, add a separate manual input, default false, under `workflow_dispatch.inputs`
   and a separate tag-only job alongside `publish` in `release.yml`. Require the tested jobs and approval in a protected
   `npm` environment. Download only `npm-local`. Give only that job OIDC permission and use a supported Node/npm
   version and npm trusted publishing. In **npm → Packages → loxodrome → Settings → Trusted Publisher → GitHub Actions**
   register the repository, workflow filename and environment. The PyPI switch must never authorize npm.
