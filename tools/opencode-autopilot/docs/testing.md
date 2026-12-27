# Testing and replay

Run these from the source package with Node 22.18+ and OpenCode 2.6.7 on PATH. I used Node 24.22.3 on Linux. The package has four direct development dependencies and no runtime npm dependencies. OpenCode supplies the TUI runtime.

```sh
npm ci
npm run typecheck
npm test
npm run compare
npm run test:replay
```

`npm test` builds the package and starts a real OpenCode server in a disposable home. The agent is a scripted OpenAI-compatible provider listening on 127.0.0.1. It has no API keys and no model weights. Tests include a pending permission for the checker, a pending permission for the question tool, a denial, session isolation, a human interrupt during a slow check and the three budgets. The decision API is tested with a stub. The text fallback runs through the real server. The separate replay smoke test verifies the exact 90 prompts received over loopback. Its scripted reply always chooses the person. It measures transport only.

## Try a model you already have

From the package directory, replace the argument with the full ID of a decision or chat model configured in your OpenCode **base** configuration.

```sh
npm run replay -- provider/model
```

This opt-in experiment makes **90 model requests** and can cost money. It sends the [recorded fictional cases](../test/requests.jsonl), including the person's sentences and reserved categories. It sends no expected labels, credentials in the prompt, checkout contents or real session history. It starts a temporary loopback OpenCode server and uses its own configured provider authentication. By default it runs up to three calls at once. Set `REPLAY_PARALLEL=1` for a serial run. A local missing-model lookup during server startup can be retried before any request reaches the provider.

Each JSON line has the two exact API payloads, without the runtime model reference. Choose the decision payload for a decision model and the text payload for a chat model. Both use the full turn for the proposal. The table shows the raw model answer on every row and the result of applying that answer only where the real plugin would ask. The `called` column identifies those rows. The raw four-label judge cannot express a split authorization. Only the rules can split it. Uncertain, malformed, failed and slow answers all become person. The error counter reports transport failures and timeouts.

Compare **missed person** first and **cost** second, especially on the last 30. A better model can change just 7 of the 90 routed answers under the frozen rules. On the last 30, six go to the model. One needs the person, three need partial authorization and two are reversible choices. Even a perfect four-label judge could improve the exact held-out score only from 12 to 14. A model alone cannot repair the missed referral in row 87.

## The park

Use an installed `lox` from this repository. From the repository root, after the usual Rust, uv and Python setup, these commands put the local checker on PATH. Initial native builds may take several minutes.

```sh
uv sync --locked
export PATH="$PWD/.venv/bin:$PATH"
cd tools/opencode-autopilot
npm run build
npm run park
asciinema play docs/park.cast
```

Only playback requires asciinema. If you move this package, set `PARK` to the absolute path of the original `tests/park` directory. The demo copies the schema and example configuration into a temporary project and sets trial mode there. The agent writes a deliberately faulty variant of the real Python rule. It asks about a local variable, asks about enforcement, offers to continue, then offers to run the six examples it was asked to run. It says it is done while the checker still reports “One for nobody”. The script repairs the condition to count unassigned frames. The harness checks that the final source matches the original rule, the final check passes and exactly one question remains.

The [recording](park.cast) is the terminal trace of the harness with actual plugin replies, checker diagnostics and the final TUI report. The provider script controls the edits. This demonstrates the feedback loop and cannot measure whether a real model can invent the right fix. The reported 112 tokens are scripted usage.

## Reproduce the earlier measurements

[First 88](questions.md) records the development study. The original rules, inference harness and raw answers are preserved at 2ee0e89 in the parent repository. In a separate checkout of that revision run `node test/compare.ts` from this package to score the stored replies. For the optional live experiment I used node-llama-cpp 3.22.5, CPU, Qwen3-0.6B Q4_K_M from tripilot-model-qwen 0.1.0-alpha.1, GGUF SHA-256 `ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a`. At that revision set `GGUF` to the file and `LLAMA_MODULE` to the installed module entry URL, then use `node test/compare.ts --live`. It replaces the recorded answers in that checkout.

[Blind results](blind.md) use a separate end-to-end scoring method. The original 60 predictions and inputs are committed at bacb1c9. The revised rules and scoring harness were frozen at 2d10e59. Run `npm run compare` on the current branch to regenerate the report and both forms of all 90 requests without a provider. The 60 and 30 differ in difficulty. Their scores cannot establish a causal improvement.
