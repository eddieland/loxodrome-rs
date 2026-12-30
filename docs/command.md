# Shell completion for lox

Run just one line, in Bash, Zsh (after compinit), or Fish respectively.

```sh
source <(lox completion bash --text)
source <(lox completion zsh --text)
lox completion fish --text | source
```

The command prints a script and edits no files. It points to this installation's
Python and completion helper. Tab ignores PYTHONPATH, site startup hooks
and user packages. Source it again after moving or upgrading the installation. To keep it, put the line in your own shell startup file.
Try Tab after `lox check . bin`, `lox find . Bin.`, or `lox judge . --profile `.
For finding keys, put the evidence first, e.g. `lox explain --report run.lox `
or `lox explain --report run.json `. With no explicit file it looks for
`*.lox`, `run.json` and `report.json` here. It reads the saved findings,
including trials, without invoking a judge. Profiles are TOML file suggestions
from the project, profiles and data folders. The shell handles ordinary paths.

Tab reads literal declarations near the start of source files (first 64 KiB).
Computed names can be missing and commented or invalid declarations can appear.
It reads up to 16 MiB per report, including preceding expanded slots of a kept
run. It does no source imports, type checking, compiling or cache writes.
