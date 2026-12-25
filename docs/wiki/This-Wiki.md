# This wiki

**The source is the folder `docs/wiki` of the repository.** Change a page there, beside the code that it describes. A merge to `main` publishes the folder. The wiki is a copy of it: an edit in GitHub's own editor is gone after the next merge.

## What belongs here

A page says how a part works now, why it is so, what holds, and what would break it. It is for whoever changes that part.

| Stays elsewhere | Where |
| --- | --- |
| How to use something | The [README](https://github.com/eddieland/loxodrome-rs/blob/main/README.md) |
| How to write a rule | [AGENTS.md](https://github.com/eddieland/loxodrome-rs/blob/main/AGENTS.md) |
| What a rule and a host owe each other | The [contract](https://github.com/eddieland/loxodrome-rs/blob/main/contract.md) |
| What one function takes and gives | The text above it in the code |

If something stands there already, link to it. The same thing in two places is soon two different things.

## How a page is written

- One subject to a page, in the present tense. How it is now comes first.
- Short sentences and plain words. Examples come from the playground and from `tests/park`.
- Say what was tried and dropped only if it keeps somebody from trying it again.
- Give a number only if it stands in the code, or if a command here prints it. Name the file or the command.
- Name the test that would fail if a claim were no longer true. Then a reader can check it, and so can you.

A link to a page is `[[Text|Page Name]]` or `[[Page Name]]`. The file of the page has `-` in place of each space. A link to a file is its whole address on GitHub, because a page of a wiki does not lie beside the code. Each page stands in `_Sidebar.md`. Every file in the folder is published, so nothing else lies there.

## How it is checked

[eddieland/actions](https://github.com/eddieland/actions) has the check and the step that publishes. The check looks whether each link to a page, a heading or a file of this repository leads somewhere, and whether the sidebar has each page. It is one file in Python and needs nothing else, so you can run it before you push. From the root of the repository:

```bash
curl -fsSL https://raw.githubusercontent.com/eddieland/actions/main/check-wiki/check_wiki.py | python3 - docs/wiki
```

**No check says whether a page is still true.** That is for whoever changes the code, and for whoever reviews the change.
