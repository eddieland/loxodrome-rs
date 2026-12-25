// `node check.mjs TSCONFIG.json`: checks types, and what `lint.mjs` knows, in all of its files.

import { open, problems } from "./project.mjs";

const project = open(process.argv[2] ?? "tsconfig.json");
const said = problems(project);
project.close();
if (said.length) {
  console.log(said.join("\n"));
  process.exitCode = 1;
}
