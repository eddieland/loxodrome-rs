# Give an agent the rule guides

In a project using the wheel, run this at the project root.

```sh
lox skills
lox skills --check
```

The first command installs or updates the six skills from that package.
It works offline. Commit the installed folders, the relative links and
`.agents/skills/.loxodrome.json` with your dependency lock. The JSON
records the contents last installed. The check writes nothing. Use it
in CI after installing the locked package. Exit 0 means a match, 1
means missing files, changes or a different edition, 2 means a setup
problem.

Run the first command again after changing the package. It checks all
destinations before updating. If you changed a page, it names the
conflict and leaves the project alone. Move the file aside, run again
and compare the two. Keep project instructions in your own file.
Other skills stay in place. Use a filesystem and Git checkout that
preserve symbolic links.

## Where they load

| Client | Project directory used here |
| --- | --- |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/` |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/` |
| [OpenCode](https://opencode.ai/docs/skills/) | `.agents/skills/` is also discovered. Its own directory is `.opencode/skills/`. |

In a project the files live under `.agents/skills/` with one relative
link per skill under `.claude/skills/`. No third copy is needed.
In this checkout both directories point to the [package source](../loxodrome/src/loxodrome/skills).
Skip installation here. Edit that source alone.

I checked the installed clients' local help and discovery in a fresh
Git project. The documentation sites above were unavailable here.
The initialization command list, the app server's `skills/list`
and `opencode debug skill` each found all six.

## Check a port

Start the mechanical part of review with
`lox try rules/bin_fill.py --map map.json --json`, using your own paths.
It checks types, the build and examples. Read warnings and missed branches.
`lox said . bin.fill` shows the declared id, limits, examples and reasons.
Neither proves that the examples cover the promise or the owner approved
any change. Use the [port checklist](../loxodrome/src/loxodrome/skills/lox-port/SKILL.md#ready-to-keep)
for the rest.

If review needs one evidence file, add a `--review` option to `try`.
This is a proposal. Include the declaration, engine version, example
and fuzz results, similar rules and a map run with passes. Leave
approval, the choice of edges, word stability and reconciliation
with the old system to the reviewer.

[Trial tasks and results](skill-trials.md) · [Command and example test](../tests/test_skills.py)
