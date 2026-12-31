// The printers share control flow and operand order. Only the leaves need
// language-specific spelling. No evaluation here serves as the oracle.
const indent = text => text.split("\n").map(line => "    " + line).join("\n");
export const title = "Measure a generated park.";
export const limit = r => r.gap || ["near", "height", "link"].includes(r.family) ? "max_gap_mm" : "max_count";

export function source(r, lang) {
  const { family, factor, offset, radius } = r;
  const py = lang === "py", ts = lang === "ts";
  const spell = (python, script, rust) => py ? python : ts ? script : rust;
  const link = family === "link", near = family === "near", height = family === "height";
  const kind = link ? "Frame" : near ? "Post" : height ? "Chute" : "Slide";
  const length = limit(r) === "max_gap_mm";
  if (family === "recorded") return ofRecorded(r, lang);
  const lines = [];
  const line = (...choices) => lines.push(spell(...choices));
  const put = (name, value, changes = false) =>
    line(`${name} = ${value}`, `${changes ? "let" : "const"} ${name} = ${value};`, `let ${changes ? "mut " : ""}${name} = ${value};`);
  const set = value => `v = ${value}${py ? "" : ";"}`;
  const both = (test, yes, no) => lines.push(py
    ? `if ${test}:\n${indent(yes)}\nelse:\n${indent(no)}`
    : `if ${ts ? `(${test})` : test} {\n${indent(yes)}\n} else {\n${indent(no)}\n}`);
  const mm = k => `mm(${k}${lang === "rs" ? ".0" : ""})`;
  const add = (a, b) => ts ? `${a}.plus(${b})` : `(${a} + ${b})`;
  const times = a => spell(`${a} * ${factor}`, `${a}.times(${factor})`, `${a} * ${factor}.0`);
  const unknown = spell('raise NoVerdict("cannot_measure", it)', 'throw noVerdictOn("cannot_measure", it);',
    "return Err(NoVerdict::on(Reason::CannotMeasure, it));");
  const empty = spell("return Measured.nothing()", "return null;", "return nothing();");
  function answer(value, at, shown, target) {
    const result = spell(`Measured(${value}).at(${at}).show(other=${shown})`,
      `{ value: ${value}, at: ${at}, show: { other: ${shown} } }`,
      `measured(${value}).at(${at}).show("other", ${shown})`);
    if (target) return spell(`emit(${target}, ${result})`, `emit(${target}, ${result});`, `RULE.emit(${target}, ${result});`);
    return spell(`return ${result}`, `return ${result};`, `Ok(${result})`);
  }
  let helper = "";
  function expression(node, input = "v") {
    if (node === "v") return input;
    const a = expression(node.inner, input), { op, k } = node;
    switch (op) {
      case "helper":
        helper = spell("def adjust(x: int, y: int) -> int:\n    return x * 2 - y",
          "function adjust(x: number, y: number): number { return x * 2 - y; }",
          "fn adjust(x: i64, y: i64) -> i64 { x * 2 - y }");
        return `adjust(${a}, ${k})`;
      case "floor": return spell(`(${a} // ${k})`, `Math.floor(${a} / ${k})`, `(${a}).div_euclid(${k})`);
      case "mod": return spell(`(${a} % ${k})`, `(${a} - ${k} * Math.floor(${a} / ${k}))`, `(${a}).rem_euclid(${k})`);
      case "round": return spell(`round(${a} / ${k})`, `Math.round(${a} / ${k})`, `((${a} as f64 / ${k}.0).round() as i64)`);
      case "abs": return spell(`abs(${a})`, `Math.abs(${a})`, `(${a}).abs()`);
      case "min": case "max": return spell(`${op}(${a}, ${k})`, `Math.${op}(${a}, ${k})`, `(${a}).${op}(${k})`);
      default: return `(${a} ${op} ${k})`;
    }
  }
  function step({ op, expr, k, test }, i) {
    switch (op) {
      case "put": return lines.push(set(expression(expr)));
      case "branch": return both(`n > ${test}`, set(expression(expr)), set(`v - ${k}`));
      case "filter": {
        const e = expression(expr, "x");
        put(`xs${i}`, spell(`[${e} for x in [-n, n] if x > 0]`,
          `[-n, n].filter(x => x > 0).map(x => ${e})`,
          `[-n, n].into_iter().filter(|&x| x > 0).map(|x| ${e}).collect::<Vec<_>>()`));
        return line(`v += sum(xs${i})`, `v += xs${i}.reduce((a, b) => a + b, 0);`, `v += xs${i}.iter().sum::<i64>();`);
      }
      case "pairs": {
        const e = expression(expr, "a");
        return line(`for a, b in [(n, ${k}), (-n, ${k + 1})]:\n    v += ${e} * b`,
          `for (const [a, b] of [[n, ${k}], [-n, ${k + 1}]] as const) { v += ${e} * b; }`,
          `for (a, b) in [(n, ${k}), (-n, ${k + 1})] { v += ${e} * b; }`);
      }
      case "swap": {
        const e = expression(expr, `a${i}`);
        line(`a${i}, b${i} = v, n\na${i}, b${i} = b${i}, a${i}`,
          `const [a${i}, b${i}] = [n, v] as const;`, `let (a${i}, b${i}) = (n, v);`);
        return lines.push(set(`${e} - b${i}`));
      }
      case "lookup": {
        // A zero found in the list differs from a missing position.
        const list = `[v, 0, ${k}]`;
        put(`item${i}`, spell(`${list}[n - 1] if n <= 3 else ${test}`, `${list}.at(n - 1) ?? ${test}`,
          `${list}.get(n as usize - 1).copied().unwrap_or(${test})`));
        return lines.push(set(expression(expr, `item${i}`)));
      }
      case "sort": {
        const list = `[n, v, ${k}]`;
        put(`sorted${i}`, spell(`sorted(${list})`, `${list}.toSorted((a, b) => a - b)`,
          `{ let mut a = ${list}; a.sort(); a }`));
        const position = `sorted${i}[${test - 1}]${ts ? "!" : ""}`;
        return lines.push(set(expression(expr, position)));
      }
      case "fraction": {
        const x = `half${i}`;
        put(x, spell("v / 2", "v / 2", "v as f64 / 2.0"), true);
        const change = `${x} += ${k}.5`;
        line(change, change + ";", change + ";");
        const integer = spell(`round(${x} * 2)`, `Math.round(${x} * 2)`, `((${x} * 2.0).round() as i64)`);
        return lines.push(set(expression(expr, integer)));
      }
      case "while": {
        const j = `j${i}`, e = expression(expr, j);
        put(j, "n", true);
        return line(`while ${j} > 0:\n    if ${j} > ${test}:\n        break\n    v += ${e}\n    ${j} -= 1`,
          `while (${j} > 0) { if (${j} > ${test}) break; v += ${e}; ${j}--; }`,
          `while ${j} > 0 { if ${j} > ${test} { break; } v += ${e}; ${j} -= 1; }`);
      }
      case "loop": {
        const e = expression(expr, "j");
        const body = `if (j < ${test}) { continue; } v += ${e};`;
        return line(`for j in range(n):\n    if j < ${test}:\n        continue\n    v += ${e}`,
          `for (let j = 0; j < n; j++) { ${body} }`, `for j in 0..n { ${body} }`);
      }
      default: throw new Error(op);
    }
  }
  const at = `it.${r.end}()`, other = r.end === "start" ? "it.end()" : "it.start()";
  if (near) {
    const place = "it.place()";
    const distance = ts ? "foot.distanceTo(it.place())" : "foot.distance_to(it.place())";
    const reading = answer(add(r.extra ? times(distance) : distance, mm(offset)),
      r.extra ? place : "foot", r.extra ? "foot" : place, "frame");
    line(`for frame in near(Frame, it, meters(${radius})):
    if not frame.links_to(Frame.posts, it):
        foot = frame.nearest(it.place())
        ${reading}`,
      `for (const frame of near(Frame, it, meters(${radius}))) {
    if (frame.linksTo(Frame.posts, it)) continue;
    const foot = frame.nearest(it.place());
    ${reading}
}`,
      `for frame in near::<Frame>(it, meters(${radius}.0))? {
    if frame.links_to(Frame::POSTS, it)? { continue; }
    let foot = frame.nearest(it.place())?;
    ${reading}
}`);
    lines.push(empty);
  } else if (height) {
    put("depth", spell("it.into.depth", "it.into.depth", "it.into()?.depth()?"));
    const stop = r.guard === "gap" ? unknown : empty;
    line(`if depth is None:\n    ${stop}`, `if (depth === null) { ${stop} }`, `let Some(depth) = depth else { ${stop} };`);
    if (r.vertex) {
      put("z", spell(`it.geometry.${r.end}().height_um()`, `it.geometry.${r.end}().heightUm()`, `it.geometry().${r.end}().height_um()`));
      put("h", spell("mm(0 if z is None else z // 1000)", "mm((z ?? 0) / 1000)", "mm(z.unwrap_or(0) as f64 / 1000.0)"));
    } else {
      put("h", spell(`it.geometry.height_at(${at})`, `it.geometry.heightAt(${at})`, `it.geometry().height_at(${at})?`));
    }
    put("v", add("h", mm(offset)), true);
    both(spell("it.is_wet", "it.isWet", "it.is_wet()?"), set(times("v")), set(add("v", "it.length()")));
    if (r.extra) line('also("max_depth_mm", depth)', 'also("max_depth_mm", depth);', 'RULE.also("max_depth_mm", depth);');
    lines.push(answer(ts ? "v.minus(depth)" : "v - depth", at, other));
  } else if (link) {
    put("foot", `it.nearest(post.place())${lang === "rs" ? "?" : ""}`);
    put("v", ts ? "foot.distanceTo(post.place())" : "foot.distance_to(post.place())", true);
    both(spell("post.age_group is None", "post.ageGroup === null", "post.age_group()?.is_none()"),
      set(add("v", mm(offset))), set(times("v")));
    lines.push(answer("v", r.extra ? at : "foot", "post.place()"));
  } else {
    if (family === "count" && r.guard !== "none") {
      const stop = r.guard === "nothing" ? empty : unknown;
      line(`if it.age_group is None:\n    ${stop}`, `if (it.ageGroup === null) { ${stop} }`,
        `if it.age_group()?.is_none() { ${stop} }`);
    }
    put("n", spell("len(it.posts)", "it.posts.length", "it.posts()?.len() as i64"));
    if (family === "halves") {
      const a = `(n - ${r.factor} + 0.5)`;
      put("v", spell(`round${a}`, `Math.round${a}`, `checked_round((n - ${factor}) as f64 + 0.5, it)?`));
    } else if (family === "division") {
      put("v", spell(`((n - 5) // ${factor})`, `Math.trunc((n - 5) / ${factor})`, `(n - 5) / ${factor}`));
    } else if (family === "key") {
      put("v", "sorted([n, -2], key=abs)[0]");
    } else if (family === "remainder") {
      put("v", `(n - 5) % ${factor}`);
    } else {
      put("v", `n + ${r.start}`, !!r.steps.length || family === "links");
      if (family === "links") {
        // A list reads every property before any() looks at the first.
        const check = "p.age_group is None for p in it.posts";
        const condition = spell(r.extra ? `any([${check}])` : `any(${check})`,
          r.extra ? "it.posts.map(p => p.ageGroup === null).some(missing => missing)" : "it.posts.some(p => p.ageGroup === null)",
          "found");
        if (lang === "rs") {
          lines.push(`let mut found = false;
for p in it.posts()? {
    if p.age_group()?.is_none() { found = true;${r.extra ? "" : " break;"} }
}`);
        }
        both(condition, set(`v + ${offset}`), set(`v - ${offset}`));
      }
      r.steps.forEach(step);
    }
    lines.push(answer("v", at, other));
  }

  const id = "random.measure", name = limit(r), extra = height && r.extra;
  const body = indent(lines.join("\n"));
  if (py) return `from loxodrome.rules import AtMost, Length, Measured, NoVerdict, also, emit, meters, mm, near, rule
from target.random_rules.park.kinds import Frame, Slide, Chute, Post

${helper}
@rule("${id}", version=1, limit=AtMost("${name}"${length ? ", Length" : ""})${link ? ", each=Frame.posts" : ""}${near ? `, reach=meters(${radius})` : ""}${extra ? ', numbers=[AtMost("max_depth_mm", Length)]' : ""})
def measure(it: ${kind}${link ? ", post: Post" : ""}) -> Measured:
    """${title}"""
${body}
`;
  if (ts) {
    const imports = ["rule", "atMost", ...(length ? ["Length", "mm"] : []), ...(extra ? ["also"] : []),
      ...(near ? ["meters", "near", "emit"] : []), ...(body.includes("noVerdictOn") ? ["noVerdictOn"] : [])];
    return `/** ${title} */
import { ${imports.join(", ")} } from "loxodrome/rules";
import { ${kind}${near ? ", Frame" : ""} } from "../kinds.ts";
${helper}
export default rule({
  id: "${id}", version: 1, each: ${kind}${link ? ".posts" : ""},
  limit: atMost("${name}"${length ? ", Length" : ""}), shows: ["other"],${near ? ` reach: meters(${radius}),` : ""}${extra ? ' numbers: [atMost("max_depth_mm", Length)],' : ""}
  judge(it${link ? ", post" : ""}) {
${body}
  },
  examples: [],
});
`;
  }
  const type = length ? "Length" : "i64";
  return `//! ${title}
use crate::kinds::*;
use loxodrome_rules::*;
${helper}
pub const RULE: Rule<${type}> = Rule::new("${id}", 1, AtMost("${name}"))
    .shows(&["other"])${link ? ".each(Frame::POSTS)" : ""}${near ? `.reach(meters(${radius}.0))` : ""}${extra ? '.numbers(&[AtMost::<Length>("max_depth_mm").number()])' : ""};
pub fn judge(it: ${kind}${link ? ", post: Post" : ""}) -> Judged<${type}> {
${body}
}
pub fn examples() -> Vec<Example> { vec![] }
`;
}

// One constructor on a recorded number, and nothing else.
function ofRecorded(r, lang) {
  const { name, call: [open, close], gap } = r, made = size => open + size + close;
  const head = [title, limit(r)], shown = { at: "it.start()", other: "it.end()" };
  if (lang === "py") return `from loxodrome.rules import AtMost, Length, Measured, meters, mm, rule
from target.random_rules.park.kinds import Ramp, Weight

@rule("random.measure", version=1, limit=AtMost("${head[1]}"${gap ? ", Length" : ""}))
def measure(it: Ramp) -> Measured:
    """${head[0]}"""
    made = ${made("it.size")}
${gap ? "" : `    five = ${made("5")}\n`}    return Measured(${gap ? "made" : "1 if made > five else -1 if made < five else 0"}).at(${shown.at}).show(other=${shown.other})
`;
  const isLength = name !== "Weight";
  if (lang === "ts") {
    const make = size => (name[0] === "L" || name[0] === "W" ? "new " : "") + made(size);
    return `/** ${head[0]} */
import { ${[...new Set(["rule", "atMost", ...(gap ? ["Length"] : []), ...(isLength ? [name] : [])])].join(", ")} } from "loxodrome/rules";
import { Ramp${isLength ? "" : ", Weight"} } from "../kinds.ts";
export default rule({
  id: "random.measure", version: 1, each: Ramp, limit: atMost("${head[1]}"${gap ? ", Length" : ""}), shows: ["other"],
  judge(it) {
    const made = ${make("it.size")}${gap ? "" : `, five = ${make("5")}`};
    return { value: ${gap ? "made" : "made > five ? 1 : made < five ? -1 : 0"}, at: ${shown.at}, show: { other: ${shown.other} } };
  },
  examples: [],
});
`;
  }
  const make = size => made(size).replace(/^(Length|Weight)/, "$1::new");
  const type = gap ? "Length" : "i64";
  return `//! ${head[0]}
use crate::kinds::*;
use loxodrome_rules::*;
pub const RULE: Rule<${type}> = Rule::new("random.measure", 1, AtMost("${head[1]}")).shows(&["other"]);
pub fn judge(it: Ramp) -> Judged<${type}> {
    let size = it.size()?;
    let made = ${make("size")};${gap ? "" : `
    let five = ${make("5.0")};`}
    Ok(measured(${gap ? "made" : "i64::from(made > five) - i64::from(made < five)"}).at(${shown.at}).show("other", ${shown.other}))
}
pub fn examples() -> Vec<Example> { vec![] }
`;
}
