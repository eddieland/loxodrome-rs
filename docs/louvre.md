# Keep one page for a park

Install the MCP client with `pip install 'loxodrome[louvre]'`. In [Louvre](https://pypi.org/project/eddieland-louvre/), choose the namespace your readers use and mint a bearer token there. Save just the token in a file you own outside the checkout. Give it mode `600` or `400`.

## First inspection

Run in a trusted rules folder. The local address defaults to `http://127.0.0.1:8437`.

```sh
export LOUVRE_TOKEN_FILE="$HOME/.config/louvre/willow.token"
lox report --map willow.json --to louvre --dry-run
lox report --map willow.json --to louvre
```

Both write the [offline inspection](report-file.md) to `report.html`. Check the title, address, page size and omissions on the dry run. It makes no connection. The second command prints the URL, artifact ID and version. Send the URL to readers. Keep the ID with this map.

From a [kept judgement](keep.md), run `lox report run.lox --to louvre --dry-run`.
Remove `--dry-run` to publish the inspection after replay checks the answer.
The whole map and compiled modules stay in `run.lox`. The same inspection
privacy considerations apply to the page.

## Next inspection

```sh
lox report --map willow.json --to louvre --artifact park-7
```

Replace `park-7` with your ID. Comments follow passages whose words stay the same. Select the swing ID and its measurements. Use the local file to print.

Omitting `--artifact` always starts a new page, even with the same title. If the artifact is gone or the token cannot access it, check the ID and namespace. The command never tries a replacement.

From Python, publish an existing trusted inspection without judging again.

```python
from pathlib import Path

from loxodrome.rules.report.louvre import publish

published = publish(Path("report.html"), artifact_id="park-7")
if published:
    print(published.url)
```

## From CI

Set `LOUVRE_TOKEN` from a secret in a trusted job. Leave `LOUVRE_TOKEN_FILE` unset. Store the ID in a variable for this map.

```sh
lox report --map willow.json --out west.html --to louvre \
  --address https://louvre.example.org --title "Willow Park" \
  --artifact "${WILLOW_ARTIFACT:?Set the artifact ID}"
```

A confirmed publish keeps the inspection’s exit code, including 4 for findings. **5 means publication was not confirmed.** The command names the local file. After a timeout, check Louvre for a new version before retrying.

## What leaves the machine

Only an explicit publish sends a page. The client calls `artifact_publish` at `/mcp` with the title, HTML, optional ID and `loxodrome` as origin when supported. It refuses redirects. Use HTTPS away from this machine. `--allow-http` exposes both the token and the page to anyone who can read the connection.

Review IDs, locations, nearby drawings, rule text, diagnostics, recorded passes and run details before sharing. The page carries the evidence in the inspection, including rows hidden by filters. If the HTML would exceed 2,000,000 characters, the client packs the data and, if needed, shares fewer rows across rules. Even errors can be left out. The header lists omissions and the counts cover the whole run.
