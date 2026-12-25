# Release the Python package

Only a maintainer does this. The workflow [`release.yml`](../.github/workflows/release.yml) checks everything and builds the wheels. **It uploads nothing unless it is told to.**

1. Write the version into the manifests and lock files, and merge that as a pull request, "Release v1.2.3":

   ```bash
   python3 .github/scripts/version.py set 1.2.3
   ```

2. Tag the commit on `main` with `v1.2.3` and push the tag. That is a rehearsal: the run "Release Publishing" checks and builds, and keeps the wheels for 7 days. Install one of them into an empty environment and try it.
3. Start "Release Publishing" by hand, choose the tag in place of a branch, and tick `publish_live`. On a branch it uploads nothing.

What is on PyPI cannot be replaced, only hidden ("yanked"). For a mistake, release the next version.

- PyPI trusts this repository, the file `release.yml` and the environment `pypi` by name, so no password is stored. Whoever renames one of them has to change it at PyPI too.
- In the settings of the repository, the environment `pypi` allows tags `v*` only, and asks a maintainer before it runs. GitHub makes it without either if nobody made it first.
- There are wheels for Linux on x86-64, and the source for everything else.
