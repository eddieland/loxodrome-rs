# Publish the first two Rust crates

Only the release owner publishes. A branch or a GitHub tag cannot put
these pages on docs.rs. It builds the archive that crates.io receives.
Both manifests still say `publish = false`.

## Order and versions

Follow [the package release](publishing.md) for Python first. Release
`loxodrome-rs` next, then `loxodrome-rules`. Either Rust crate can build
first. **Neither has a path dependency**, even for development. There is
no support crate to upload before them.

| Package | What Cargo needs | What the user gets |
| --- | --- | --- |
| [loxodrome-rs](../loxodrome-rs/Cargo.toml) | `geographiclib-rs` and `rstar`. Optional `pyo3`. Criterion for development. | Surface and chord distances, sampling and comparison. Default features need no Python. |
| [loxodrome-rules](../rust/Cargo.toml) | `serde_json` | Quantities, declarations and guest calls. Running a rule still needs a matching schema generator, build profile and host from the checkout. |

`loxodrome-rs` and the Python distribution both say `0.1.0`. Keep the
same release number. [The version check](../.github/scripts/version.py)
already checks them together. `loxodrome-rules` says `0.0.1` and is outside
that check. For its first public release I recommend the same number
as the matching Python package. Have the owner add it to the version check
and refresh the lockfile in the release change. Do not infer a release
from the numbers in these manifests.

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

The crates.io API returned 404 for both exact names on 28 December
2026 UTC. The sparse index also returned 404 for the hyphen and underscore
spellings. Neither name appeared taken. A lookup reserves nothing.
The owner must check again at release time, including reserved names
and existing owners. Cargo maps hyphens to underscores in Rust imports.

Use the pinned toolchain. Fetch once to fill the local cache. Then run
each step without registry access. `cargo package` verifies the unpacked
source. Leave verification on.

```sh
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
* **Rules, 36 files.** `src/{along,answer,core,declare,drawing,lib,map,measure,quantity,rule}.rs`
  and 20 Markdown files under `src/docs/`. Rust includes those pages
  at compile time. Moving long examples there preserves source line
  numbers recorded in WebAssembly panic messages.

Review the list again after edits. No pictures, survey data, wheels,
compiled modules, build products or checkout guides belong in either
archive. The manifests restrict inclusion to the files above.

Build the extracted pages with the docs.rs target, default features
and documentation flags. Only this rehearsal needs unstable rustdoc
options. It checks the pages on the local nightly. The service controls
its own nightly and sandbox.

```sh
for archive in target/package/loxodrome-rs-*.crate target/package/loxodrome-rules-*.crate
do
  dir=${archive%.crate}
  DOCS_RS=1 RUSTDOCFLAGS="--cfg docsrs -Z unstable-options --generate-link-to-definition -D warnings" \
    cargo doc --offline --locked --no-deps --target x86_64-unknown-linux-gnu \
    --manifest-path "$dir/Cargo.toml"
  RUSTDOCFLAGS="-D warnings" cargo test --offline --locked --doc --manifest-path "$dir/Cargo.toml"
done
```

Both archives passed this check offline with a populated Cargo cache.
The extracted distance library passed 17 doctests. The rule library
passed 15, including four compile-only examples that use host imports.

Open `target/x86_64-unknown-linux-gnu/doc/` under each extracted directory.
Check the examples, links to guides and feature choices. The optional
Python and explanation interfaces are also checked by `make docs` in
the checkout.

## Owner checklist

1. Resolve [the findings](rustdoc-review.md), especially the native memory
   assumptions. Agree on the supported surface before promising compatibility.
2. Verify the names, account email, two-factor authentication and crate
   ownership on crates.io. Use a scoped credential outside the repository.
3. Review the MIT terms, repository, README, categories, keywords, version,
   lockfile and docs.rs settings. Check the release commit on main and CI.
4. Remove `publish = false` only in the two reviewed manifests as an
   owner change. Repeat the package checks and run `cargo publish --dry-run
   --locked -p NAME` for each. Confirm that the release archive matches
   the reviewed files.
5. The owner runs `cargo publish --locked -p NAME` once per approved
   crate. Check the registry entry and the docs.rs build log before the
   next upload. Check maintainers and install from the registry in a
   clean project. An uploaded version cannot be overwritten. Yank a
   bad version if necessary and release a corrected one.
