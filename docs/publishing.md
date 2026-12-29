# Release loxodrome
1. On clean, current `main`, run `bash .github/scripts/prepare.sh 0.1.1` and merge its PR.
2. Wait for `ci-passed` on the merged commit on `main`. Replace `SHA` below with its full commit ID.
3. Run `gh release create v0.1.1 --target SHA --title v0.1.1 --generate-notes` once.
4. Check the commit in Actions. Approve `pypi`, then `npm`. [Dry runs, safeguards and retries](release-design.md)
