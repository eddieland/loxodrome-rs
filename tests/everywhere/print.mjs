// Print only. The independent reference consumes the same description.
export const title = "Check a generated park.";
const id = "park.check";
const name = r => r.family === "units" ? "max_depth_mm" : "max_count";
const indent = text => text.split("\n").map(line => "    " + line).join("\n");

export function settings(r) {
  return `severity = "warning"
${name(r)} = ${r.limit}
range = [-1000000000000, 1000000000000]
why = "Check the threshold"
`;
}

export function source(r, lang, kinds = "target.everywhere.park.kinds") {
  const { family, start, steps, factor } = r;
  const py = lang === "py", ts = lang === "ts";
  const spell = (python, script, rust) => py ? python : ts ? script : rust;
  const pair = family === "pair", near = family === "near", units = family === "units";
  const kind = pair ? "Frame" : units || family === "guard" ? "Chute" : "Slide";
  const lines = [];
  const line = (...choices) => lines.push(spell(...choices));
  const age = spell("post.age_group is None", "post.ageGroup === null", "post.age_group()?.is_none()");
  const depth = spell("it.into.depth", "it.into.depth", "it.into()?.depth()?");
  const posts = lang === "rs" ? "it.posts()?" : "it.posts";
  const empty = spell("return Measured.nothing()", "return null;", "return nothing();");
  const answer = value => spell(`return Measured(${value})`, `return ${value};`, `return Ok(measured(${value}));`);
  const guard = (test, action) => py ? `if ${test}:\n${indent(action)}` : `if ${ts ? `(${test})` : test} { ${action} }`;
  const statement = value => value + (py ? "" : ";");
  const variable = (value, mutable) => line(`v = ${value}`, `${mutable ? "let" : "const"} v = ${value};`,
    `let ${mutable ? "mut " : ""}v: i64 = ${value};`);
  const remainder = (a, k) => spell(`${a} % ${k}`, `${a} - ${k} * Math.floor(${a} / ${k})`, k > 0 ? `${a}.rem_euclid(${k})` : `-(-${a}).rem_euclid(${-k})`);
  const step = ({ op, k }) => {
    if (op === "mod") return statement("v = " + remainder("v", k));
    if (op === "floor") return statement("v = " + spell(`v // ${k}`, `Math.floor(v / ${k})`, `v.div_euclid(${k})`));
    if (op === "loop") return spell(
      `for i in range(n):\n    if i == ${k}:\n        break\n    v += i + 1`,
      `for (let i = 0; i < n; i++) { if (i === ${k}) break; v += i + 1; }`,
      `for i in 0..n { if i == ${k} { break; } v += i + 1; }`);
    return statement(`v = v ${op} ${k}`);
  };

  if (family === "sum") {
    lines.push(answer(spell("sum(1 for post in it.posts)", "it.posts.length", "it.posts()?.len() as i64")));
  } else if (family === "precision") {
    // Reduced from the TypeScript spelling of integer remainder. Division
    // converts the intermediate product to a float only in that spelling.
    if (r.fromPosts) {
      line("n = len(it.posts)", "const n = it.posts.length;", "let n = it.posts()?.len() as i64;");
    }
    const product = `${factor} * ${r.fromPosts ? "n" : "2"}`;
    lines.push(answer(spell(`${product} // 2`, `Math.floor(${product} / 2)`, `${product} / 2`)));
  } else if (family === "count" || family === "overflow") {
    line("n = len(it.posts)", "const n = it.posts.length;", "let n = it.posts()?.len() as i64;");
    if (family === "count") {
      variable(`n + ${start}`, steps.length > 0);
      lines.push(...steps.map(step), answer("v"));
    } else {
      variable(`(n - 1) * ${factor} * ${factor}`, false);
      // Keep the result small without converting v to a float. Failure of
      // the intermediate multiplication must still stop a compiled rule.
      lines.push(answer("v - v"));
    }
  } else if (family === "guard" || pair) {
    const wet = spell("it.is_wet", "it.isWet", "it.is_wet()?");
    const op = r.either ? (py ? "or" : "||") : (py ? "and" : "&&");
    const none = depth + spell(" is None", " === null", ".is_none()");
    const test = pair ? age : `${wet} ${op} ${none}`;
    if (steps.length) {
      variable(2, true);
      lines.push(guard(test, statement("v = 1")), ...steps.map(step), answer("v"));
    } else lines.push(guard(test, answer(1)), answer(2));
  } else if (units) {
    line(`d = ${depth}\nif d is None:\n    ${empty}`, `const d = ${depth};\nif (d === null) { ${empty} }`,
      `let Some(d) = ${depth} else { ${empty} };`);
    const mm = `mm(${r.offset}${lang === "rs" ? ".0" : ""})`;
    lines.push(answer(ts ? `d.plus(${mm}).dividedBy(${factor})` : `(d + ${mm}) / ${factor}`));
  } else {
    variable(start, true);
    const list = near ? spell("near(Post, it.start(), meters(2))", "near(Post, it.start(), meters(2))",
      "near::<Post>(it.start(), meters(2.0))?") : posts;
    const actions = [];
    if (family === "links") actions.push(guard(age, statement("break")));
    actions.push(statement("v += 1"));
    if (family === "emit") actions.push(guard(age, statement("v += 1")));
    if (family !== "links") {
      actions.push(...steps.map(step), spell("emit(post, Measured(v))", "emit(post, { value: v });", "RULE.emit(post, measured(v));"));
    }
    const body = indent(actions.join("\n"));
    line(`for post in ${list}:\n${body}`, `for (const post of ${list}) {\n${body}\n}`, `for post in ${list} {\n${body}\n}`);
    if (family === "links") lines.push(...steps.map(step), answer("v"));
    else lines.push(empty);
  }

  const body = indent(lines.join("\n"));
  const limit = `"${name(r)}"${units ? ", Length" : ""}`;
  if (py) return `from loxodrome.rules import AtMost, Length, Measured, emit, meters, mm, near, rule
from ${kinds} import Chute, Frame, Post, Slide

@rule("${id}", version=1, limit=AtMost(${limit}${r.exact ? ", exact=True" : ""})${pair ? ", each=Frame.posts" : ""}${near ? ", reach=meters(2)" : ""})
def measure(it: ${kind}${pair ? ", post: Post" : ""}) -> Measured:
    """${title}"""
${body}
`;
  if (ts) {
    const imports = ["atMost", "rule"];
    if (units) imports.push("Length", "mm");
    if (near) imports.push("meters", "near");
    if (body.includes("emit(")) imports.push("emit");
    return `/** ${title} */
import { ${imports.join(", ")} } from "loxodrome/rules";
import { ${kind}${near ? ", Post" : ""} } from "../kinds.ts";

export default rule({
  id: "${id}", version: 1, each: ${kind}${pair ? ".posts" : ""},
  limit: atMost(${limit}${r.exact ? ", { exact: true }" : ""}),${near ? " reach: meters(2)," : ""}
  judge(it${pair ? ", post" : ""}) {
${body}
  },
  examples: [],
});
`;
  }
  const type = units ? "Length" : "i64";
  const first = pair || (family === "precision" && !r.fromPosts) ? "_it" : "it";
  return `//! ${title}
use crate::kinds::*;
use loxodrome_rules::*;

pub const RULE: Rule<${type}> = Rule::new("${id}", 1, AtMost("${name(r)}")${r.exact ? ".exact()" : ""})${pair ? ".each(Frame::POSTS)" : ""}${near ? ".reach(meters(2.0))" : ""};
pub fn judge(${first}: ${kind}${pair ? ", post: Post" : ""}) -> Judged<${type}> {
${body}
}
pub fn examples() -> Vec<Example> { vec![] }
`;
}
