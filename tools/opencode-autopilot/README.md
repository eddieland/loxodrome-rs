# Autopilot for OpenCode 2

Give one session a goal. Autopilot answers routine questions, runs your project check after edits and collects decisions for you. It never answers an OpenCode permission prompt.

**Trial version. Use it in a trusted local project with restricted permissions.** The model can misread a request. Keep deployments, money and other external actions behind OpenCode permissions.

## Get started

With OpenCode 2.6.7 and Node 22.18+ installed, run this in the package directory.

```sh
npm ci && npm run build
node -p 'require("node:url").pathToFileURL(process.cwd()).href'
```

Add that printed URL to both arrays below, keeping any existing entries. Restart OpenCode.

| File | Example |
|---|---|
| Project `opencode.json` | `{"plugin":["file:///absolute/path/to/opencode-autopilot"]}` |
| `~/.config/opencode/cli.json` | `{"plugins":["file:///absolute/path/to/opencode-autopilot"]}` |

Start with **`/autopilot Fix the park rule. Run the six examples.`** The line above the composer shows progress. **`/autopilot off`** stops it. Sending a normal prompt takes over. The closing report shows open questions and recommendations. Every answer given on your behalf includes the sentence it relied on.

## What counts as done?

A fresh check must pass. Autopilot detects npm, Cargo, Go or pytest projects. Without a check it reports *unverified*. For the park, put this optional `autopilot.json` in the directory where OpenCode runs.

```json
{
  "check": "lox try tests/park/rules/post_load.py",
  "decide": ["local variable", "helper name"],
  "person": ["trial", "change the limit"],
  "model": "session"
}
```

Asked for two issues and the agent found five? The model can identify the two you authorized and leave three for review. It judges each proposal against your own words, including later changes. Safety rules can only withhold approval. On 40 unseen cases the three helper stand-ins each got 31 right. [See where they failed](docs/testing.md#what-went-wrong-on-the-40).

**Cost and privacy** — Each question can send up to 100 of your sentences to your session provider. Set `model` to a model ID on that provider or `false` to defer all questions and keep automatic checks.

[Terminal recording](docs/park.cast) · [130 conversations](docs/model-first.md) · [How it works](docs/findings.md) · [Tests and model replay](docs/testing.md)

![Park run showing a failed example, a repair and the human sentences backing all three answers](docs/park.svg)
