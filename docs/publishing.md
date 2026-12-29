# Release loxodrome

Only a maintainer changes settings, creates tags or publishes. Work in `eddieland/loxodrome-rs`.
The [release workflow](../.github/workflows/release.yml) keeps artifacts for seven days.
A tag push rehearses the release. It never publishes a package.

For **0.1.0**, [check the release](#check-the-release), [publish the npm preview by hand](#first-npm-upload-only)
and register the trusted publisher. Then use [the npm job](#every-stable-npm-release-including-010) for
0.1.0 itself. Later releases skip the preview. [PyPI](#pypi) has its own switch and approval.

## Check the release

1. In **Code → main** verify the reviewed commit and passing checks. For a new version use
   `python3 .github/scripts/version.py set 0.1.0` with the new number, update the README pins and lock files,
   run `python3 .github/scripts/notices.py` with the pinned toolchain and rust-docs, then review and merge.
   Use that release number throughout this guide. From the reviewed checkout run
   `python3 .github/scripts/version.py check v0.1.0`. Expect exit 0 and no output.
   The engine format and words have [separate versions](../contract.md#package-and-engine-versions).
2. Run `gh workflow run release.yml --ref main -f publish_live=false -f publish_npm=false`.
   Under **Actions → Release Publishing** check the commit, **Version, lints and tests** and all six wheel jobs.
   Each wheel installs in a temporary uv project with source builds disabled and runs the packaged README.
   The npm test installs the packed file in an empty project, runs the Node README, checks the types
   and compares reports with Python. Expect `npm-local`, six `wheels-*` artifacts and both uploads skipped.
3. Download the wheels for your computer. Unzip them and check the version, platform, licenses,
   Rust notices and size. Try the [Python README](../loxodrome/README.md) in an empty folder with
   the wheel path. Compare the report with the example. There is no source archive.
4. **A public tag can be copied immediately. Never move or reuse it.** In **Releases → Draft a new release →
   Choose a tag** enter `v0.1.0`, choose **Create new tag** and select the reviewed commit on main.
   Verify the target before **Publish release**. Alternatively push only the annotated tag for that commit.
   Wait for the tag push rehearsal and inspect its artifacts again. The workflow checks ancestry on main
   and the versions before building. Only the `v0.1.0` push adds the separate `npm-rc` artifact.

## First npm upload only

[npm trust](https://docs.npmjs.com/cli/v11/commands/npm-trust#prerequisites) requires an existing package.
[Staging](https://docs.npmjs.com/cli/v11/commands/npm-stage#description) can also create a package.
For this release the owner publishes **only** `@eddieland/loxodrome@0.1.0-rc.1` by hand.
[version.py](../.github/scripts/version.py) accepts only three numeric parts and checks the same version in
JavaScript, Python, Rust and the locks. An RC tag would fail. The `v0.1.0` rehearsal copies the built page,
changes the npm version and README install pin in that copy, then packs and tests it separately.
There is no second Git tag, version commit or local repack.

1. In GitHub **Settings → Environments** create `npm` before any live dispatch. Set **Required reviewers**
   to a maintainer who can approve the run. Under **Deployment branches and tags → Selected branches and tags**
   add only a **tag** rule `v*`. Save and check both protections. Otherwise a dispatch can create an unprotected environment.
2. On npmjs.com enable two-factor authentication for the owner of `@eddieland`. Use Node `v24.24.0`
   and its bundled npm `11.21.3` (`node --version`, `npm --version`). Start outside the checkout in an empty directory.

   ```bash
   npm config get registry
   npm config get '@eddieland:registry'
   npm login
   npm whoami
   npm view @eddieland/loxodrome versions
   ```

   Expect `https://registry.npmjs.org/` and either `undefined` or that same registry for the scope.
   Complete the browser login. Check the account can publish under `@eddieland`. Expect `E404` for the new name.
   If the package exists, inspect ownership, versions and trust before proceeding. Never repeat an existing upload.
3. Open the successful **Release Publishing** run for the **push** of `v0.1.0`. Verify its commit and copy
   the numeric run ID from the URL after `/actions/runs/`. Download only `npm-rc` into the empty directory.

   ```bash
   gh run download RUN_ID --repo eddieland/loxodrome-rs --name npm-rc
   rc=./eddieland-loxodrome-0.1.0-rc.1.tgz
   npm publish "$rc" --access public --tag next --ignore-scripts --dry-run --json
   ```

   Replace `RUN_ID` with that number. Compare `integrity` with the full `sha512-` value in **Pack and test the
   first npm prerelease**. Expect the scoped name, `0.1.0-rc.1`, `next`, public access and exactly
   [these ten files](#files-in-each-npm-tarball). Stop on any difference.
4. **The RC is public immediately. Its [name and version can never be reused](https://docs.npmjs.com/cli/v11/commands/npm-publish#description), even after removal.**
   [npm dist-tag](https://docs.npmjs.com/cli/v11/commands/npm-dist-tag) says `--tag next` selects `next`.
   It gives no first-upload guarantee for `latest`. Plan for **both `latest` and `next` to point to
   `0.1.0-rc.1`** while it is the only release. A plain install can therefore get the preview.
   Proceed only when it is safe for anyone to use it. Upload the same file and complete two-factor authentication.

   ```bash
   npm publish "$rc" --access public --tag next --ignore-scripts
   npm dist-tag ls @eddieland/loxodrome
   npm view @eddieland/loxodrome@0.1.0-rc.1 dist.integrity
   ```

   Expect `+ @eddieland/loxodrome@0.1.0-rc.1`, `next: 0.1.0-rc.1` and the same integrity.
   Check `latest` explicitly. If absent, leave it absent until the stable release.
5. Authorize GitHub Actions for this package. Check the prompt, confirm and complete two-factor authentication.

   ```bash
   npm trust github @eddieland/loxodrome --repository eddieland/loxodrome-rs --file release.yml --environment npm --allow-publish
   npm trust list @eddieland/loxodrome --json
   npm logout
   ```

   Expect one GitHub publisher for owner `eddieland`, repository `loxodrome-rs`, workflow filename
   `release.yml` and environment `npm`, allowed to publish. Verify under the package's **Settings →
   Trusted Publisher → GitHub Actions**. Use the filename alone. With [trusted publishing](https://docs.npmjs.com/trusted-publishers),
   GitHub supplies the job identity via OpenID Connect (OIDC). Do not add an npm credential to GitHub or the checkout.

## Every stable npm release, including 0.1.0

1. After [checking the release](#check-the-release), verify the `npm` environment protections and publisher above.
   For the first release run `npm view @eddieland/loxodrome@next versions --json` and expect only `0.1.0-rc.1`.
   Later, run `npm view @eddieland/loxodrome versions --json`. The intended stable version must be unused
   and newer than the current stable release.
2. From the repository run `gh workflow run release.yml --ref v0.1.0 -f publish_live=false -f publish_npm=true`.
   Start early enough for the builds. In **Actions → Release Publishing** check the tag and commit,
   the tests and six green wheel jobs, **PyPI** skipped and **npm** waiting for review.
   This run builds fresh artifacts. Copy its numeric run ID and inspect its `npm-local` in a new directory.

   ```bash
   gh run download RUN_ID --repo eddieland/loxodrome-rs --name npm-local
   npm publish ./eddieland-loxodrome-0.1.0.tgz --access public --ignore-scripts --dry-run --json
   ```

   Expect `@eddieland/loxodrome`, `0.1.0`, `latest`, public access and [the ten files](#files-in-each-npm-tarball).
   Compare `integrity` with **Build and test the npm tarball** in this run.
3. **Approval makes the version public and moves `latest`. The name and version can never be reused.**
   At release time choose **Review deployments → npm → Approve and deploy**. The npm job takes only
   this run's `npm-local` and publishes the tested file without a checkout or rebuild.
   Expect `+ @eddieland/loxodrome@0.1.0` and a green deployment.
4. Verify the registry and a fresh install in an empty project.

   ```bash
   npm dist-tag ls @eddieland/loxodrome
   npm view @eddieland/loxodrome@0.1.0 dist.integrity
   npm init -y
   npm install --save-exact @eddieland/loxodrome@0.1.0
   npm ls @eddieland/loxodrome
   ```

   Expect `latest: 0.1.0`, the tested integrity and the exact installed version. The first `next` still
   names the RC. Check **Versions** and **Code** on [npm](https://www.npmjs.com/package/@eddieland/loxodrome).
   Run the [Node example](../page/README.md) with the matching Python wheel. Expect four apples for B
   and a missing count for C under `tried`.
5. After an error, check the version and integrity on npm first. If absent, fix the cause and repeat
   just the npm dispatch. If already present, do not republish. For a faulty version use
   `npm deprecate @eddieland/loxodrome@0.1.0 "REASON"` as the signed-in owner, replacing `REASON`
   with the problem and repair. Verify the warning with `npm view @eddieland/loxodrome@0.1.0 deprecated`
   and release a new patch.

### Files in each npm tarball

`COPYRIGHT-library.html`, `LICENSE`, `README.md`, `THIRD_PARTY.txt`, `core.mjs`, `engine.wasm`,
`index.d.mts`, `index.mjs`, `package.json`, `rules.mjs`.

## PyPI

1. Sign in with two-factor authentication. In **Your projects → loxodrome → Manage → Publishing** verify
   the GitHub trusted publisher. The owner is `eddieland`, repository `loxodrome-rs`, workflow `release.yml`,
   environment `pypi`. If missing, use **Add a new publisher → GitHub**, enter these values and add it.
   Check that the version is unused in **Releases**.
2. On GitHub open **Settings → Environments → pypi**. Before enabling publication verify **Required reviewers**
   includes a maintainer and **Deployment branches and tags → Selected branches and tags** permits only tags
   matching `v*`. Save any required protections before proceeding.
3. Dispatch with `gh workflow run release.yml --ref v0.1.0 -f publish_live=true -f publish_npm=false`.
   In **Actions → Release Publishing**, review the commit, all six tested wheels and the pending **PyPI**
   deployment. The **npm** job should be skipped.
4. **Uploaded filenames cannot be replaced, even if deleted.** Choose **Review deployments → pypi →
   Approve and deploy** only when ready to make the wheels public. The job downloads only `wheels-*`.
   Uploads can partly succeed. Check which files arrived before retrying. For a bad release use
   **Manage → Releases → Options → Yank**, give a reason and release a new patch. Exact pins can still install a yank.
5. Check the files and README at <https://pypi.org/project/loxodrome/0.1.0/>. In a fresh folder run
   `uv init --bare`, then `uv add loxodrome==0.1.0` and the README example without a wheel path.

## Which jobs run

Manual runs in `eddieland/loxodrome-rs`, assuming all checks pass. Both inputs default to false.
`wheels` means all six matrix jobs. Each selected publisher waits for its own environment approval.

| `publish_live` | `publish_npm` | Branch | Reviewed `v0.1.0` tag |
| --- | --- | --- | --- |
| false | false | check, wheels | check, wheels |
| false | true  | check, wheels | check, wheels, publish_npm (npm) |
| true  | false | check, wheels | check, wheels, publish (PyPI) |
| true  | true  | check, wheels | check, wheels, publish (PyPI), publish_npm (npm) |

A matching tag push runs only `check` and `wheels`. A branch push does not start this workflow.
Forks and other refs cannot publish. Runs on the same tag share a concurrency group.
Wait for the run to finish. If only one upload failed, check the registry first, then dispatch
on the same tag with only the missing upload selected. Re-running the whole run reuses both inputs.
