# Release loxodrome

Only the owner changes settings, tags or publishes. For 0.1.0 follow these five steps in order.
The [workflow](../.github/workflows/release.yml) keeps artifacts for seven days.
For [later releases](#later-releases) skip the manual npm upload and trust setup.

## 1. Tag the reviewed commit and check the rehearsal

After merging, verify green checks on the exact commit on `main`. In that checkout,
`python3 .github/scripts/version.py check v0.1.0` must exit 0 without output.

**A public tag can be copied immediately. Never move or reuse it.** Replace `REVIEWED_SHA`
with the full commit ID. Check that the tag is unused before creating it.

```bash
gh release create v0.1.0 -R eddieland/loxodrome-rs --target REVIEWED_SHA --title v0.1.0 --generate-notes
```

In **Actions → Release Publishing**, open the **push** run for that tag and commit.
Expect a green `check`, six tested wheels, both publishers skipped and artifacts
`wheels-*`, `npm-local` and `npm-rc`. Save the numeric run ID from the URL as `PUSH_ID`.
Only the `v0.1.0` push packs and tests the RC from a copy of the built page.
[version.py](../.github/scripts/version.py) requires the same three numeric parts in Python,
Rust, npm and the locks. A separate RC tag would fail.

## 2. Publish and verify Python first

In **GitHub → Settings → Environments**, protect `pypi` and `npm` before dispatching.
Each needs a maintainer as **Required reviewer** and only the tag rule `v*` under
**Selected branches and tags**. On PyPI sign in with two-factor authentication.
Under **loxodrome → Manage → Publishing** verify or add the GitHub publisher
`eddieland`, `loxodrome-rs`, `release.yml`, `pypi`. Check that 0.1.0 is unused.

```bash
gh workflow run release.yml -R eddieland/loxodrome-rs --ref v0.1.0 -f publish_live=true -f publish_npm=false
```

Verify the commit, six green wheel jobs, **npm** skipped and **PyPI** waiting.
Inspect the wheel for your machine, including the license and Rust notices.
**PyPI filenames cannot be reused, even after deletion.** Choose **Review deployments →
pypi → Approve and deploy**. Check all six wheels at [PyPI](https://pypi.org/project/loxodrome/0.1.0/).
On a supported platform, test the npm README's Python install in an empty folder named `orchard`.

```bash
uv init --bare
uv add loxodrome==0.1.0
uv run lox --help
```

Expect `loxodrome==0.1.0` and help listing `compile`. **Stop if this fails.**
Even the first npm preview tells readers to install this Python version.

## 3. Upload the tested npm preview by hand once

[npm trust](https://docs.npmjs.com/cli/v11/commands/npm-trust#prerequisites) requires an existing package.
Use Node `24.24.0` with npm `11.21.3` and two-factor authentication. In an empty directory
check that `npm config get registry` returns `https://registry.npmjs.org/` and
`npm config get '@eddieland:registry'` returns the same or `undefined`.
Run `npm login`. Confirm `npm whoami` names the account with publish rights for `@eddieland`.
Expect `npm view @eddieland/loxodrome versions` to return `E404`. If it exists, inspect
ownership, versions and trust before proceeding.

Replace `PUSH_ID` with the rehearsal run ID from step 1. Keep the downloaded file unchanged.

```bash
gh run download PUSH_ID -R eddieland/loxodrome-rs --name npm-rc
rc=./eddieland-loxodrome-0.1.0-rc.1.tgz
npm publish "$rc" --access public --tag next --ignore-scripts --dry-run --json
```

Check `@eddieland/loxodrome@0.1.0-rc.1`, `next`, public access and [the ten files](#npm-files).
Match the full `sha512-` integrity to **Pack and test the first npm prerelease** in the push run.

**The RC is public immediately. Its [name and version can never be reused](https://docs.npmjs.com/cli/v11/commands/npm-publish#description).**
Even with [`--tag next`](https://docs.npmjs.com/cli/v11/commands/npm-dist-tag), `latest` can also
point to the sole RC. Anyone installing by name may get it. Confirm the upload with two-factor authentication.

```bash
npm publish "$rc" --access public --tag next --ignore-scripts
npm dist-tag ls @eddieland/loxodrome
npm view @eddieland/loxodrome@0.1.0-rc.1 dist.integrity
```

Expect `next: 0.1.0-rc.1` and the same integrity. Check `latest` and leave it alone until step 5.

## 4. Register the npm trusted publisher once

Check the prompt before confirming. Use the workflow filename alone.

```bash
npm trust github @eddieland/loxodrome --repository eddieland/loxodrome-rs --file release.yml --environment npm --allow-publish
npm trust list @eddieland/loxodrome --json
npm logout
```

Expect one GitHub Actions publisher for `eddieland/loxodrome-rs`, `release.yml`, environment
`npm`, with publish permission. [Trusted publishing](https://docs.npmjs.com/trusted-publishers)
uses OpenID Connect. Keep npm credentials out of GitHub and the checkout.

## 5. Publish stable npm through the workflow

Verify `npm view @eddieland/loxodrome@next versions --json` shows only the RC.
Dispatch early enough for fresh builds.

```bash
gh workflow run release.yml -R eddieland/loxodrome-rs --ref v0.1.0 -f publish_live=false -f publish_npm=true
```

Expect the same reviewed commit, green checks and six wheels, **PyPI** skipped and **npm**
waiting for review. Replace `NPM_ID` with this run's numeric ID. Use an empty directory.

```bash
gh run download NPM_ID -R eddieland/loxodrome-rs --name npm-local
npm publish ./eddieland-loxodrome-0.1.0.tgz --access public --ignore-scripts --dry-run --json
```

Check `@eddieland/loxodrome@0.1.0`, `latest`, public access and [the ten files](#npm-files).
Compare `integrity` with **Build and test the npm tarball** in this run.

**Approval makes 0.1.0 public and moves `latest`. This version can never be reused.**
At release time choose **Review deployments → npm → Approve and deploy**.
The job publishes that tested file without rebuilding. Expect `+ @eddieland/loxodrome@0.1.0`.
In the Python project from step 2 verify the registry and install.

```bash
npm dist-tag ls @eddieland/loxodrome
npm view @eddieland/loxodrome@0.1.0 dist.integrity
npm init -y
npm install --save-exact @eddieland/loxodrome@0.1.0
npm ls @eddieland/loxodrome
```

Expect `latest: 0.1.0`, `next: 0.1.0-rc.1`, matching integrity and the exact stable version.
Run the [Node example](../page/README.md). Under `tried`, B has four apples and C has no count.

## Later releases

Use the new number throughout. Before review, run `python3 .github/scripts/version.py set 0.1.1`,
update README pins and locks, and run `python3 .github/scripts/notices.py` with the pinned Rust
toolchain and rust-docs. After merging, repeat step 1. Expect no `npm-rc`.

Once both publishers and protected environments are in place, a single dispatch is safe
for a new version unused on both registries, newer than npm's current stable version.
Check PyPI **Releases** and `npm view @eddieland/loxodrome versions --json` first.

```bash
gh workflow run release.yml -R eddieland/loxodrome-rs --ref v0.1.1 -f publish_live=true -f publish_npm=true
```

The workflow does not enforce upload order. **Approve only `pypi` first.** Verify the new Python
install as in step 2, then inspect this same run's `npm-local`, approve `npm` and verify as in step 5.
If Python fails, reject the pending npm deployment.

After a failure, check both registries for partial uploads. Re-running keeps the original
switches. Wait for that run to finish. If a registry received nothing, dispatch only its publisher
on the same tag. Check for individual missing wheels before attempting a partial PyPI repair.
For a bad release, yank the affected Python release under **Manage → Releases** or use
`npm deprecate @eddieland/loxodrome@0.1.0 "REASON"` with the affected version and reason.
Release a new patch.

### npm files

`COPYRIGHT-library.html`, `LICENSE`, `README.md`, `THIRD_PARTY.txt`, `core.mjs`, `engine.wasm`,
`index.d.mts`, `index.mjs`, `package.json`, `rules.mjs`.

## Which jobs run

Manual runs in `eddieland/loxodrome-rs` after successful checks. Both switches default to false.
`wheels` means all six jobs.

| `publish_live` | `publish_npm` | Branch | Reviewed version tag |
| --- | --- | --- | --- |
| false | false | check, wheels | check, wheels |
| false | true  | check, wheels | check, wheels, publish_npm (npm) |
| true  | false | check, wheels | check, wheels, publish (PyPI) |
| true  | true  | check, wheels | check, wheels, publish (PyPI), publish_npm (npm) |

A matching tag push runs only `check` and `wheels`. Branch pushes and pull requests do not
start this workflow. Forks cannot publish.
