# Publish the first two Rust crates

Only the release owner publishes. Both manifests say `publish = false`.
Cargo can build and verify the archives with this setting. Even
`cargo publish --dry-run` refuses them. docs.rs builds the archive
that crates.io receives after a real upload.

## Order and versions

Follow [the package release](publishing.md) for Python and npm first.
Release `loxodrome-rs` next, then `loxodrome-rules`. Either Rust crate can build
first. **Neither has a path dependency**, even for development. There is
no support crate to upload before them.

| Package | What Cargo needs | What the user gets |
| --- | --- | --- |
| [loxodrome-rs](../loxodrome-rs/Cargo.toml) | `geographiclib-rs` and `rstar`. Optional `pyo3`. Criterion for development. | Surface and chord distances, sampling and comparison. Default features need no Python. |
| [loxodrome-rules](../rust/Cargo.toml) | `serde_json` | Quantities, declarations and guest calls. Running a rule still needs a matching schema generator, build profile and host from the checkout. |

Both crates take the release number of Python and npm from
`[workspace.package]` in the root `Cargo.toml`, as every crate here does.
[The version check](../.github/scripts/version.py) sets it with the lockfile
and refuses a crate with a version of its own. Cargo writes the version,
edition, licence and repository into the manifest of each archive, so an
archive needs no workspace. Manifest numbers alone do not identify a release.

Before 1.0, keep compatible fixes within a minor series and change the
minor number for breaking changes. Review the public Rust API, defaults,
units and rounding together. A test tolerance on four journeys does
not guarantee that accuracy everywhere. Pin the rule crate and matching
checkout exactly. A package version cannot promise that an old module
runs on a new host. The [layout format and core revision](../contract.md#package-and-engine-versions)
are both 3 here. Check both and rebuild the layout, measurements and
rules together. Schema and rule authors version their own work.

Keep the engine and host private. They share session state, handle
lifetimes, the module format and the import table. The engine needs
the local digest crate. The host also needs the engine and schema reader.
Releasing them separately would commit us to a public interface across
these changes. The compiler, profiler, schema reader, digest, Python
extension and fixture packages stay in the checkout too.

## Rehearse from a clean checkout

On 28 December 2026 UTC the crates.io API and the sparse index both
returned 404 for `loxodrome-rs`, `loxodrome_rs`, `loxodrome-rules` and
`loxodrome_rules`. A lookup reserves nothing. Check again before release.
Cargo uses the underscore spellings for Rust imports.

Start in a fresh checkout of the reviewed commit with the pinned
toolchain. Run both blocks in the same shell from the root. Stop on the
first error. Check the printed version against the release plan.
Fetch once to fill the cache, then package offline. Cargo verifies each
unpacked crate.

```sh
set -e
test -z "$(git status --porcelain)"
git rev-parse HEAD
version=$(sed -n 's/^version = "\(.*\)"/\1/p' Cargo.toml)
echo "loxodrome-rs and loxodrome-rules $version"
python3 .github/scripts/version.py check "$version"
cargo fetch --locked
for name in loxodrome-rs loxodrome-rules
do
  cargo package --offline --locked --list -p "$name"
  cargo package --offline --locked -p "$name"
done
```

Both archives contain `.cargo_vcs_info.json`, `Cargo.lock`, the normalized
`Cargo.toml` and `Cargo.toml.orig`, `LICENSE` and `README.md`. The licence
is a copy of the root MIT text. Check both copies after any licence change.

* **Distance, 21 files.** The two declared benchmarks, `distance.rs`
  and `densification.rs`, plus `src/{chamfer,constants,distance,hausdorff,lib,polygon,polyline,python,surface,types}.rs`
  and `src/algorithms/{geographiclib,mod,spherical}.rs`.
* **Rules, 37 files.** `src/{along,answer,core,declare,drawing,lib,map,measure,order,quantity,rule}.rs`
  and 20 Markdown files under `src/docs/`. Rust includes those pages
  at compile time. Moving long examples there preserves source line
  numbers recorded in WebAssembly panic messages.

Compare the lists with `tar -tzf` on the two files under `target/package/`.
Check the commit in each `.cargo_vcs_info.json`, the README and the
normalized manifest, including dependencies, MIT licence, repository,
keywords, categories and docs.rs settings. Leave out data, wheels,
compiled modules and checkout guides.

Build the extracted pages with the docs.rs target, default features
and documentation flags. Only this rehearsal needs unstable rustdoc
options. It checks the pages on the local nightly. The service controls
its own nightly and sandbox.

```sh
for archive in target/package/loxodrome-rs-*.crate target/package/loxodrome-rules-*.crate
do
  tar -tzf "$archive"
  dir=${archive%.crate}
  cat "$dir/.cargo_vcs_info.json" "$dir/Cargo.toml" "$dir/README.md"
  cmp LICENSE "$dir/LICENSE"
  DOCS_RS=1 RUSTDOCFLAGS="--cfg docsrs -Z unstable-options --generate-link-to-definition -D warnings" \
    cargo doc --offline --locked --no-deps --target x86_64-unknown-linux-gnu \
    --manifest-path "$dir/Cargo.toml"
  RUSTDOCFLAGS="-D warnings" cargo test --offline --locked --doc --manifest-path "$dir/Cargo.toml"
done
```

Both archives passed this check offline with a populated Cargo cache.
The extracted distance library passed 17 doctests. The rule library
passed 15, including four compile-only examples that use host imports.

Under each extracted directory open `target/x86_64-unknown-linux-gnu/doc/`
and then `loxodrome_rs/index.html` or `loxodrome_rules/index.html`.
Check the examples and links to guides. Run `make docs` at the checkout
root for the optional Python and explanation interfaces.

## Where the rehearsal stops

We rehearsed at `55c7995` after [the fixes for these two crates](rustdoc-review.md#findings-to-settle-before-release).
With the guards in place both Cargo dry runs stopped at
`package.publish`. To check the next step we copied each verified package
outside Git and omitted only the guard from its original manifest.
`cargo publish --dry-run --locked --manifest-path PATH/TO/Cargo.toml`
verified both copies and ended with `aborting upload due to dry run`.
The copies lacked `.cargo_vcs_info.json` and so contained 20 and 35 files.
Apart from the guard in the two forms of the manifest, every remaining
file matched byte for byte. A fresh local project also built and ran
against the two extracted crates. Never upload a rehearsal copy.
Since then the original manifest needs the workspace. Take the normalized
one for such a copy and leave out `Cargo.toml.orig`.

A dry run cannot establish name availability, account permissions or
the outcome on docs.rs. If an upload times out, check
the registry before retrying. An uploaded version cannot be overwritten.
Yank a bad version with `cargo yank --version VERSION NAME` and publish a fix.

## Check both releases from the registry

After both uploads, run this in the rehearsal shell. It uses the exact
version printed above and carries the toolchain pin into a fresh project.

```sh
(
  set -e
  tmp=$(mktemp -d)
  cp rust-toolchain.toml "$tmp/"
  cd "$tmp"
  cargo new --vcs none check_crates
  cd check_crates
  cargo add "loxodrome-rs@=$version" "loxodrome-rules@=$version"
  cat > src/main.rs <<'RS'
use loxodrome_rs::{Point, geodesic_distance};
use loxodrome_rules::{meters, mm};

fn main() {
    let gate = Point::new(0.0, 0.0).unwrap();
    let distance = geodesic_distance(gate, gate).unwrap();
    assert_eq!(meters(distance.meters()), mm(0.0));
}
RS
  cargo run --locked
)
```

## Enabling the optional release job

Leave the repository variable `PUBLISH_CRATES` unset until both crates are ready.
The [workflow](../.github/workflows/release.yml) also checks both manifests.
It never edits them or reads a saved registry key.

1. Check names and owners for [distances](https://crates.io/crates/loxodrome-rs) and [rules](https://crates.io/crates/loxodrome-rules), two-factor authentication and [email](https://crates.io/settings/profile).
2. Review the version and remove `publish = false` only in `loxodrome-rs/Cargo.toml` and `rust/Cargo.toml` in a reviewed PR. Repeat the [clean rehearsal](#rehearse-from-a-clean-checkout), `make docs` and `cargo publish --dry-run --locked -p NAME` for each crate.
3. Protect `crates-io` like [the other environments](release-design.md). Configure [trusted publishing](https://crates.io/docs/trusted-publishing) for both crates with `eddieland/loxodrome-rs`, `release.yml` and `crates-io`. If registration needs a first owner upload, keep the switch off through that release. Never put a bootstrap token in Actions.
4. Once both trusts work, set `PUBLISH_CRATES` to `true`. After npm, approve `crates-io`. The job uses temporary OIDC credentials and publishes missing versions in order, `loxodrome-rs` then `loxodrome-rules`. It refuses yanked versions.
5. Inspect both docs.rs builds and run the [registry check](#check-both-releases-from-the-registry).
