# Maintain the Python manual

## Builder choice

Both builders produced a sample page with `Point`, `geodesic_distance`,
`InvalidLatitudeError` and `AtMost`. Read the Docs supports both.
MkDocs Material with mkdocstrings read the stubs directly but showed the
native exception as an assignment. The Material build announced that
maintenance ends on 5 May 2027. Sphinx and MyST have recent releases.
Sphinx with autodoc rendered the exception and typed signatures once the
two native modules were loaded from their stubs.

## Build and check

Run `make docs-site` and open `target/docs-site/index.html`.
The build uses uv and the pinned Python requirements. It imports the
Python source, so use a trusted checkout. It needs no Rust or project
wheel. [The configuration](python/conf.py) uses MyST for the guides and
autodoc directives in the reference. Include existing Markdown at its
source. Keep the wiki as it is.

Run `make docs-site-test` with rustup and a C compiler. This builds the
wheel, tries the rendered examples, checks exported names and matches
every help block against the installed command. It checks local links,
fragments and assets. Links to repository files resolve against the
checkout. The theme credit is the one allowed third-party link.

The checks replay both archives in empty folders and read the trial
answers from both inspection files. To exercise the browser controls
too, set `CHROMIUM` to the browser executable with Playwright available
to Node, as for the repository’s page tests. This follows **Trial 2**,
**Map** and **B** and checks the key, coordinates and measurement.

To update the pins, edit [requirements.in](python/requirements.in) and
run the command at the top of [requirements.txt](python/requirements.txt).
Check search, both themes and the phone layout again.
Build with the Python version that the tutorial installs. The checks compare
help text, and Python 3.13 wraps it differently from 3.12.

See [what the wheel did](python-findings.md) and
[the owner’s steps](read-the-docs.md).
