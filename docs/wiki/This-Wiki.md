# This wiki

**Edit `docs/wiki` in the repository.** Change a page beside the code it describes. A merge that changes this folder on `main` [publishes the wiki](https://github.com/eddieland/loxodrome-rs/blob/main/.github/workflows/wiki.yml). The next publication overwrites edits made in GitHub's wiki editor.

## What belongs here

Write for someone reading this part of the code for the first time. Open with the question they came to answer. Explain how it works now, why, what holds and what would break it.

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
- Distinguish a possible alternative from one the project tried. Mark guesses in [[Roadmap]] and give the evidence for their order.
- Give a number only if it stands in the code, or if a command here prints it. Name the file or the command.
- Name the test that would fail if a claim were no longer true. Run the commands. Copy output from the run and say which part you kept.

A link to a page is `[[Text|Page Name]]` or `[[Page Name]]`. The file of the page has `-` in place of each space. A link to a file is its whole address on GitHub, because a page of a wiki does not lie beside the code. Add each page to `_Sidebar.md`. Every file in the folder is published.

Use small Mermaid diagrams for a sequence of calls. Check the arrows and labels in both themes. Put geometry in `images/` as SVG and use a full raw file address like the one in [[A tour]]. Describe what matters in the alternative text. An image pointing at `main` appears there only after merge.

## How it is checked

[CI](https://github.com/eddieland/loxodrome-rs/blob/main/.github/workflows/ci.yml) runs the wiki check. If [check_wiki.py](https://github.com/eddieland/actions/blob/main/check-wiki/check_wiki.py) is available, run it with Python 3 from the repository root and pass `docs/wiki` as its argument. It needs only the standard library.

For a local check without that file, resolve page names, headings and repository paths against the checkout. Compare the sidebar with every page. Check incoming links from the README and contract too. Keep any local check script outside this folder.

**No check says whether a page is still true.** That is for whoever changes the code, and for whoever reviews the change.
