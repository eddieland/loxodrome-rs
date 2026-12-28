# Switch on the Python manual

1. Import `eddieland/loxodrome-rs` on Read the Docs. Choose English and the
   normal multi-version URLs. Leave the config path as `.readthedocs.yaml`.
2. After the site lands on `main`, set that branch as the default branch.
   Build **latest** and make it the default version. Check that a push to
   `main` triggers a build. Leave the GitHub wiki and its workflow alone.
3. Use the site's own search and version links. Turn off optional add-ons,
   analytics and adverts where available. Check requests and cookies on the
   hosted page before announcing it. Hosting plans can add scripts or ads
   outside this build. If they cannot be disabled, check with the host first.
4. Open `/en/latest/`, follow the tutorial, search for `open_map` and try a phone.
5. At the first release, enable **stable** for the newest release on Read
   the Docs. Set the project environment variable `LOX_STABLE=1` and rebuild
   both versions. Follow the sidebar links both ways. Keep **latest** on
   `main`. Check the wheel instructions against PyPI before sending readers
   there.
