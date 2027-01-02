// Asks TypeScript about the files of a project: `check.mjs` about all of them, and `build.mjs` about each rule.

import { existsSync, readFileSync } from "node:fs";
import { relative, resolve } from "node:path";
import { SyntaxKind as Is } from "typescript/ast";
import { API } from "typescript/sync";

import { lint } from "./lint.mjs";

const flat = ({ text, messageText, messageChain, next }) =>
  [typeof messageText === "object" ? flat(messageText) : (messageText ?? text), ...(messageChain ?? next ?? []).map(flat)].join("\n  ");

/** Lines and columns of a file, from 1: of a place, and of a stretch with its length on the first line. */
export function places(path) {
  const text = readFileSync(path, "utf8");
  const starts = [0, ...[...text.matchAll(/\n/g)].map(({ index }) => index + 1)];
  return (start, end = start) => {
    let line = 0;
    for (let above = starts.length; line + 1 < above;) {
      const middle = (line + above) >> 1;
      if (starts[middle] <= start) line = middle;
      else above = middle;
    }
    const until = Math.min(end, starts[line + 1] - 1 || text.length);
    return [line + 1, start - starts[line] + 1, Math.max(1, until - start)];
  };
}

/** From where to where the lists, tables and sets stand that the constants at the top of a file hold. */
export function constants(source) {
  const isOne = ({ initializer: one }) => {
    while (one && [Is.ParenthesizedExpression, Is.AsExpression, Is.SatisfiesExpression].includes(one.kind)) one = one.expression;
    return [Is.ArrayLiteralExpression, Is.ObjectLiteralExpression, Is.NewExpression].includes(one?.kind);
  };
  return source.statements
    .flatMap((one) => (one.kind === Is.VariableStatement ? one.declarationList.declarations : []))
    .filter(isOne).map(({ initializer }) => [initializer.getStart(), initializer.end]);
}

/** Open the project of a file such as `tsconfig.json`. */
export function open(config) {
  const { projects: [project], close } = openAll([config]);
  return { ...project, close };
}

/** The same for several at once, which share what they read. */
export function openAll(configs) {
  const missing = configs.find((config) => !existsSync(config));
  if (missing) {
    console.error(`there is no ${missing} in ${process.cwd()}: run this in the folder that has it`);
    process.exit(1);
  }
  const api = new API();
  const paths = configs.map((config) => resolve(config));
  // They come back in another order.
  const opened = new Map(api.createSnapshot({ openProjects: paths }).getProjects().map((one) => [one.configFileName, one]));
  return { projects: paths.map((path) => ({ program: opened.get(path).program, checker: opened.get(path).checker })), close: () => api.close() };
}

export function told(path, start, text) {
  const [line, column] = places(path)(start);
  return `${relative("", path)}:${line}:${column}: ${text}`;
}

/** What is wrong with these files, or with all of the project, one text for each. */
export function problems({ program, checker }, files) {
  const said = [];
  for (const one of [
    ...program.getConfigFileParsingDiagnostics(), ...program.getProgramDiagnostics(),
    ...program.getSyntacticDiagnostics(files), ...program.getSemanticDiagnostics(files),
  ]) {
    const name = typeof one.file === "string" ? one.file : (one.file?.fileName ?? one.fileName);
    let text = flat(one);
    if (/Property 'nearest' does not exist on type 'GeoLine|type 'Ground'.*type 'Place'/.test(text)) {
      text += " Call nearest on the line itself and place() on the point itself, as in slide.nearest(post.place()).";
    }
    if (name && [2345, 2554].includes(one.code)) {
      const start = one.start ?? one.pos ?? 0;
      const source = program.getSourceFile(name).text;
      const atMethod = one.code === 2554 && source.startsWith(".changeOver", start - 1);
      if (atMethod || /\.changeOver\s*\(\s*$/.test(source.slice(0, start))) {
        text += " Give one positive finite length, as in heights(line).changeOver(meters(5)).";
      }
    }
    // Keep the check inside the loop, where a later assignment can undo it.
    if ([18047, 18048, 18049].includes(one.code)) {
      const subject = text.match(/^'([^']+)'/)?.[1] ?? "value";
      const test = one.code === 18049 ? "== null" : one.code === 18048 ? "=== undefined" : "=== null";
      text += `. Before this use write \`if (${subject} ${test}) …\` and handle that case, or check each new value before assigning it`;
    }
    said.push(name ? told(name, one.start ?? one.pos ?? 0, text) : text);
  }
  if (said.length) return said;
  const own = files ?? program.getSourceFileNames().filter((name) => !name.includes("/node_modules/") && !name.endsWith(".d.ts"));
  return own.flatMap((name) => lint(checker, program.getSourceFile(name)).map(({ start, text }) => told(name, start, text)));
}
