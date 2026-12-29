// Run the printer to completion before replacing the file an editor may have open.
// Like Python generation this needs exclusive access to the folder.
import { spawnSync } from "node:child_process";
import {
  accessSync, chmodSync, closeSync, constants, copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync, openSync,
  readFileSync, renameSync, rmSync,
} from "node:fs";
import { join } from "node:path";

const [folder, printer, ...args] = process.argv.slice(2);
const file = join(folder, "kinds.ts");
const cache = join(folder, ".lox_cache");
const previous = join(cache, "kinds.ts.last");

function refresh(temp) {
  const staged = join(temp, "source");
  const fd = openSync(staged, "wx");
  try {
    const run = spawnSync(printer, [...args, "typescript", join(folder, "schema.toml")], {
      stdio: ["ignore", fd, "inherit"],
    });
    if (run.error) throw run.error;
    if (run.status !== 0) return run.status ?? 1;
  } finally {
    closeSync(fd);
  }

  const old = lstatSync(file, { throwIfNoEntry: false });
  if (old && !old.isFile()) throw new Error(`${file} needs to be a regular file. Move it aside and try again.`);
  const current = old && readFileSync(file);
  const same = current?.equals(readFileSync(staged));
  if (current && !same) {
    if (!existsSync(previous) || !current.equals(readFileSync(previous))) {
      throw new Error(`${file} may contain edits. Move it aside, rerun make and compare both copies.`);
    }
    if (!(old.mode & 0o222)) throw new Error(`${file} is read-only.`);
    accessSync(file, constants.W_OK);
    chmodSync(staged, old.mode & 0o777);
  }
  // Only remember bytes we produced. A lost receipt can be restored by an exact match.
  const receipt = join(temp, "last");
  copyFileSync(staged, receipt);
  renameSync(receipt, previous);
  if (!same) renameSync(staged, file);
  return 0;
}

try {
  mkdirSync(cache, { recursive: true });
  const temp = mkdtempSync(join(cache, "kinds-"));
  try {
    process.exitCode = refresh(temp);
  } finally {
    rmSync(temp, { recursive: true });
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
