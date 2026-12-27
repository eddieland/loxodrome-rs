# Autopilot for OpenCode 2

Give one session a goal. Autopilot answers routine questions, runs your project check after edits and collects decisions for you. It never answers an OpenCode permission prompt.

**Trial version. Use it in a trusted local project with restricted permissions.** It missed one scope expansion in 30 unseen conversations. Keep deployments, money and other external actions behind OpenCode permissions.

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

Start with **`/autopilot Fix the park rule. Run the six examples.`** The line above the composer shows progress. **`/autopilot off`** stops it. Sending a normal prompt takes over. The final report lists questions, recommendations and decisions.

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

Already asked for two issues and the agent found five? Autopilot quotes your request and leaves three for you. Rules go first. Only an unknown goes to the session provider. Set `model` to a model ID on that provider or `false` for rules alone.

[Watch the terminal recording](docs/park.cast) · [Results on 90 fresh conversations](docs/blind.md) · [Original 88](docs/questions.md) · [How it works](docs/findings.md) · [Tests, replay and limits](docs/testing.md)

![Park run showing a failed example, a repair and one decision](docs/park.svg)
