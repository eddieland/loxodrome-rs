// Direct Node runs need the same Cargo freshness check as the make targets.
// ES modules run once, even when several checks import the page host.
import "./root.mjs";
import { spawnSync } from "node:child_process";

export function build(file) {
  const result = spawnSync("make", ["-s", "--no-print-directory", file], { stdio: "inherit" });
  if (result.status !== 0) {
    console.error(`Cannot build ${file}. Run make ${file} from the checkout root.`);
    process.exit(1);
  }
}

build("page/engine.wasm");
