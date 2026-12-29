// Only the short-lived private declaration process installs these hooks.
import fs, { copyFileSync, existsSync, mkdirSync, statSync, writeFileSync } from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

/** Stage data on demand. Record even unsuccessful lookups before user code can catch the error. */
export function observe(root, output) {
  const reads = new Set();
  const data = join(dirname(root), "resources");
  const exists = existsSync;
  const stat = statSync;
  let failed;
  function resource(name, copy) {
    if (typeof name === "number") return name;
    const path = resolve(name instanceof URL ? fileURLToPath(name) : String(name));
    const local = path.startsWith(data + sep);
    if (!local && path.startsWith(dirname(root) + sep)) return name;
    const source = local ? path.slice(data.length) : path;
    reads.add(source);
    if (!copy) return local ? source : name;
    if (!exists(source)) return name;
    const dest = join(data, source);
    try {
      if (!stat(source).isFile()) return source;
      if (!exists(dest)) {
        mkdirSync(dirname(dest), { recursive: true });
        copyFileSync(source, dest);
      }
    } catch (error) {
      failed = `cannot stage ${source}: ${error.message}`;
      throw error;
    }
    return dest;
  }
  for (const api of [fs, fs.promises]) {
    for (const method of [
      "readFile", "readFileSync", "createReadStream", "openAsBlob", "open", "openSync",
      "stat", "statSync", "lstat", "lstatSync", "exists", "existsSync", "access", "accessSync",
      "realpath", "realpathSync", "readlink", "readlinkSync", "readdir", "readdirSync", "opendir", "opendirSync",
    ]) {
      const original = api[method];
      if (!original) continue;
      const open = method === "open" || method === "openSync";
      const read = open || method.startsWith("readFile") || method === "createReadStream" || method === "openAsBlob";
      api[method] = Object.assign(function (name, ...args) {
        // Never redirect a write to a file in the original checkout.
        if (open && ![undefined, "r", 0].includes(args[0])) return original.call(this, name, ...args);
        return original.call(this, resource(name, read), ...args);
      }, original);
    }
  }
  syncBuiltinESMExports();
  process.on("exit", () => {
    if (output) writeFileSync(output + ".data", JSON.stringify([...reads]));
    if (failed) {
      console.error(failed);
      process.exitCode = 1;
    }
  });
}
