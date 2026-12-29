// Read a batch without importing a rule or executing its examples. The full
// builder obtains these declarations by executing the author's module.
import { readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { SyntaxKind as Is } from "typescript/ast";

import { open, places } from "./project.mjs";
import { judgeOf, read } from "./read.mjs";

const folder = resolve(process.argv[2]);
const { layout, rules } = JSON.parse(readFileSync(0, "utf8"));
const files = rules.map((name) => join(folder, "rules", name));
const config = join(folder, "tsconfig.json");
writeFileSync(config, JSON.stringify({
  extends: resolve("tsconfig.json"), include: [], files: [...files, join(import.meta.dirname, "core.d.ts")],
}));
const project = open(config);
const { program, checker } = project;
const property = (object, name) => object?.properties?.find((p) => p.name?.text === name)?.initializer;
try {
  for (const rule of files) {
    try {
      const { judge, at } = judgeOf(program.getSourceFile(rule));
      const options = at.arguments[0];
      const takes = judge.parameters.map((p) => checker.typeToString(checker.getTypeAtLocation(p.name)));
      const labels = property(options, "shows")?.elements?.map((one) => one.text) ?? [];
      const tree = read({ ...project, layout, folder, rule, takes, labels, place: places, lintOnly: true });
      const [name, of, comparison] = property(options, "limit")?.arguments ?? [];
      if (name?.kind === Is.StringLiteral && of?.text === "Length" &&
          (!comparison || comparison.kind === Is.ObjectLiteralExpression)) {
        tree.limit = { name: name.text, of: of.text, exact: property(comparison, "exact")?.kind === Is.TrueKeyword };
      }
      console.log(JSON.stringify(tree));
    } catch (error) {
      console.log(JSON.stringify({ error: error.message }));
    }
  }
} finally {
  project.close();
}
