// `node check.mjs TSCONFIG.json`: checks types, and what `lint.mjs` knows, in all of its files.

import { problems, withProject } from "./project.mjs";

const said = await withProject(process.argv[2] ?? "tsconfig.json", problems);
if (said.length) {
  console.log(said.join("\n"));
  process.exitCode = 1;
}
