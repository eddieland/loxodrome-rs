// Record what can wake a watch. Always let Node perform the original operation,
// including failed lookups and directory reads through links.
import fs, { writeFileSync } from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

export function observe(output) {
  const files = new Set(), directories = new Set();
  for (const api of [fs, fs.promises]) {
    for (const method of [
      "readFile", "readFileSync", "createReadStream", "openAsBlob", "open", "openSync",
      "stat", "statSync", "lstat", "lstatSync", "exists", "existsSync", "access", "accessSync",
      "realpath", "realpathSync", "readlink", "readlinkSync", "readdir", "readdirSync", "opendir", "opendirSync",
    ]) {
      const original = api[method];
      if (!original) continue;
      const paths = /^(readdir|opendir)/.test(method) ? directories : files;
      api[method] = Object.assign(function (name, ...args) {
        if (name instanceof URL) paths.add(fileURLToPath(name));
        else if (typeof name === "string" || Buffer.isBuffer(name)) paths.add(resolve(String(name)));
        return original.call(this, name, ...args);
      }, original);
    }
  }
  syncBuiltinESMExports();
  process.on("exit", () => {
    writeFileSync(output + ".data", JSON.stringify([...files]));
    writeFileSync(output + ".dirs", JSON.stringify([...directories]));
  });
}
