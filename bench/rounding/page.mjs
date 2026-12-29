import { readFileSync } from "node:fs";
import { judge } from "../../page/index.mjs";

const [map, module] = process.argv.slice(2);
const report = await judge(readFileSync("target/park.json", "utf8"),
  readFileSync(map, "utf8"), [readFileSync(module)], { recordPasses: true });
console.log(JSON.stringify(report));
