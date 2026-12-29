// Lets Node run rules in TypeScript: only to ask what a rule says about itself, and to test the compiler.

import { existsSync, readFileSync, realpathSync } from "node:fs";
import { registerHooks, stripTypeScriptTypes } from "node:module";
import { dirname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

/** For the real path of each file of the user, from where to where the lists, tables and sets stand that its constants hold: `constants`. */
export const written = new Map();

const copies = new Map();
/** Source checked for a declaration URL, including for errors in a helper. */
export function checkedPath(url) {
  return fileURLToPath(copies.get(url) ?? url);
}

const stays = "what a constant at the top of a file holds stays as it is written, because the compiled rule has it like that. "
  + "Change a copy, such as `[...list]`";
/** The compiler reads a constant as it is written. So nothing may change it, whatever name it goes by. */
globalThis._still = function still(value) {
  if (Object.isFrozen(value)) return value;
  if (value instanceof Set) {
    value.add = value.delete = value.clear = () => {
      throw new TypeError(stays);
    };
    return Object.freeze(value);
  }
  const isOurs = Array.isArray(value) || (value && Object.getPrototypeOf(value) === Object.prototype);
  if (!isOurs) return value;
  Object.values(value).forEach(still);
  return Object.freeze(value);
};
/** What went wrong while a file was read, in words for whoever wrote it. */
export function toldOf(wrong) {
  if (!(wrong instanceof Error)) return String(wrong);
  const isStill = wrong instanceof TypeError && /read only property|not extensible|Cannot delete property/.test(wrong.message);
  return isStill ? stays : wrong.message;
}

/** From now on a rule can be imported. `core` is the script that stands for the engine. Gives the address of `rules.ts`. */
export function scripts(core) {
  process.removeAllListeners("warning");
  const lox = pathToFileURL(join(import.meta.dirname, "rules.ts")).href;
  // Resolve imports against the checked copies. Give each declaration its
  // original directory layout under the private resource tree. Relative
  // reads beside import.meta.url then work through links and above the
  // checkout, without giving a write beside that URL the original file.
  const root = process.env.LOX_DECLARATION_ROOT;
  registerHooks({
    resolve(name, context, next) {
      if (name === "loxodrome/rules") return { url: lox, shortCircuit: true };
      if (name === "core") return { url: `data:text/javascript,${encodeURIComponent(core)}`, shortCircuit: true };
      if (!root) return next(name, context);
      const parentURL = copies.get(context.parentURL) ?? context.parentURL;
      const result = next(name, { ...context, parentURL });
      if (!result.url.startsWith("file:") || !result.url.endsWith(".ts")) return result;
      const path = fileURLToPath(result.url);
      if (!path.startsWith(root + sep)) return result;
      const source = resolve(relative(root, path));
      const actual = existsSync(source) ? realpathSync(source) : source;
      const url = pathToFileURL(join(dirname(root), "resources", actual)).href;
      copies.set(url, result.url);
      return { ...result, url };
    },
    // Types become spaces, so each line keeps its number.
    load(url, context, next) {
      if (!url.endsWith(".ts")) return next(url, context);
      const path = checkedPath(url);
      // Without its places nothing would keep its constants as they are.
      if (written.size && !written.has(path) && url !== lox) throw new Error(`nobody looked at the types of ${path}`);
      let source = stripTypeScriptTypes(readFileSync(path, "utf8"));
      for (const [start, end] of (written.get(path) ?? []).toReversed()) {
        source = `${source.slice(0, start)}_still(${source.slice(start, end)})${source.slice(end)}`;
      }
      return { format: "module", source, shortCircuit: true };
    },
  });
  return lox;
}
