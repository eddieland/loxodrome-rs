// Asks TypeScript about the files of a project: `check.mjs` about all of them, and `build.mjs` about one rule.

import { channel } from "node:diagnostics_channel";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { relative, resolve } from "node:path";
import { SyntaxKind as Is } from "typescript/ast";
import { API } from "typescript/sync";
import { serverFS } from "typescript/fs";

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

// Ask the real checker which files it tried, including inherited JSONC
// settings and missing modules. The checker still performs every read.
function observed(output) {
  if (!output) return undefined;
  const inputs = new Set();
  const record = (path) => {
    inputs.add(path);
    return serverFS.useOS;
  };
  process.on("exit", () => writeFileSync(output, JSON.stringify([...inputs])));
  return {
    readFile: record, fileExists: record, directoryExists: record, getAccessibleEntries: record,
    realpath: record, stat: record, writeFile: serverFS.useOS, removeFile: serverFS.useOS,
  };
}

/** Open the project of a file such as `tsconfig.json`. */
export function open(config) {
  if (!existsSync(config)) {
    console.error(`there is no ${config} in ${process.cwd()}: run this in the folder that has it`);
    process.exit(1);
  }
  // The synchronous API unrefs its checker and kills it on close. Keep
  // Node alive until it collects the exit, even on a rejected save. Only
  // observe the spawn inside this constructor, never the rule declaration.
  const children = channel("child_process");
  let server;
  const remember = ({ process }) => { server = process; };
  children.subscribe(remember);
  let api;
  try {
    api = new API({ fs: observed(process.env.LOX_WATCH_INPUTS) });
  } finally {
    children.unsubscribe(remember);
  }
  function close() {
    api.close();
    server?.ref();
  }
  try {
    const { program, checker } = api.createSnapshot({ openProjects: [resolve(config)] }).getProjects()[0];
    return { program, checker, close };
  } catch (error) {
    close();
    throw error;
  }
}

/** Close the checker even when a check fails partway through. */
export async function withProject(config, check) {
  const project = open(config);
  try {
    return await check(project);
  } finally {
    project.close();
  }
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
