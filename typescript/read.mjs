// Reads a rule in TypeScript for the compiler, as `compiler/src/tree.rs` takes it: the syntax tree that a rule in Python
// would have. TypeScript itself says what each name and each type is.
//
// Only what `judge` reaches is read, so examples can use all of TypeScript. A line has to come to the same value as in
// JavaScript, or stop the rule, or be refused here with its place and what to write instead. Two things differ: a whole
// number beyond 2 ** 53 stays exact, as in the other languages, and beyond 2 ** 63 the rule stops. And where a division
// gives `Infinity` or `NaN`, the rule stops.

import { join, relative } from "node:path";
import { SyntaxKind as Is } from "typescript/ast";
import { SignatureKind, SymbolFlags, TypeFlags } from "typescript/sync";

/** What a compiled rule has not got, and where it stands. */
export class Refused extends Error {
  constructor(node, text) {
    super(text);
    this.start = node.getStart();
    this.file = node.getSourceFile().fileName;
  }
}

const camel = (name) => name.replace(/_(.)/g, (_, letter) => letter.toUpperCase()).replace(/^./, (letter) => letter.toLowerCase());
const snake = (name) => name.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);
/** The types that a value can have. */
const each = (type) => (type.flags & TypeFlags.Union ? type.getTypes() : [type]);
const NONE = TypeFlags.Null | TypeFlags.Undefined | TypeFlags.Void;

const SHAPES = ["Thing", "Point", "Line", "Area"];
/** What is a sign in the tree. */
const QUANTITY = { plus: "+", minus: "-", times: "*", dividedBy: "/" };
const GEOMETRIES = ["GeoLineMaybeZ","MaybeSurveyed","GeoLine","GeoLineZ","GeoPoint","GeoPolygon","Ground","Surveyed"];
const OF_THINGS = ["nameInFinding", "place", "start", "end", "places", "length", "nearest", "distanceTo", "holds", "squareMeters"];
const OF_PLACES = ["distanceTo"];
const SIGNS = new Map([
  [Is.PlusToken, "+"], [Is.MinusToken, "-"], [Is.AsteriskToken, "*"], [Is.SlashToken, "/"],
  [Is.LessThanToken, "<"], [Is.LessThanEqualsToken, "<="], [Is.GreaterThanToken, ">"], [Is.GreaterThanEqualsToken, ">="],
  [Is.EqualsEqualsEqualsToken, "=="], [Is.ExclamationEqualsEqualsToken, "!="],
  [Is.EqualsEqualsToken, "=="], [Is.ExclamationEqualsToken, "!="],
]);
const LOOSE = new Set([Is.EqualsEqualsToken, Is.ExclamationEqualsToken]);
const CALCULATES = new Set(["+", "-", "*", "/"]);
const CHANGES = new Map([
  [Is.PlusEqualsToken, "+"], [Is.MinusEqualsToken, "-"], [Is.AsteriskEqualsToken, "*"], [Is.SlashEqualsToken, "/"],
]);
/** Names that mean something in the tree. What the user calls so gets another one there. */
const TAKEN = [
  "abs", "all", "any", "bool", "enumerate", "float", "int", "len", "list", "max", "min", "print", "range", "reversed",
  "round", "sorted", "str", "sum", "tuple", "zip", "judge", "self", "_",
];
const AROUND = [Is.ParenthesizedExpression, Is.AsExpression, Is.SatisfiesExpression];
const FUNCTIONS = [Is.FunctionDeclaration, Is.FunctionExpression, Is.ArrowFunction];

const AT_TOP = "write this function at the top of the file, and give it all that it needs";
/** What to write instead. */
const INSTEAD = new Map([
  [Is.TryStatement, "a compiled rule cannot catch anything: what nobody knows ends the judgement. Ask before, as in `slide.knows(\"height\")`"],
  [Is.SwitchStatement, "a compiled rule has no `switch`: write `if … else if …`"],
  [Is.DoStatement, "a compiled rule has no `do`: write `while` or `for`"],
  [Is.ForInStatement, "`for … in` goes through names: write `for (const one of list)`"],
  [Is.FunctionDeclaration, AT_TOP],
  [Is.FunctionExpression, AT_TOP],
  [Is.ArrowFunction, AT_TOP],
  [Is.ObjectLiteralExpression, "a compiled rule has an object only as what `judge` returns: write a variable for each part, or `[gap, place] as const`"],
  [Is.TemplateExpression, "a compiled rule makes no texts: a finding says what was measured, and shows places"],
  [Is.TypeOfExpression, "a compiled rule knows the type of everything: ask for `null` instead"],
  [Is.AwaitExpression, "a rule waits for nothing"],
]);

function bare(node) {
  while (node && AROUND.includes(node.kind)) node = node.expression;
  return node;
}
/** What an arrow function gives if it is one value, also in `{ return … }`. */
function arrowValue(node) {
  if (node.body.kind !== Is.Block) return node.body;
  const [only, more] = node.body.statements;
  return !more && only?.kind === Is.ReturnStatement ? only.expression : null;
}

/**
 * The files that the rule needs, as the compiler counts them, and what is judged. `takes`: the classes of what `judge`
 * gets. `isCount`: the limit is a whole number. `labels`: what the rule may show. `place(file)` gives lines and columns of it. `layout`: the schema as data.
 */
export function read({ program, checker, layout, folder, rule, takes, isCount, labels, place }) {
  const files = [];
  const wanted = [];
  const printed = join(folder, "kinds.ts");
  const kinds = new Map(
    layout.kinds.map((kind) => [kind.class, new Map()]),
  );
  // A kind has the properties of what it is, too.
  const byName = new Map(layout.kinds.map((kind) => [kind.name, kind]));
  const fill = (into, kind) => {
    for (const one of kind.properties) into.set(camel(one.name), one);
    for (const above of kind.is) fill(into, byName.get(above));
  };
  for (const kind of layout.kinds) fill(kinds.get(kind.class), kind);
  const quantities = new Set([...Object.keys(layout.quantities), "Length"]);

  const symbolOf = (node) => {
    const isShort = node.parent?.kind === Is.ShorthandPropertyAssignment;
    const one = isShort ? checker.getShorthandAssignmentValueSymbol(node.parent) : checker.getSymbolAtLocation(node);
    return one && one.flags & SymbolFlags.Alias ? checker.getAliasedSymbol(one) : one;
  };
  const declaredAs = (symbol) => symbol?.declarations?.[0]?.resolve();
  const fileNameOf = (symbol) => declaredAs(symbol)?.getSourceFile().fileName;
  /** The constants whose types were looked at. */
  const seen = new Set();
  const isOwn = (path) => Boolean(path?.startsWith(folder + "/")) && path !== printed && !path.includes("/node_modules/");

  function fileOf(path) {
    const known = files.find((one) => one.path === path);
    if (known) return known;
    const source = program.getSourceFile(path);
    const file = { path, name: relative(folder, path), source, place: place(path), imports: new Map(), functions: [], inlined: [], known: new Map() };
    files.push(file);
    const hidden = /@ts-(ignore|expect-error|nocheck)/.exec(source.text);
    if (hidden) {
      const at = { getStart: () => hidden.index, getSourceFile: () => source };
      throw new Refused(at, `the compiler relies on the types, and \`${hidden[0]}\` hides what is wrong with them`);
    }
    for (const one of source.statements) {
      const spaces = one.kind === Is.ImportDeclaration && one.importClause?.namedBindings;
      if (spaces?.kind === Is.NamespaceImport) throw new Refused(spaces, "name what you take, as in `import { drawSlide } from …`");
      const plain = [
        Is.ImportDeclaration, Is.FunctionDeclaration, Is.TypeAliasDeclaration, Is.InterfaceDeclaration, Is.ExportAssignment,
        Is.ExportDeclaration,
      ];
      const isConst = one.kind === Is.VariableStatement && /^const\b/.test(one.declarationList.getText());
      // It runs when the file is read, and could change what a constant holds.
      if (!plain.includes(one.kind) && !isConst) throw new Refused(one, "only constants, functions and types stand at the top of a rule");
      if (one.kind === Is.FunctionDeclaration && one.name) file.known.set(symbolOf(one.name).id, one);
      if (isConst) for (const own of one.declarationList.declarations) file.known.set(symbolOf(own.name)?.id, own);
    }
    return file;
  }

  /** What stands at the top of a file of the user under this name, if it does. */
  function topOf(name) {
    if (name.kind !== Is.Identifier) return null;
    const symbol = symbolOf(name);
    const path = fileNameOf(symbol);
    if (!isOwn(path)) return null;
    const file = fileOf(path);
    const node = file.known.get(symbol.id);
    return node ? { symbol, file, node } : null;
  }

  /**
   * The function of the user that a name means. JavaScript has one type for all numbers, and the module has two: so it is
   * made once for each way in which it is called. `wholes` says for each value whether it is a whole number.
   */
  function functionOf(name, wholes) {
    const top = topOf(name);
    if (!top) return null;
    const { symbol, file } = top;
    const node = top.node.kind === Is.VariableDeclaration ? bare(top.node.initializer) : top.node;
    if (!FUNCTIONS.includes(node?.kind)) return null;
    if (symbol.declarations.length > 1 || !node.body) throw new Refused(node, "a compiled function is written once, without other forms of it");
    plain(node);
    const same = wanted.filter((one) => one.node === node);
    let one = same.find((one) => String(one.wholes) === String(wholes));
    if (!one) {
      const own = TAKEN.includes(symbol.name) ? `${symbol.name}%` : symbol.name;
      one = { node, file, name: same.length ? `${own}%${same.length + 1}` : own, wholes, whole: null };
      wanted.push(one);
    }
    return one;
  }

  /** The object at the top of a file that a name means, with only plain values. */
  function tableOf(name) {
    const top = topOf(name);
    const object = top?.node.kind === Is.VariableDeclaration && bare(top.node.initializer);
    if (!object || object.kind !== Is.ObjectLiteralExpression) return null;
    return staysAsWritten(top);
  }

  /**
   * What stands behind the `=` of a constant at the top of a file. The module has it as it is written there: nothing can
   * change it, since `still` of `scripts-in-node.mjs` stops whoever tries it while the file is read, and in what is
   * compiled only a list of the function itself takes a `push`.
   */
  function staysAsWritten({ symbol, node: declared }) {
    if (!seen.has(symbol.id)) honest(checker, declared);
    seen.add(symbol.id);
    return bare(declared.initializer);
  }

  /** What a name means that `kinds.ts` has for a measurement: its name in the schema, and what that says about it. */
  function measureOf(name) {
    const symbol = symbolOf(name);
    if (fileNameOf(symbol) !== printed) return null;
    // Generated helpers share their compiled bodies with kinds.py.
    if (declaredAs(symbol).kind === Is.FunctionDeclaration && ["turns", "angleBetween"].includes(symbol.name)) {
      return { name: snake(symbol.name), takes: [], gives: "" };
    }
    const [, from, own] = /_measured\w*\("(\w+)\.(\w+)"/.exec(declaredAs(symbol).getText()) ?? [];
    if (!own) return null;
    const said = from === "measure" ? layout.measures[own] : { takes: [], gives: "" };
    if (from === "measure" && !said.edition) {
      throw new Refused(name, `no module in \`measures\` beside the schema measures ${own}. Build it first`);
    }
    return { name: own, ...said };
  }

  const { judge: node, at } = judgeOf(fileOf(rule).source);
  wanted.push({ node, file: files[0], name: "judge", wholes: [], whole: null });
  const all = { checker, fileOf, functionOf, tableOf, topOf, staysAsWritten, isOwn, measureOf, symbolOf, declaredAs, fileNameOf, kinds, quantities, printed, takes, isCount, labels };
  for (let at = 0; at < wanted.length; at++) {
    const one = wanted[at];
    one.file.functions.push(new Body(one, { ...all, isJudge: at === 0 }).made());
  }
  return {
    rule: { class: takes[0], at: files[0].place(at.getStart(), at.getStart() + 1) },
    files: files.map(({ name, path, imports, functions, inlined }) => ({
      name, path: relative("", path), imports: [...imports.values()], functions, inlined,
    })),
  };
}

/** The function `judge` of a rule. */
function judgeOf(source) {
  const last = source.statements.find((one) => one.kind === Is.ExportAssignment);
  const call = last && bare(last.expression);
  const said = call?.kind === Is.CallExpression && call.expression.getText() === "rule" && call.arguments[0];
  if (!said || said.kind !== Is.ObjectLiteralExpression) {
    throw new Refused(last ?? source, "a rule is `export default rule({ … })`, written out here");
  }
  const judge = said.properties.find((one) => one.name?.text === "judge");
  const node = judge?.kind === Is.PropertyAssignment ? bare(judge.initializer) : judge;
  if (![Is.MethodDeclaration, Is.ArrowFunction, Is.FunctionExpression].includes(node?.kind)) {
    throw new Refused(judge ?? said, "write `judge` in the rule itself");
  }
  return { judge: node, at: call };
}

/** Refuses functions of other sorts. */
function plain(node) {
  if (node.typeParameters?.length || node.asteriskToken || node.modifiers?.some((one) => one.kind === Is.AsyncKeyword)) {
    throw new Refused(node, "a compiled function is a plain one, without `<T>`, `async` or `*`");
  }
}

/** What stands at the top of a file: no variable of a function may have one of these names in the tree. */
function topNames(node) {
  const all = node.kind === Is.VariableStatement ? node.declarationList.declarations : [node];
  return all.flatMap((one) => (one.name?.kind === Is.Identifier ? [one.name.text] : []));
}

/** Refuses where somebody says that a value is of another type than TypeScript found: what is made here relies on it. */
function honest(checker, node) {
  const isAny = (type) => Boolean(type.flags & TypeFlags.Any);
  const visit = (one) => {
    const isCast = [Is.AsExpression, Is.TypeAssertionExpression].includes(one.kind) && one.type.getText() !== "const";
    if (isCast) {
      const [is, said] = [checker.getTypeAtLocation(one.expression), checker.getTypeAtLocation(one)];
      if (isAny(is) || isAny(said) || !checker.isTypeAssignableTo(is, said)) {
        throw new Refused(one, "`as` can say what is not so: ask for it instead, as in `if (surface === null) …`");
      }
    }
    if (one.kind === Is.TypePredicate) throw new Refused(one, "`is` can say what is not so: let this give yes or no");
    if (one.kind === Is.AnyKeyword) throw new Refused(one, "with `any` nobody knows what this is");
    one.forEachChild(visit);
  };
  visit(node);
}

/** One function. Each part of the tree is `[line, column, length, what, …]`. */
class Body {
  constructor(own, all) {
    this.all = all;
    Object.assign(this, all);
    this.own = own;
    this.names = new Map();
    this.lists = new Set();
    this.used = new Set([...TAKEN, ...own.file.source.statements.flatMap(topNames)]);
    this.known = new Map();
    /** The questions that wait for an answer, and the outermost one that the present answer rests on. */
    this.open = [];
    this.guesses = 0;
    this.restsOn = Infinity;
    /** For each loop around a line, the last part of its `for (…; …; …)`. */
    this.loops = [];
    /** Where a constant is used, while it is written out there. */
    this.inline = null;
  }

  made() {
    const { node, name } = this.own;
    honest(this.checker, node);
    plain(node);
    const parameters = node.parameters.map((one, at) => {
      if (one.name.kind !== Is.Identifier || one.dotDotDotToken) throw new Refused(one, "a compiled function takes plain names");
      const type = this.isJudge ? this.lox(one, this.takes[at]) : this.type(this.typeAt(one.name), one, this.own.wholes[at]);
      return [this.name(one.name), ...this.at(one.name), type];
    });
    if (this.isJudge) {
      for (const kind of this.takes.slice(parameters.length)) {
        parameters.push([this.fresh("unused"), ...this.at(node), this.lox(node, kind)]);
      }
    }
    this.gives = this.checker.getReturnTypeOfSignature(this.checker.getSignatureFromDeclaration(node));
    this.whole = !this.isJudge && this.givesWhole();
    return {
      name, at: this.at(node.name ?? node), parameters,
      body: node.body.kind === Is.Block ? this.block(node.body) : this.returns(node.body, node.body),
      returns: this.isJudge ? this.lox(node, "Measured") : this.type(this.gives, node, this.whole),
    };
  }

  // Which numbers are whole. The module has two types where JavaScript has one. The compiler looks again, so a wrong yes
  // is refused there.

  /** Whether every number that this gives is whole by the way it is written. */
  givesWhole() {
    const { own } = this;
    if (own.whole !== null) return own.whole;
    own.whole = false;
    const type = each(this.gives).find((one) => !(one.flags & NONE));
    if (!type) return false;
    const question = this.checker.isArrayLikeType(type) ? "holdsWhole" : "isWhole";
    if (question === "isWhole" && !(type.flags & TypeFlags.NumberLike)) return false;
    // For one that calls itself: the compiler refuses it, and says so.
    own.whole = true;
    const { node } = own;
    const all = [];
    const visit = (one) => {
      if (one.kind === Is.ReturnStatement && one.expression) all.push(one.expression);
      if (!FUNCTIONS.includes(one.kind)) one.forEachChild(visit);
    };
    if (node.body.kind === Is.Block) visit(node.body);
    else all.push(node.body);
    own.whole = all.every((one) => this[question](one));
    return own.whole;
  }
  /** The same for another function of the user that is called with these values. */
  calledWhole(called, given) {
    return this.givenWhole(this.functionOf(called, this.wholesOf(called, given)));
  }
  givenWhole(one) {
    if (!one) return false;
    const other = new Body(one, { ...this.all, isJudge: false });
    other.gives = this.checker.getReturnTypeOfSignature(this.checker.getSignatureFromDeclaration(one.node));
    return other.givesWhole();
  }
  /** Whether each value that a function of the user gets is whole. */
  wholesOf(called, given) {
    const { node } = this.topOf(called) ?? {};
    const parameters = (node?.kind === Is.VariableDeclaration ? bare(node.initializer) : node)?.parameters ?? [];
    return parameters.map((one, at) => this.isAllWhole(given[at] ?? one.initializer));
  }
  isAllWhole(node) {
    if (!node) return false;
    return this.isList(node) ? this.holdsWhole(node) : this.sortOf(node) === "number" && this.isWhole(node);
  }

  /** Whether it can only be a whole number, or none. */
  isWhole(node) {
    node = bare(node);
    switch (node.kind) {
      case Is.NullKeyword:
        return true;
      case Is.NumericLiteral:
        return Number.isSafeInteger(Number(node.text));
      case Is.PrefixUnaryExpression:
        return node.operator === Is.MinusToken && this.isWhole(node.operand);
      case Is.BinaryExpression: {
        const { kind } = node.operatorToken;
        return [Is.PlusToken, Is.MinusToken, Is.AsteriskToken, Is.QuestionQuestionToken].includes(kind)
          && this.isWhole(node.left) && this.isWhole(node.right);
      }
      case Is.ConditionalExpression:
        return this.isWhole(node.whenTrue) && this.isWhole(node.whenFalse);
      case Is.NonNullExpression:
        return this.isWhole(node.expression);
      case Is.PropertyAccessExpression:
        if (this.isList(node.expression)) return node.name.text === "length";
        return this.property(node)?.type === "int" || this.pickedWhole(node, null);
      case Is.ElementAccessExpression:
        // Only one that is written out where it is used: any other holds plain numbers.
        if (this.isTuple(node.expression) && this.constant(bare(node.expression)) === bare(node.expression)) return false;
        if (this.isList(node.expression)) return this.holdsWhole(node.expression);
        return this.pickedWhole(node, node.argumentExpression);
      case Is.Identifier:
        return node.text === "undefined" || this.valueOf(node, "isWhole");
      case Is.CallExpression: {
        const { expression: called, arguments: given } = node;
        if (called.kind === Is.Identifier) {
          if (this.isBuiltIn(called, "Number") && given.length === 1) return this.sortOf(given[0]) === "truth" || this.isWhole(given[0]);
          if (this.isLox(called, "setting")) return given.length === 1;
          return this.measureOf(called)?.gives === "whole number" || this.calledWhole(called, given);
        }
        if (called.kind !== Is.PropertyAccessExpression) return false;
        const name = called.name.text;
        if (name === "written" && this.isThing(this.sortOf(called.expression))) return true;
        if (name === "heightUm" && ["Surveyed", "MaybeSurveyed"].includes(this.sortOf(called.expression))) return true;
        if (this.isBuiltIn(called.expression, "Math")) {
          if (["floor", "ceil", "trunc", "round"].includes(name)) return true;
          return ["max", "min", "abs"].includes(name)
            && given.every((one) => (one.kind === Is.SpreadElement ? this.holdsWhole(one.expression) : this.isWhole(one)));
        }
        if (!this.isList(called.expression)) return false;
        if (name === "reduce") return this.folds(node);
        return ["indexOf", "findIndex"].includes(name) || (["at", "find"].includes(name) && this.holdsWhole(called.expression));
      }
      default:
        return false;
    }
  }
  /** Whether all is whole that this can be of an object that is written out. */
  pickedWhole(node, key) {
    const table = node.expression.kind === Is.Identifier && this.tableOf(node.expression);
    if (!table) return false;
    const values = this.parts(table);
    return this.keys(node, key).every((name) => values.has(name) && this.isWhole(values.get(name)));
  }
  /** Whether every number that a `reduce` comes to is whole. */
  folds(node) {
    const [by, start] = node.arguments;
    const key = `folds ${node.getStart()} ${node.getSourceFile().fileName}`;
    // What it has so far is whole if all that comes to it is.
    return this.supposed(key, () => {
      const begins = start ? this.isWhole(start) : this.holdsWhole(node.expression.expression);
      const value = FUNCTIONS.includes(by?.kind) && arrowValue(by);
      return begins && Boolean(value) && this.isWhole(value);
    });
  }
  /** Whether all is whole that stands at this place of each row, as in `[[1, 2.5], [2, 3]]`. */
  rowWhole(rows, at) {
    rows = rows && this.constant(bare(rows));
    return rows?.kind === Is.ArrayLiteralExpression && rows.elements.length > 0
      && rows.elements.every((row) => bare(row).kind === Is.ArrayLiteralExpression && this.isAllWhole(bare(row).elements[at]));
  }
  holdsWhole(node) {
    node = bare(node);
    if (node.kind === Is.Identifier) return this.valueOf(node, "holdsWhole");
    if (node.kind === Is.ConditionalExpression) return this.holdsWhole(node.whenTrue) && this.holdsWhole(node.whenFalse);
    if (node.kind === Is.ArrayLiteralExpression) {
      return node.elements.every((one) => (one.kind === Is.SpreadElement ? this.holdsWhole(one.expression) : this.isWhole(one)));
    }
    if (node.kind !== Is.CallExpression) return false;
    const { expression: called, arguments: all } = node;
    if (called.kind === Is.Identifier) return this.measureOf(called)?.gives.list === "whole number" || this.calledWhole(called, all);
    if (called.kind !== Is.PropertyAccessExpression) return false;
    const name = called.name.text;
    if (name === "map") {
      const [by] = all;
      if (by?.kind === Is.Identifier) return this.measureOf(by)?.gives === "whole number" || this.passedWhole(by, called.expression);
      const value = FUNCTIONS.includes(by?.kind) && arrowValue(by);
      return Boolean(value) && this.isWhole(value);
    }
    if (name === "concat" && !all.every((one) => this.holdsWhole(one))) return false;
    return ["filter", "slice", "toSorted", "toReversed", "sort", "reverse", "concat"].includes(name) && this.holdsWhole(called.expression);
  }
  /** Whether `list.map(by)` holds whole numbers, with a function of the user by its name. */
  passedWhole(by, list) {
    return this.givenWhole(this.functionOf(by, this.passes(by, list)));
  }
  passes(by, list) {
    return this.wholesOf(by, []).map((_, at) => at === 1 || this.holdsWhole(list));
  }
  /** Something about every value that a variable gets. */
  valueOf(name, question) {
    const symbol = this.symbolOf(name);
    const key = `${question} ${symbol?.id}`;
    return this.supposed(key, () => this.everyValue(name, symbol, question));
  }
  /**
   * An answer that may rest on itself, as for `at = at + 1`: yes, unless something else says no. What rests on another
   * one that is still open is found again later.
   */
  supposed(key, find) {
    if (this.known.has(key)) return this.known.get(key);
    // Variables that all depend on each other ask without an end. No is always safe: then a line asks for `Math.round(…)`.
    if (++this.guesses > 10_000) return false;
    const depth = this.open.indexOf(key);
    if (depth >= 0) {
      this.restsOn = Math.min(this.restsOn, depth);
      return true;
    }
    const before = this.restsOn;
    this.restsOn = Infinity;
    this.open.push(key);
    const found = Boolean(find());
    this.open.pop();
    const isSure = !found || this.restsOn >= this.open.length;
    if (isSure) this.known.set(key, found);
    this.restsOn = isSure ? before : Math.min(before, this.restsOn);
    return found;
  }
  everyValue(name, symbol, question) {
    let found = this.begins(this.declaredAs(symbol), question);
    const isIt = (one) => bare(one).kind === Is.Identifier && this.symbolOf(bare(one))?.id === symbol.id;
    const visit = (one) => {
      if (one.kind === Is.BinaryExpression) {
        const sign = one.operatorToken.kind;
        const [left, right] = [bare(one.left), bare(one.right)];
        if ((sign === Is.EqualsToken || CHANGES.has(sign)) && isIt(left)) {
          found &&= sign !== Is.SlashEqualsToken && Boolean(this[question](right));
        }
        if (sign === Is.EqualsToken && left.kind === Is.ArrayLiteralExpression) {
          left.elements.forEach((own, at) => {
            if (isIt(own)) found &&= right.kind === Is.ArrayLiteralExpression && Boolean(right.elements[at] && this[question](right.elements[at]));
          });
        }
      }
      if (one.kind === Is.CallExpression && one.expression.kind === Is.PropertyAccessExpression && question === "holdsWhole") {
        const { name, expression } = one.expression;
        if (name.text === "push" && isIt(expression)) found &&= one.arguments.every((own) => this.isWhole(own));
      }
      one.forEachChild(visit);
    };
    if (found) visit(this.own.node.body);
    return found;
  }
  /** The same about the value that a variable begins with. */
  begins(declared, question) {
    if (!declared) return false;
    const { parent } = declared;
    switch (declared.kind) {
      case Is.VariableDeclaration:
        if (parent.parent?.kind === Is.ForOfStatement) return question === "isWhole" && this.holdsWhole(parent.parent.expression);
        return Boolean(declared.initializer && this[question](declared.initializer));
      case Is.BindingElement: {
        if (parent.kind !== Is.ArrayBindingPattern) return false;
        const at = parent.elements.indexOf(declared);
        const loop = parent.parent.parent?.parent;
        if (loop?.kind === Is.ForOfStatement) {
          const list = this.numbered(loop.expression);
          if (!list) return this.rowWhole(loop.expression, at);
          return question === "isWhole" && (at === 0 || this.holdsWhole(list));
        }
        if (parent.parent.kind === Is.Parameter) {
          const call = parent.parent.parent.parent;
          return call?.kind === Is.CallExpression && call.expression.kind === Is.PropertyAccessExpression && question === "isWhole"
            && this.rowWhole(call.expression.expression, at);
        }
        const from = bare(parent.parent.initializer);
        if (from?.kind === Is.ArrayLiteralExpression && from.elements.length > at) return this[question](from.elements[at]);
        if (!from || !this.isList(from) || this.isTuple(from)) return false;
        if (declared.dotDotDotToken) return question === "holdsWhole" && this.holdsWhole(from);
        return question === "isWhole" && this.holdsWhole(from) && (!declared.initializer || this.isWhole(declared.initializer));
      }
      case Is.Parameter: {
        const at = parent.parameters.indexOf(declared);
        if (parent === this.own.node) return question !== "isFresh" && Boolean(this.own.wholes[at]);
        // One of a function that a list calls.
        const call = parent.parent;
        if (call?.kind !== Is.CallExpression || call.expression.kind !== Is.PropertyAccessExpression || question !== "isWhole") return false;
        if (call.expression.name.text === "reduce") return at === 0 ? this.folds(call) : this.holdsWhole(call.expression.expression);
        return at === 1 || this.holdsWhole(call.expression.expression);
      }
    }
    return false;
  }

  // Places, names and types.

  at(node) {
    node = this.inline ?? node;
    return this.own.file.place(node.getStart(), node.end);
  }
  make(node, what, ...parts) {
    const at = this.at(node);
    // Diagnostics for an expression belong at its use. An edit to a
    // top-level number must instead reach its definition and every use.
    if (this.inline && (what === "int" || what === "float") && node.kind === Is.NumericLiteral) {
      const source = this.fileOf(node.getSourceFile().fileName);
      const [line, column] = source.place(node.getStart(), node.end);
      this.own.file.inlined.push([at[0], at[1], parts[0], source.name, line, column]);
    }
    return [...at, what, ...parts];
  }
  /** A name of `loxodrome.rules` or the schema, which the user may have given to something else. */
  lox(node, name, from) {
    from ??= name === "Length" || SHAPES.includes(name) || !(this.kinds.has(name) || this.quantities.has(name)) ? "loxodrome.rules" : "kinds";
    const { imports } = this.own.file;
    const key = `${from} ${name}`;
    if (!imports.has(key)) {
      // No name in TypeScript can have a `%`.
      let own = `%${name}`;
      while ([...imports.values()].some(([, , other]) => other === own)) own += "_";
      imports.set(key, [from, name, own]);
    }
    return this.make(node, "name", imports.get(key)[2]);
  }
  /** A word that Python has not got: `compiler/src/check/script.rs`. */
  script(node, name, ...given) {
    return this.make(node, "call", this.lox(node, `$${name}`, "$typescript"), given, []);
  }
  built(node, name, ...given) {
    return this.make(node, "call", this.make(node, "name", name), given, []);
  }
  call(node, owner, name, ...given) {
    return this.make(node, "call", this.make(node, "attribute", owner, name), given, []);
  }
  isNone(node, value, isIt) {
    return this.make(node, "compare", value, [[isIt ? "is" : "is not", this.make(node, "nothing")]]);
  }
  name(node) {
    const { id } = this.symbolOf(node);
    if (!this.names.has(id)) {
      const plain = node.text.replace(/\W/g, "_");
      let own = plain;
      for (let count = 2; this.used.has(own); count++) own = `${plain}_${count}`;
      this.used.add(own);
      this.names.set(id, own);
    }
    return this.names.get(id);
  }
  fresh(name) {
    let own = `_${name}`;
    for (let count = 2; this.used.has(own); count++) own = `_${name}_${count}`;
    this.used.add(own);
    return own;
  }
  typeAt(node) {
    return this.checker.getTypeAtLocation(node);
  }
  shown(type) {
    return this.checker.typeToString(type);
  }
  can(node, flag) {
    return each(this.typeAt(node)).some((one) => one.flags & flag);
  }
  /** Without `null`, which kind of value it is: number, text, truth, or the name of its class. */
  sort(type) {
    const all = each(type).filter((one) => !(one.flags & NONE));
    const is = (flag) => all.length > 0 && all.every((one) => one.flags & flag);
    if (is(TypeFlags.NumberLike)) return "number";
    if (is(TypeFlags.StringLike)) return "text";
    if (is(TypeFlags.BooleanLike)) return "truth";
    if (all.length !== 1) return "?";
    const name = this.shown(all[0]);
    // lineThrough returns a Line with a type-only marker for height profiles.
    return name === "WithSurvey" && (all[0].flags & TypeFlags.Intersection) ? "Line" : name;
  }
  sortOf(node) {
    return this.sort(this.typeAt(node));
  }
  isList(node) {
    const all = each(this.typeAt(node)).filter((one) => !(one.flags & NONE));
    return all.length > 0 && all.every((one) => this.checker.isArrayLikeType(one));
  }
  isTuple(node) {
    return this.checker.isTupleType(this.typeAt(node));
  }
  /** `[1, 2] as const` has a type for each place, and is a list all the same, if it is written out. */
  asList(node) {
    if (!this.isTuple(node)) return true;
    const written = this.constant(bare(node));
    if (written.kind !== Is.ArrayLiteralExpression) return false;
    this.lists.add(written);
    return true;
  }
  isThing(sort) {
    return this.kinds.has(sort) || SHAPES.includes(sort);
  }
  type(type, node, whole) {
    const parts = each(type);
    if (parts.some((one) => one.flags & TypeFlags.Void) && parts.length > 1) throw new Refused(node, "this gives a value on some ways only");
    const rest = parts.filter((one) => !(one.flags & NONE));
    const nothing = this.make(node, "nothing");
    if (!rest.length) return nothing;
    const one = this.oneType(rest, type, node, whole);
    return rest.length < parts.length ? this.make(node, "math", "|", one, nothing) : one;
  }
  oneType(rest, type, node, whole) {
    const name = (what) => this.make(node, "name", what);
    const sort = this.sort(type);
    if (sort === "number") return name(whole ? "int" : "float");
    if (sort === "truth") return name("bool");
    // Which texts it can be is TypeScript's to check.
    if (sort === "text") return name("str");
    if (GEOMETRIES.includes(sort) || ["Place", "Profile", "Reading", "ProfileSwing"].includes(sort) || this.quantities.has(sort) || this.isThing(sort)) return this.lox(node, sort);
    if (rest.length === 1 && this.checker.isTupleType(rest[0])) {
      const all = this.checker.getTypeArguments(rest[0]).map((one) => this.type(one, node, false));
      return this.make(node, "index", name("tuple"), this.make(node, "tuple", all));
    }
    if (rest.length === 1 && this.checker.isArrayType(rest[0])) {
      const [held] = this.checker.getTypeArguments(rest[0]);
      if (held.flags & TypeFlags.Any) throw new Refused(node, "say what this list holds, as in `const all: Place[] = []`");
      return this.make(node, "index", name("list"), this.type(held, node, whole));
    }
    throw new Refused(node, `a compiled rule has no values of type ${this.shown(type)}`);
  }

  // Statements.

  block(node) {
    const all = node.kind === Is.Block ? node.statements : [node];
    const made = all.flatMap((one) => this.statement(one));
    return made.length ? made : [this.make(node, "pass")];
  }
  /** The lines of a loop. `last` stands for what comes after each round. */
  round(node, last = null) {
    this.loops.push(last);
    const made = this.block(node);
    this.loops.pop();
    return made;
  }
  statement(node) {
    switch (node.kind) {
      case Is.VariableStatement:
        return this.variables(node.declarationList);
      case Is.IfStatement:
        return [this.make(
          node, "if", this.condition(node.expression), this.block(node.thenStatement),
          node.elseStatement ? this.block(node.elseStatement) : null,
        )];
      case Is.WhileStatement:
        return [this.make(node, "while", this.condition(node.expression), this.round(node.statement))];
      case Is.ForStatement: {
        const { initializer, condition, incrementor, statement } = node;
        const isList = initializer?.kind === Is.VariableDeclarationList;
        const first = isList ? this.variables(initializer) : initializer ? this.does(bare(initializer)) : [];
        const last = incrementor ? this.does(bare(incrementor)) : [];
        const holds = condition ? this.condition(condition) : this.make(node, "bool", true);
        return [...first, this.make(node, "while", holds, [...this.round(statement, last), ...last])];
      }
      case Is.ForOfStatement:
        return this.through(node);
      case Is.ReturnStatement:
        return this.returns(node.expression, node);
      case Is.ThrowStatement:
        return [this.make(node, "raise", this.thrown(node))];
      case Is.BreakStatement:
      case Is.ContinueStatement:
        if (node.label) throw new Refused(node, "a compiled rule leaves only the innermost loop");
        if (node.kind === Is.BreakStatement) return [this.make(node, "break")];
        return [...(this.loops.at(-1) ?? []), this.make(node, "continue")];
      case Is.Block:
        return this.block(node);
      case Is.EmptyStatement:
      case Is.TypeAliasDeclaration:
        return [];
      case Is.ExpressionStatement:
        return this.does(bare(node.expression));
    }
    throw new Refused(node, INSTEAD.get(node.kind) ?? "a compiled rule has no such statement");
  }
  variables(list) {
    const isConst = /^const\b/.test(list.getText());
    return list.declarations.flatMap((one) => {
      if (one.name.kind === Is.ObjectBindingPattern) {
        throw new Refused(one.name, "write a line for each of these, as in `const height = slide.height`");
      }
      if (!one.initializer) throw new Refused(one, "give this a value here, as in `let height = mm(0)` or `let last: Post | null = null`");
      if (one.name.kind === Is.ArrayBindingPattern) return this.several(one.name, bare(one.initializer), isConst);
      return [this.variable(one, one.name, one.initializer, isConst)];
    });
  }
  /** One name and its first value. What can change has a type of its own. */
  variable(node, name, from, isConst) {
    const target = this.make(name, "name", this.name(name));
    if (isConst && this.isLinks(from)) return this.make(node, "assign", target, this.expr(from));
    const isEmpty = bare(from).kind === Is.ArrayLiteralExpression && !bare(from).elements.length;
    const whole = this.isList(name) ? this.valueOf(name, "holdsWhole") : this.isWhole(name);
    const type = isConst && !isEmpty ? null : this.type(this.typeAt(name), name, whole);
    return this.make(node, "assign", target, this.fit(from, whole), type);
  }
  /** `const [first, second = other] = …` */
  several(pattern, from, isConst) {
    const names = pattern.elements;
    const isPlain = names.every((one) => !one.name || one.name.kind === Is.Identifier);
    if (!isPlain) throw new Refused(pattern, "a compiled rule needs plain names here");
    const isWritten = from.kind === Is.ArrayLiteralExpression && from.elements.length === names.length
      && !from.elements.some((one) => one.kind === Is.SpreadElement)
      && names.every((one) => one.name && !one.initializer && !one.dotDotDotToken);
    if (isWritten) return names.map((one, at) => this.variable(one, one.name, from.elements[at], isConst));
    if (!this.isList(from)) throw new Refused(from, "only a list has several values");
    const all = this.make(from, "name", from.kind === Is.Identifier && this.names.has(this.symbolOf(from)?.id) ? this.name(from) : this.fresh("all"));
    const before = from.kind === Is.Identifier && this.names.has(this.symbolOf(from)?.id) ? [] : [this.make(from, "assign", all, this.expr(from))];
    const isTuple = this.isTuple(from);
    return [...before, ...names.flatMap((one, at) => {
      // `const [, second] = …`
      if (!one.name) return [];
      const target = this.make(one.name, "name", this.name(one.name));
      const number = this.make(one, "int", at);
      if (one.dotDotDotToken) {
        const rest = this.make(one, "index", all, this.make(one, "slice", number, null));
        return [this.make(one, "assign", target, this.built(one, "list", rest))];
      }
      let value = isTuple ? this.make(one, "index", all, number) : this.script(one, "maybe_at", all, number);
      const whole = this.isWhole(one.name);
      // The list has whole numbers, and the other value or a later one is none.
      if (!whole && this.sortOf(one.name) === "number" && !isTuple && this.holdsWhole(from)) {
        throw new Refused(one, "write `const first = list[0]`, and then what holds if there is none");
      }
      const held = isTuple && this.checker.getTypeArguments(this.typeAt(from))[at];
      const can = (flag) => !held || each(held).some((type) => type.flags & flag);
      if (one.initializer && held && can(TypeFlags.Null) && can(TypeFlags.Undefined)) {
        throw new Refused(one, "this can be `null` too, and then the other value does not hold: take it as it is, and write `??`");
      }
      if (one.initializer && can(TypeFlags.Undefined)) value = this.script(one, "or", value, this.fit(one.initializer, whole));
      return [this.make(one, "assign", target, value, isConst ? null : this.type(this.typeAt(one.name), one, whole))];
    })];
  }
  through(node) {
    const [one] = node.initializer.declarations ?? [];
    if (!one || node.awaitModifier) throw new Refused(node, "write `for (const one of list)`");
    const list = this.numbered(node.expression) ?? node.expression;
    const isNumbered = list !== node.expression;
    if (!this.isList(list) || !this.asList(list)) throw new Refused(node.expression, "a compiled rule goes only through a list");
    let source = this.expr(list);
    if (isNumbered) source = this.built(node.expression, "enumerate", source);
    if (isNumbered && one.name.kind === Is.Identifier) throw new Refused(one, "write `const [index, one] of list.entries()`");
    return [this.make(node, "for", this.each(one), source, this.round(node.statement))];
  }
  /** What each value of a list is called: one name, or one for each part, `[post, along]`, where a part can be left out. */
  each(declared) {
    const { name } = declared;
    if (name.kind === Is.Identifier) return this.make(declared, "name", this.name(name));
    const parts = name.kind === Is.ArrayBindingPattern ? name.elements : [];
    const isPlain = (own) => !own.name || (own.name.kind === Is.Identifier && !own.initializer && !own.dotDotDotToken);
    if (!parts.length || !parts.every(isPlain)) throw new Refused(declared, "a compiled rule needs a plain name for each value here");
    const names = parts.map((own) => this.make(own, "name", own.name ? this.name(own.name) : this.fresh("none")));
    return this.make(declared, "tuple", names);
  }
  /** The list of `list.entries()`. */
  numbered(node) {
    node = bare(node);
    const isIt = node.kind === Is.CallExpression && node.expression.kind === Is.PropertyAccessExpression
      && node.expression.name.text === "entries" && this.isList(node.expression.expression);
    return isIt ? node.expression.expression : null;
  }
  thrown(node) {
    const call = bare(node.expression);
    const isOurs = call.kind === Is.CallExpression && call.expression.kind === Is.Identifier
      && this.symbolOf(call.expression)?.name === "noVerdictOn" && !this.topOf(call.expression);
    const [reason, thing] = isOurs ? call.arguments : [];
    if (!isOurs) {
      throw new Refused(node, "a rule throws only `noVerdictOn(\"too_short\", slide)`. For what cannot be, write `list[0]!`: then the rule stops with its line");
    }
    if (bare(reason).kind !== Is.StringLiteral) throw new Refused(reason, "write the reason here");
    return this.make(call, "call", this.lox(call, "NoVerdict"), [this.expr(reason), this.expr(thing)], []);
  }
  does(node) {
    if (node.kind === Is.CallExpression) return this.pushes(node) ?? [this.make(node, "do", this.expr(node))];
    if (node.kind === Is.BinaryExpression && node.operatorToken.kind === Is.CommaToken) {
      return [...this.does(bare(node.left)), ...this.does(bare(node.right))];
    }
    const grows = [Is.PlusPlusToken, Is.MinusMinusToken].includes(node.operator);
    const target = bare(grows ? node.operand : node.left);
    const name = (target) => {
      if (target.kind !== Is.Identifier || !this.names.has(this.symbolOf(target)?.id)) {
        throw new Refused(target, "a compiled rule changes only variables of the function: `push` to a list, or make a new one with `map`");
      }
      return this.make(target, "name", this.name(target));
    };
    if (grows) {
      const sign = node.operator === Is.PlusPlusToken ? "+" : "-";
      return [this.make(node, "set_present", name(target), this.make(node, "math", sign, name(target), this.make(node, "int", 1)))];
    }
    const sign = node.kind === Is.BinaryExpression && node.operatorToken.kind;
    const whole = (one) => (this.isList(one) ? this.valueOf(one, "holdsWhole") : this.isWhole(one));
    if (sign === Is.EqualsToken && target.kind === Is.ArrayLiteralExpression) {
      const from = bare(node.right);
      const [ones, others] = [target.elements.map(bare), from.kind === Is.ArrayLiteralExpression ? from.elements : []];
      if (ones.length !== others.length || others.some((one) => one.kind === Is.SpreadElement)) {
        throw new Refused(node, "write as many values as names, as in `[worst, at] = [gap, place]`");
      }
      return [this.make(
        node, "assign", this.make(target, "tuple", ones.map(name)),
        this.make(from, "tuple", others.map((one, at) => this.fit(one, whole(ones[at])))),
      )];
    }
    if (sign === Is.EqualsToken) {
      // The loop may come back here with the new value. Keep the checker’s
      // proof about the right hand side, even if the variable allows null.
      const what = this.can(node.right, NONE) ? "assign" : "set_present";
      return [this.make(node, what, name(target), this.fit(node.right, whole(target)))];
    }
    if (CHANGES.has(sign) && this.sortOf(target) === "number" && this.sortOf(node.right) === "number") {
      return [this.make(node, "set_present", name(target), this.make(node, "math", CHANGES.get(sign), name(target), this.expr(node.right)))];
    }
    if (sign >= Is.FirstAssignment && sign <= Is.LastAssignment) {
      throw new Refused(node, "write this out, as in `count = count ?? 0` or `half = half / 2`");
    }
    if ([Is.AmpersandAmpersandToken, Is.BarBarToken].includes(sign)) throw new Refused(node, "write `if (…) …` for this");
    throw new Refused(node, INSTEAD.get(node.kind) ?? "this line does nothing that a compiled rule knows");
  }
  /** `list.push(one, other)` */
  pushes(node) {
    const { expression: called, arguments: given } = node;
    if (called.kind !== Is.PropertyAccessExpression || !this.isList(called.expression)) return null;
    const name = called.name.text;
    if (["sort", "reverse"].includes(name)) {
      throw new Refused(node, `write \`const sorted = list.to${name === "sort" ? "Sorted" : "Reversed"}(…)\`: that leaves the list as it is`);
    }
    if (name === "forEach") throw new Refused(node, "write `for (const one of list) { … }`");
    if (!["push", "unshift", "pop", "shift", "splice", "fill"].includes(name)) throw new Refused(node, "this line does nothing with its value");
    if (name !== "push") throw new Refused(node, `a compiled rule has no \`${name}\` for a list: only \`push\` changes one, and \`slice\`, \`filter\` and \`[one, ...list]\` make another`);
    const list = bare(called.expression);
    if (list.kind !== Is.Identifier || !this.names.has(this.symbolOf(list)?.id)) {
      throw new Refused(list, "a compiled rule adds only to a list with a name in the same function");
    }
    if (!this.valueOf(list, "isFresh")) {
      throw new Refused(list, "this list can have another name elsewhere: add only to one that is made in this function, as in `const all = [...list]`");
    }
    // JavaScript has all of them before it adds the first.
    const late = given.slice(1).find((one) => one.kind !== Is.SpreadElement && !this.isPlain(one) && !(bare(one).kind === Is.Identifier));
    if (late) throw new Refused(late, "write a `push` for each value");
    const whole = this.valueOf(list, "holdsWhole");
    return given.map((one) => {
      if (one.kind === Is.SpreadElement) throw new Refused(one, "write `for (const one of others) list.push(one)`");
      return this.make(node, "do", this.call(node, this.expr(list), "append", this.fit(one, whole)));
    });
  }
  returns(value, node) {
    if (!this.isJudge) {
      if (!value) return [this.make(node, "return", null)];
      // An arrow function that only does something.
      if (each(this.gives).every((one) => one.flags & TypeFlags.Void)) return this.does(bare(value));
      return [this.make(node, "return", this.fit(value, this.whole))];
    }
    if (!value) throw new Refused(node, "`judge` returns a value or `null`");
    value = bare(value);
    const nothing = this.make(node, "return", this.call(value, this.lox(value, "Measured"), "nothing"));
    if (value.kind === Is.NullKeyword) return [nothing];
    if (value.kind === Is.ConditionalExpression) {
      const [yes, no] = [value.whenTrue, value.whenFalse].map((one) => this.returns(one, one));
      return [this.make(value, "if", this.condition(value.condition), yes, no)];
    }
    if (value.kind !== Is.ObjectLiteralExpression) {
      if (!this.can(value, NONE)) return [this.make(node, "return", this.measures(value, this.measured(value)))];
      const name = this.make(value, "name", this.fresh("measured"));
      return [
        this.make(value, "assign", name, this.measured(value)),
        this.make(node, "if", this.isNone(value, name, true), [nothing], null),
        this.make(node, "return", this.measures(value, name)),
      ];
    }
    return [this.make(node, "return", this.measurement(value))];
  }
  measurement(value) {
    const parts = this.parts(value);
    for (const name of parts.keys()) {
      if (!["value", "at", "show", "lowerBound", "upperBound", "soFar"].includes(name)) throw new Refused(parts.get(name), "`judge` returns `value`, optional `at` and `show`, and at most one of `lowerBound`, `upperBound` or `soFar`");
    }
    // JavaScript works them out as they are written, and the first that is not known is told.
    const order = ["value", "at", "show", "lowerBound", "upperBound", "soFar"].filter((name) => parts.has(name));
    const last = [...parts.keys()].findLast((name, at) => name !== order[at]);
    if (last && ![...parts.values()].every((one) => bare(one).kind === Is.Identifier || bare(one).kind === Is.ObjectLiteralExpression)) {
      throw new Refused(value, "write `value`, `at` and `show` in this order: the first that is not known is told");
    }
    let made = this.measures(value, this.measured(parts.get("value")));
    if (parts.has("at")) made = this.call(parts.get("at"), made, "at", this.expr(parts.get("at")));
    if (parts.has("show")) {
      const places = [...this.parts(bare(parts.get("show")))].map(([name, one]) => {
        if (!this.labels.includes(name)) throw new Refused(one, `list \`${name}\` in \`shows\` of the rule`);
        return [name, this.expr(one)];
      });
      const show = this.make(value, "attribute", made, "show");
      if (places.length) made = this.make(value, "call", show, [], places);
    }
    if (parts.has("soFar")) {
      const flag = bare(parts.get("soFar"));
      if (flag.kind !== Is.TrueKeyword || parts.has("lowerBound") || parts.has("upperBound")) {
        throw new Refused(flag, "write `soFar: true` without another bound");
      }
      made = this.call(flag, made, "so_far");
    }
    for (const name of ["lowerBound", "upperBound"]) {
      if (!parts.has(name)) continue;
      const bound = bare(parts.get(name));
      if (bound.kind !== Is.ArrayLiteralExpression || bound.elements.length !== 2) {
        throw new Refused(bound, "give the reason and thing together, e.g. ['missing_link', frame]");
      }
      made = this.call(bound, made, snake(name), ...bound.elements.map(one => this.expr(one)));
    }
    return made;
  }
  measures(node, value) {
    return this.make(node, "call", this.lox(node, "Measured"), [value], []);
  }
  /** The value that is compared with the limit. */
  measured(node) {
    const sort = this.sortOf(node);
    if (sort !== "number" && !this.quantities.has(sort)) {
      throw new Refused(node, "write `{ value, at }` in `judge` itself: a function gives a value or a place");
    }
    const value = this.expr(node);
    if (this.isCount && !this.isWhole(node)) {
      throw new Refused(node, "the limit is a whole number, and this need not be one: write `Math.round(…)`, `Math.floor(…)` or `Math.ceil(…)`");
    }
    return value;
  }
  /** Names and values of an object that is written out. */
  parts(node) {
    if (node.kind !== Is.ObjectLiteralExpression) throw new Refused(node, "write this object out here");
    return new Map(node.properties.map((one) => {
      const isName = [Is.Identifier, Is.StringLiteral].includes(one.name?.kind);
      if (isName && one.kind === Is.PropertyAssignment) return [one.name.text, one.initializer];
      if (isName && one.kind === Is.ShorthandPropertyAssignment) return [one.name.text, one.name];
      throw new Refused(one, "a compiled rule needs a plain name and a value here");
    }));
  }

  // Values.

  /** A value for a place that holds a type of its own: a number is a float unless all that comes there is whole. */
  fit(node, whole, isCopy = false) {
    const plain = bare(node);
    if (this.isTuple(plain)) return this.expr(node);
    if (this.isList(plain)) {
      const value = this.isLinks(plain) ? this.built(node, "list", this.expr(node)) : this.expr(node);
      const [held] = this.checker.getTypeArguments(each(this.typeAt(plain)).find((one) => !(one.flags & NONE)));
      if (whole || !plain.elements?.length && plain.kind === Is.ArrayLiteralExpression) return value;
      if (this.sort(held) !== "number" || !this.holdsWhole(plain)) return value;
      // What follows is a new list. JavaScript has one with two names, and either could still grow.
      if (!isCopy && !this.isFresh(plain)) throw new Refused(node, "a list of whole numbers meets others here: write `[...list]`");
      const one = this.make(node, "name", this.fresh("one"));
      return this.make(node, "list", [this.make(node, "each", this.built(node, "float", one), one, value, null)]);
    }
    if (whole || this.sortOf(plain) !== "number") return this.expr(node);
    if (plain.kind === Is.NumericLiteral) return this.make(node, "float", Number(plain.text));
    const value = this.expr(node);
    if (!this.can(plain, NONE)) return this.built(node, "float", value);
    if (!this.isWhole(plain)) return value;
    if (!this.isPath(plain)) throw new Refused(node, "give this number a name first, as in `const count = …`");
    return this.make(node, "choice", this.isNone(node, value, true), this.make(node, "nothing"), this.built(node, "float", value));
  }
  /** Whether it is a list that only this place knows. */
  isFresh(node) {
    node = bare(node);
    if (node.kind === Is.ConditionalExpression) return this.isFresh(node.whenTrue) && this.isFresh(node.whenFalse);
    if ([Is.ArrayLiteralExpression, Is.NullKeyword].includes(node.kind)) return true;
    return node.kind === Is.CallExpression && node.expression.kind === Is.PropertyAccessExpression && this.isList(node.expression.expression)
      && ["map", "filter", "slice", "concat", "toSorted", "toReversed"].includes(node.expression.name.text) && !this.isLinks(node);
  }
  /** Whether it is the same whenever it is worked out, and is always known. */
  isSettled(node) {
    node = bare(node);
    if (node.kind === Is.PropertyAccessExpression && node.name.text === "length") return this.isList(node.expression) && this.isSettled(node.expression);
    return node.kind === Is.Identifier || this.isPlain(node);
  }
  /** Whether it is a list as the map has it: the module does not copy that. */
  isLinks(node) {
    node = bare(node);
    if (node.kind === Is.PropertyAccessExpression) return this.property(node)?.link === "several";
    if (node.kind === Is.ConditionalExpression) return this.isLinks(node.whenTrue) && this.isLinks(node.whenFalse);
    if (node.kind === Is.CallExpression) {
      const { expression: called } = node;
      return called.kind === Is.PropertyAccessExpression && called.name.text === "slice" && this.isLinks(called.expression);
    }
    if (node.kind !== Is.Identifier) return false;
    const declared = this.declaredAs(this.symbolOf(node));
    return declared?.kind === Is.VariableDeclaration && Boolean(declared.initializer)
      && /^const\b/.test(declared.parent.getText()) && this.isLinks(declared.initializer);
  }
  /** Whether it is a variable, or a property of one: that can be asked twice. */
  isPath(node) {
    node = bare(node);
    if (node.kind === Is.Identifier) return true;
    return node.kind === Is.PropertyAccessExpression && !node.questionDotToken && Boolean(this.property(node)) && this.isPath(node.expression);
  }
  condition(node) {
    node = bare(node);
    const sign = node.kind === Is.BinaryExpression && node.operatorToken.kind;
    if (sign === Is.AmpersandAmpersandToken || sign === Is.BarBarToken) {
      return this.make(node, sign === Is.BarBarToken ? "any" : "all", [this.condition(node.left), this.condition(node.right)]);
    }
    if (node.kind === Is.PrefixUnaryExpression && node.operator === Is.ExclamationToken) {
      return this.make(node, "not", this.condition(node.operand));
    }
    const sort = this.sortOf(node);
    if (["truth", "number", "text"].includes(sort)) return this.expr(node);
    if (sort === "?") throw new Refused(node, "write out what is asked here, such as `pit !== null`");
    return this.isNone(node, this.expr(node), false);
  }
  /** The property of the schema that this reads, if it is one. */
  property(node) {
    const sort = this.sortOf(node.expression);
    return this.kinds.has(sort) ? this.kinds.get(sort).get(node.name.text) : undefined;
  }

  expr(node) {
    node = bare(node);
    switch (node.kind) {
      case Is.NumericLiteral: {
        const value = Number(node.text);
        return this.make(node, Number.isSafeInteger(value) ? "int" : "float", value);
      }
      case Is.StringLiteral:
      case Is.NoSubstitutionTemplateLiteral:
        if (!node.text.isWellFormed()) throw new Refused(node, "this text ends inside of a character: write the whole one");
        return this.make(node, "text", node.text);
      case Is.TrueKeyword:
      case Is.FalseKeyword:
        return this.make(node, "bool", node.kind === Is.TrueKeyword);
      case Is.NullKeyword:
        return this.make(node, "nothing");
      case Is.Identifier:
        return this.identifier(node);
      case Is.PrefixUnaryExpression:
        if (node.operator === Is.ExclamationToken) return this.condition(node);
        if (node.operator === Is.MinusToken && this.sortOf(node.operand) === "number") {
          return this.make(node, "minus", this.expr(node.operand));
        }
        throw new Refused(node, "a compiled rule has only `!` and `-` before a value, and `++` as a line of its own");
      case Is.BinaryExpression:
        return this.binary(node);
      case Is.ConditionalExpression: {
        const { whenTrue, whenFalse } = node;
        const both = this.isAllWhole(node) || (this.isWhole(whenTrue) && this.isWhole(whenFalse));
        const isLinks = this.isLinks(node);
        const [yes, no] = [whenTrue, whenFalse].map((one) => (isLinks ? this.expr(one) : this.fit(one, both)));
        return this.make(node, "choice", this.condition(node.condition), yes, no);
      }
      case Is.ArrayLiteralExpression:
        return this.written(node);
      case Is.PropertyAccessExpression:
        if (node.questionDotToken) return this.maybe(node, node.expression, () => this.ask(node));
        return this.ask(node);
      case Is.NonNullExpression:
        return this.surely(bare(node.expression));
      case Is.ElementAccessExpression: {
        const table = !node.questionDotToken && this.tableOf(node.expression);
        if (this.sortOf(node.expression) === "text") throw this.textProblem(node);
        if (table) return this.lookup(node, table, node.argumentExpression);
        const { list, at } = this.position(node);
        if (this.isTuple(node.expression)) return this.make(node, "index", list, at);
        // A required forward list declares index zero on its array type.
        if (this.typeAt(node.argumentExpression).value === 0 && this.typeAt(node.expression).getProperty("0")) {
          return this.script(node, "at", list, at);
        }
        return this.script(node, "maybe_at", list, at);
      }
      case Is.NewExpression: {
        const sort = this.sortOf(node);
        if (!this.quantities.has(sort)) throw new Refused(node, "a compiled rule makes only quantities, such as `new Length(7, \"ft\")`, and lists");
        const [count, unit] = node.arguments;
        if (!unit) throw new Refused(node, `say the unit: \`new ${sort}(…, "…")\``);
        return this.make(node, "call", this.lox(node, sort), [this.expr(count), this.unit(unit)], []);
      }
      case Is.CallExpression: {
        const { expression: called } = node;
        if (node.questionDotToken) throw new Refused(node, "a compiled rule cannot read this call");
        if (called.kind === Is.PropertyAccessExpression && called.questionDotToken) {
          return this.maybe(node, called.expression, () => this.called(node));
        }
        return this.called(node);
      }
    }
    throw new Refused(node, INSTEAD.get(node.kind) ?? "a compiled rule cannot read this");
  }
  /** A property, or the length of a list. The thing before the dot is there. */
  ask(node) {
    if (this.sortOf(node.expression) === "text") throw this.textProblem(node);
    const { expression: owner, name } = node;
    if (this.isList(owner) && name.text === "length") return this.built(node, "len", this.expr(owner));
    if (this.sortOf(owner) === "ProfileSwing" && ["change", "length", "start", "end"].includes(name.text)) {
      return this.make(node, "attribute", this.expr(owner), name.text);
    }
    if (this.sortOf(owner) === "Reading" && ["value", "after", "at", "beside"].includes(name.text)) {
      return this.make(node, "attribute", this.expr(owner), name.text);
    }
    const own = this.property(node);
    if (own) return this.make(node, "attribute", this.expr(owner), own.name);
    const table = this.tableOf(owner);
    if (table) return this.lookup(node, table, null);
    const sort = this.sortOf(owner);
    if (this.quantities.has(sort)) throw new Refused(name, `ask a quantity for \`.count("…")\` of a unit`);
    if (this.isBuiltIn(owner, "Math")) throw new Refused(node, `write this number out: \`Math.${name.text}\` is ${Math[name.text]}`);
    throw new Refused(name, `a compiled rule cannot ask ${sort === "?" ? "this" : `a ${sort}`} for \`${name.text}\``);
  }
  /** `owner?.name`: none if there is no owner. */
  maybe(node, owner, make) {
    if (!this.isPath(owner)) throw new Refused(owner, "give this a name first, as in `const pit = …`");
    const { parent } = node;
    const goesOn = [Is.PropertyAccessExpression, Is.ElementAccessExpression, Is.CallExpression, Is.NonNullExpression].includes(parent.kind)
      && parent.expression === node && !parent.questionDotToken;
    if (goesOn) throw new Refused(node, "a compiled rule has `?.` once in a value: write `if (pit === null) …`");
    return this.make(node, "choice", this.isNone(node, this.expr(owner), false), make(), this.make(node, "nothing"));
  }
  /** A unit has to stand there: what it counts is worked out when the rule is built. */
  unit(node) {
    const plain = this.constant(bare(node));
    if (![Is.StringLiteral, Is.NoSubstitutionTemplateLiteral].includes(plain.kind)) throw new Refused(node, "write the unit here, in quotes");
    return this.make(node, "text", plain.text);
  }
  /** What a constant at the top of a file stands for, and everything else as it is. */
  constant(node) {
    for (let count = 0; count < 20 && node.kind === Is.Identifier; count++) {
      const top = this.topOf(node);
      if (top?.node.kind !== Is.VariableDeclaration || !top.node.initializer) break;
      node = this.staysAsWritten(top);
    }
    return node;
  }
  identifier(node) {
    const symbol = this.symbolOf(node);
    if (this.names.has(symbol?.id)) return this.make(node, "name", this.name(node));
    if (node.text === "undefined" && this.can(node, TypeFlags.Undefined)) return this.make(node, "nothing");
    const top = this.topOf(node);
    if (top?.node.kind === Is.VariableDeclaration && top.node.initializer && this.isPlain(top.node.initializer)) {
      this.staysAsWritten(top);
      // Written out at each use.
      const before = this.inline;
      this.inline ??= node;
      const value = this.expr(top.node.initializer);
      this.inline = before;
      return value;
    }
    if (FUNCTIONS.includes(top?.node.kind) || FUNCTIONS.includes(bare(top?.node.initializer)?.kind)) {
      throw new Refused(node, `call \`${node.text}\` here, or give it to \`map\`, \`filter\`, \`some\` or \`every\``);
    }
    if (["Infinity", "NaN"].includes(node.text)) {
      throw new Refused(node, `a compiled rule has no \`${node.text}\`: start with \`null\`, as in \`let best: number | null = null\``);
    }
    if (top) throw new Refused(node, `\`${node.text}\` is worked out where the file is read: a compiled rule takes from there only functions, and numbers, texts, quantities and lists that are written out`);
    throw new Refused(node, `a compiled rule cannot use \`${node.text}\` here`);
  }
  /** Whether it is the same wherever it is worked out, and needs no map. */
  isPlain(node, depth = 0) {
    node = bare(node);
    const isPlain = (one) => depth < 20 && this.isPlain(one, depth + 1);
    switch (node.kind) {
      case Is.NumericLiteral: case Is.StringLiteral: case Is.NoSubstitutionTemplateLiteral:
      case Is.TrueKeyword: case Is.FalseKeyword: case Is.NullKeyword:
        return true;
      case Is.PrefixUnaryExpression:
        return node.operator === Is.MinusToken && isPlain(node.operand);
      case Is.SpreadElement:
        return isPlain(node.expression);
      case Is.BinaryExpression:
        return CALCULATES.has(SIGNS.get(node.operatorToken.kind)) && isPlain(node.left) && isPlain(node.right);
      case Is.ArrayLiteralExpression:
        return node.elements.every(isPlain);
      case Is.CallExpression:
        return this.isLox(node.expression, "mm", "meters") && node.arguments.every(isPlain);
      case Is.NewExpression:
        return this.quantities.has(this.sortOf(node)) && node.arguments.every(isPlain);
      case Is.Identifier: {
        const top = this.topOf(node);
        return top?.node.kind === Is.VariableDeclaration && Boolean(top.node.initializer) && isPlain(this.staysAsWritten(top));
      }
    }
    return false;
  }
  /** Whether it is what JavaScript has under this name, and nothing of the user. */
  isBuiltIn(node, name) {
    return node.kind === Is.Identifier && node.text === name && !this.isOwn(this.fileNameOf(this.symbolOf(node)));
  }
  /** Whether it is a function of `loxodrome.rules` with one of these names. */
  isLox(node, ...names) {
    if (node.kind !== Is.Identifier) return false;
    const symbol = this.symbolOf(node);
    return names.includes(symbol?.name) && Boolean(this.fileNameOf(symbol)?.endsWith("/typescript/rules.ts"));
  }
  /** `[one, ...others]` */
  written(node) {
    if (this.isTuple(node) && node.elements.length && !this.lists.has(node)) {
      return this.make(node, "tuple", node.elements.map((one, at) => this.fit(one, this.rowWhole(node.parent, at))));
    }
    const whole = this.holdsWhole(node);
    const groups = [];
    for (const one of node.elements) {
      if (one.kind === Is.SpreadElement) groups.push(this.copy(one.expression, whole));
      else if (one.kind === Is.OmittedExpression) throw new Refused(node, "a compiled rule has no holes in a list");
      else if (Array.isArray(groups.at(-1)?.one)) groups.at(-1).one.push(this.fit(one, whole));
      else groups.push({ one: [this.fit(one, whole)] });
    }
    const lists = groups.map((group) => (group.one ? this.make(node, "list", group.one) : group));
    if (!lists.length) return this.make(node, "list", []);
    return lists.reduce((before, one) => this.make(node, "math", "+", before, one));
  }
  /** A new list with the same values. */
  copy(node, whole) {
    if (!this.isList(node) || !this.asList(node)) throw new Refused(node, "only a list can stand behind `...`");
    if (!whole && this.holdsWhole(node)) return this.fit(node, false, true);
    return this.built(node, "list", this.expr(node));
  }
  binary(node) {
    const { left, right } = node;
    const kind = node.operatorToken.kind;
    if (kind === Is.AmpersandAmpersandToken || kind === Is.BarBarToken) {
      // `a && b` is `a` itself if that is `null`. As a condition it is only yes or no.
      const isTruth = (one) => each(this.typeAt(one)).every((type) => type.flags & TypeFlags.BooleanLike);
      if (!isTruth(left) || !isTruth(right)) {
        const more = kind === Is.BarBarToken ? "For another value where there is none, write `??`" : "Write out what is asked, such as `pit !== null && …`";
        throw new Refused(node, `as a value this can be more than yes or no. ${more}`);
      }
      return this.condition(node);
    }
    if (kind === Is.QuestionQuestionToken) {
      const whole = this.isAllWhole(node);
      if (this.isList(node)) return this.script(node, "or", this.fit(left, whole), this.fit(right, whole));
      const isMixed = !whole && this.sortOf(left) === "number" && this.isWhole(left);
      if (isMixed && !this.isPath(left)) throw new Refused(left, "give this number a name first, as in `const count = …`");
      return this.script(node, "or", this.fit(left, whole), this.fit(right, whole));
    }
    if (kind === Is.PercentToken) {
      throw new Refused(node, "below zero `%` gives another rest here than in other languages: write `a - b * Math.floor(a / b)`, which is the same in every language");
    }
    if (kind === Is.AsteriskAsteriskToken) throw new Refused(node, "a compiled rule has no `**`: write `a * a`");
    if (kind >= Is.FirstAssignment && kind <= Is.LastAssignment) throw new Refused(node, "give a variable its value in a line of its own");
    const sign = SIGNS.get(kind);
    if (!sign) throw new Refused(node, `a compiled rule has no \`${node.operatorToken.getText()}\``);
    if (CALCULATES.has(sign)) {
      if (this.sortOf(left) !== "number" || this.sortOf(right) !== "number") {
        throw new Refused(node, "a compiled rule adds numbers, and makes no texts");
      }
      return this.make(node, "math", sign, this.expr(left), this.expr(right));
    }
    return this.compare(node, left, sign, right, LOOSE.has(kind));
  }
  compare(node, left, sign, right, isLoose) {
    const isNothing = (one) => bare(one).kind === Is.NullKeyword || (bare(one).kind === Is.Identifier && bare(one).text === "undefined");
    const none = [left, right].find(isNothing);
    if (none && ["==", "!="].includes(sign)) {
      const other = bare(none === left ? right : left);
      const [name, wrong, flag] = bare(none).kind === Is.NullKeyword
        ? ["undefined", "null", TypeFlags.Undefined] : ["null", "undefined", TypeFlags.Null];
      // The module knows one word for both.
      if (!isLoose && this.can(other, TypeFlags.Null) && this.can(other, TypeFlags.Undefined)) {
        throw new Refused(node, `this can be \`null\` and \`undefined\`: write \`${sign} null\`, which means both`);
      }
      if (!isLoose && this.can(other, flag)) throw new Refused(node, `this can be \`${name}\`, which is not \`${wrong}\`: compare it with \`${name}\``);
      return this.isNone(node, this.expr(other), sign === "==");
    }
    if (isLoose) throw new Refused(node, `write \`${sign}=\`: \`${sign}\` makes a number of a text`);
    const [one, two] = [this.sortOf(left), this.sortOf(right)];
    const isKnown = ["number", ...(["==", "!="].includes(sign) ? ["text", "truth"] : this.quantities)].includes(one);
    if (one !== two || !isKnown) {
      throw new Refused(node, `a compiled rule cannot compare ${this.shown(this.typeAt(left))} and ${this.shown(this.typeAt(right))} here`);
    }
    if (this.can(left, NONE) && this.can(right, NONE)) {
      throw new Refused(node, "both can be `null` or `undefined`: ask for that first, as in `if (one === null) …`");
    }
    return this.make(node, "compare", this.expr(left), [[sign, this.expr(right)]]);
  }
  /** The list and the number of `list[at]`. */
  position(node) {
    if (node.kind !== Is.ElementAccessExpression || node.questionDotToken || !this.isList(node.expression)) {
      throw new Refused(node, "a compiled rule cannot read this");
    }
    const at = bare(node.argumentExpression);
    if (this.sortOf(at) !== "number" || !this.isWhole(at)) throw new Refused(at, "a position is a whole number: write `Math.floor(…)`");
    return { list: this.expr(node.expression), at: this.expr(at) };
  }
  /** `list[at]!` and `list.at(-1)!`: the rule stops if there is no such place. */
  surely(node) {
    if (node.kind === Is.ElementAccessExpression && this.isList(node.expression)) {
      const { list, at } = this.position(node);
      return this.isTuple(node.expression) ? this.make(node, "index", list, at) : this.script(node, "at", list, at);
    }
    const asked = node.kind === Is.CallExpression && node.expression.kind === Is.PropertyAccessExpression
      && this.isList(node.expression.expression) ? node.expression.name.text : null;
    if (asked === "at") return this.make(node, "index", this.expr(node.expression.expression), this.counted(node.arguments[0], "a position"));
    if (asked === "find") return this.search(node, node.expression.expression, node.arguments[0], "found");
    const none = this.can(node, TypeFlags.Null) ? "null" : "undefined";
    throw new Refused(node, `\`!\` says that this is there, and nobody looks whether it is: give it a name, as in \`const found = …\`, and ask \`if (found === ${none}) …\``);
  }
  counted(node, what) {
    if (!this.isWhole(node)) throw new Refused(node, `${what} is a whole number: write \`Math.floor(…)\``);
    return this.expr(node);
  }
  /** The names that `TABLE[key]` can ask for, or that of `TABLE.name`. */
  keys(node, key) {
    if (!key) return [node.name.text];
    return each(this.typeAt(key)).map((one) => (one.flags & TypeFlags.StringLiteral ? one.value : null));
  }
  /** `SOFT[slide.ageGroup]`, with an object that is written out: one question after the other. */
  lookup(node, object, key) {
    const values = this.parts(object);
    const names = this.keys(node, key);
    if (names.some((name) => !values.has(name))) {
      throw new Refused(node, `a compiled rule has to see that \`${node.getText()}\` is always there`);
    }
    if (key && !this.isPath(key)) throw new Refused(key, "give this text a name first, as in `const group = …`");
    for (const name of names) {
      if (!this.isPlain(values.get(name))) throw new Refused(values.get(name), "a compiled rule needs a plain value here");
    }
    const whole = names.every((name) => this.isWhole(values.get(name)));
    const value = (name) => {
      const before = this.inline;
      this.inline ??= node;
      const made = this.fit(values.get(name), whole);
      this.inline = before;
      return made;
    };
    return names.slice(0, -1).reduceRight((rest, name) => {
      const is = this.make(key, "compare", this.expr(key), [["==", this.make(key, "text", name)]]);
      return this.make(node, "choice", is, value(name), rest);
    }, value(names.at(-1)));
  }

  // Calls.

  textProblem(node) {
    switch (node.expression.name?.text) {
      case "toUpperCase":
      case "toLowerCase":
        return new Refused(node, "text tests match case. Fold both texts in the data first, then write text.includes(part)");
      case "slice":
      case "substring":
      case "substr":
        return new Refused(node, "text cannot be sliced. Write text.startsWith(part) for a prefix or text.endsWith(part) for a suffix");
    }
    return new Refused(node, "compare two texts with text.includes(part), text.startsWith(part) or text.endsWith(part). Give one text without offsets");
  }

  called(node) {
    const { expression: called, arguments: given } = node;
    if (called.kind === Is.Identifier) return this.named(node, called, given);
    if (called.kind !== Is.PropertyAccessExpression) throw new Refused(node, "a compiled rule cannot call this");
    const name = called.name.text;
    const owner = called.expression;
    if (this.isBuiltIn(owner, "Math")) return this.math(node, name, given);
    if (this.isList(owner)) return this.list(node, name, bare(owner), given);
    const sort = this.sortOf(owner);
    if (sort === "text") {
      if (given.length !== 1 || !["includes", "startsWith", "endsWith"].includes(name)) throw this.textProblem(node);
      // Keep the receiver first, including when both operands read missing data.
      const method = name === "includes" ? "$includes" : name.toLowerCase();
      return this.call(node, this.expr(owner), method, this.expr(given[0]));
    }
    if (sort.startsWith("Set<") || sort.startsWith("ReadonlySet<")) return this.member(node, name, owner, given);
    const word = snake(name);
    if (this.quantities.has(sort)) {
      if (name === "count") return this.call(node, this.expr(owner), "count", this.unit(given[0]));
      const [one, two] = [this.expr(owner), ...given.map((one) => this.expr(one))];
      if (QUANTITY[name]) return this.make(node, "math", QUANTITY[name], one, two);
      if (name === "equals") return this.make(node, "compare", one, [["==", two]]);
      if (name === "partOf") return this.call(node, one, "part_of", two);
      if (["max", "min"].includes(name)) return this.built(node, name, one, two);
      if (name === "abs") return this.built(node, "abs", one);
    }
    if (this.isThing(sort)) {
      if (name === "equals") return this.make(node, "compare", this.expr(owner), [["==", this.expr(given[0])]]);
      if (name === "precedes") return this.call(node, this.expr(owner), word, this.expr(given[0]));
      if (name === "linksTo" || name === "written") {
        const part = this.linkProperty(given[0]);
        return this.call(node, this.expr(owner), word, part, ...given.slice(1).map(one => this.expr(one)));
      }
      if (name === "knows") return this.call(node, this.expr(owner), "knows", ...given.map((one) => this.known_(one, sort)));
    }
    if (sort === "Profile" && ["min", "max", "at", "first", "upTo", "trim", "between", "length", "mean", "shareBelow", "maxRate", "rateAt", "readings", "swings", "changeOver"].includes(name)) {
      // JSON would turn an overflowing numeric literal into null.
      if (name === "changeOver" && given.length === 1) {
        const length = bare(given[0]);
        if (length.kind === Is.CallExpression && length.arguments.length) {
          let count = this.constant(bare(length.arguments[0]));
          if (count.kind === Is.PrefixUnaryExpression) count = bare(count.operand);
          if ((count.kind === Is.NumericLiteral && !Number.isFinite(Number(count.text))) ||
              (count.kind === Is.Identifier && ["Infinity", "NaN"].includes(count.text) && !this.names.has(this.symbolOf(count)?.id))) {
            throw new Refused(count, "give a positive finite length, as in heights(line).changeOver(meters(5))");
          }
        }
      }
      return this.call(node, this.expr(owner), word, ...given.map((one) => this.expr(one)));
    }
    const isKnown = GEOMETRIES.includes(sort) ? (name === "heightUm" || name === "heightAt" || name === "knowsHeight" || OF_THINGS.includes(name)) : sort === "Place" ? OF_PLACES.includes(name) : this.isThing(sort) && OF_THINGS.includes(name);
    if (!isKnown) throw new Refused(called.name, `a compiled rule cannot ask ${sort === "?" ? "this" : `a ${sort}`} for \`${name}\``);
    return this.call(node, this.expr(owner), word, ...given.map((one) => this.expr(one)));
  }
  /** `"height"` in `slide.knows("height")`. */
  known_(node, sort) {
    const own = bare(node).kind === Is.StringLiteral && this.kinds.get(sort)?.get(bare(node).text);
    if (!own) throw new Refused(node, "write the name of a property here, in quotes");
    return this.make(node, "attribute", this.lox(node, sort), own.name);
  }
  linkProperty(node) {
    const link = bare(node);
    const ownerKind = link.kind === Is.PropertyAccessExpression && this.symbolOf(link.expression)?.name;
    const property = this.kinds.get(ownerKind)?.get(link.name.text);
    if (!property?.link) throw new Refused(link, "give the link with its kind, such as Frame.posts");
    return this.make(link, "attribute", this.lox(link, ownerKind), property.name);
  }
  named(node, called, given) {
    if (given.some((one) => one.kind === Is.SpreadElement)) throw new Refused(node, "give this function a value for each name");
    if (this.isLox(called, "mm", "meters")) {
      return this.make(node, "call", this.lox(called, called.text === "mm" || this.symbolOf(called).name === "mm" ? "mm" : "meters"), [this.expr(given[0])], []);
    }
    if (this.isLox(called, "isDrawn", "lineThrough", "nearestGap", "pairedGap", "heightAbove", "heights", "squareRoot", "logarithm")) {
      return this.make(node, "call", this.lox(called, snake(this.symbolOf(called).name)), given.map((one) => this.expr(one)), []);
    }
    if (this.isLox(called, "inOrder", "reachable")) {
      const args = [this.expr(given[0])];
      if (given[1]) {
        const fn = bare(given[1]);
        const param = fn.parameters?.[0];
        if (fn.kind !== Is.ArrowFunction || fn.parameters.length !== 1 || param.name.kind !== Is.Identifier ||
            param.initializer || param.dotDotDotToken || !arrowValue(fn)) throw new Refused(fn, "write (one) => expression");
        args.push(this.make(fn, "unary", this.name(param.name), this.expr(arrowValue(fn))));
      }
      if (given[2]) args.push(this.counted(given[2], "a step limit"));
      return this.make(node, "call", this.lox(called, snake(this.symbolOf(called).name)), args, []);
    }
    if (this.isLox(called, "emit")) {
      const [other, answer, along] = given;
      const fn = bare(answer);
      const args = [this.expr(other)];
      if (fn.kind === Is.ArrowFunction) {
        const result = arrowValue(fn);
        if (fn.parameters.length || !result) throw new Refused(fn, "give emit () => ({ value, at })");
        args.push(this.make(fn, "lambda", this.measurement(bare(result))));
      } else {
        args.push(this.measurement(fn));
      }
      if (along) args.push(this.expr(along));
      return this.make(node, "call", this.lox(called, "emit"), args, []);
    }
    if (this.isLox(called, "setting", "also")) {
      const name = this.symbolOf(called).name;
      const args = [this.expr(given[0])];
      if (given[1]) args.push(name === "setting" ? this.lox(given[1], this.symbolOf(bare(given[1]))?.name) : this.expr(given[1]));
      return this.make(node, "call", this.lox(called, name), args, []);
    }
    if (this.isLox(called, "incoming")) {
      return this.make(node, "call", this.lox(called, "incoming"), [this.expr(given[0]), this.linkProperty(given[1])], []);
    }
    if (this.isLox(called, "near", "nearDrawn", "nearIfCovered")) {
      const name = snake(this.symbolOf(called).name);
      return this.make(node, "call", this.lox(called, name), [this.kind(given[0]), this.expr(given[1]), this.expr(given[2])], []);
    }
    if (this.isLox(called, "noVerdictOn")) throw new Refused(node, "write `throw` before it");
    const measure = this.measureOf(called);
    if (measure) {
      const values = given.map((one, at) => {
        const wants = measure.takes[at]?.list ?? measure.takes[at];
        const isWhole = wants === "whole number";
        if (isWhole && !this.isAllWhole(one)) throw new Refused(one, "this takes whole numbers: write `Math.round(…)` or `Math.floor(…)`");
        return this.fit(one, isWhole);
      });
      return this.make(node, "call", this.lox(called, measure.name, "kinds"), values, []);
    }
    const own = this.functionOf(called, this.wholesOf(called, given));
    if (own) {
      const late = given.find((one, at) => own.node.parameters[at]?.initializer && this.can(one, TypeFlags.Undefined));
      if (late) throw new Refused(late, "this can be `undefined`, and then the function takes its own value: write `??` and which one you mean");
      return this.user(node, called, own, given.map((one, at) => this.fit(one, own.wholes[at])));
    }
    if (this.isBuiltIn(called, "Number") && given.length === 1 && !this.can(given[0], NONE)) {
      const sort = this.sortOf(given[0]);
      if (sort === "truth") return this.built(node, "int", this.expr(given[0]));
      if (sort === "number") return this.expr(given[0]);
      throw new Refused(node, sort === "text" ? "write the number itself: a compiled rule makes no number of a text" : "ask a quantity for `.count(\"…\")` of a unit");
    }
    throw new Refused(node, `a compiled rule cannot call \`${called.text}\``);
  }
  /** A class of the schema as a value. */
  kind(node) {
    const { name } = this.symbolOf(bare(node)) ?? {};
    if (!this.kinds.has(name)) throw new Refused(node, "`near` finds a kind of the schema: write its name here");
    return this.lox(node, name);
  }
  /** Call a function of the user. What is left out there is written here. */
  user(node, called, own, values) {
    const { file, node: { parameters } } = own;
    for (const one of parameters.slice(values.length)) {
      if (!one.initializer) {
        values.push(this.make(node, "nothing"));
        continue;
      }
      if (!this.isPlain(one.initializer)) throw new Refused(one, "a compiled function has only a plain value here, such as `false` or `mm(300)`");
      const before = this.inline;
      this.inline ??= node;
      values.push(this.fit(one.initializer, own.wholes[parameters.indexOf(one)]));
      this.inline = before;
    }
    const name = file === this.own.file ? this.make(called, "name", own.name) : this.lox(called, own.name, file.name);
    return this.make(node, "call", name, values, []);
  }
  math(node, name, given) {
    const [one] = given;
    if (["floor", "ceil"].includes(name)) return this.make(node, "call", this.lox(node, name, "math"), [this.expr(one)], []);
    if (name === "sqrt") return this.make(node, "call", this.lox(node, name, "math"), [this.expr(one)], []);
    if (name === "trunc") return this.built(node, "int", this.expr(one));
    if (name === "round") return this.script(node, "round", this.expr(one));
    if (name === "abs") return this.built(node, "abs", this.expr(one));
    if (["max", "min"].includes(name)) {
      if (!one) throw new Refused(node, `\`Math.${name}\` needs a value`);
      if (given.length === 1 && one.kind === Is.SpreadElement) return this.built(node, name, this.expr(one.expression));
      const whole = given.every((one) => this.isWhole(one));
      if (given.length === 1) return this.expr(one);
      if (!given.some((one) => one.kind === Is.SpreadElement)) return this.built(node, name, ...given.map((one) => this.fit(one, whole)));
      throw new Refused(node, `write \`Math.${name}(…)\` with values, or with one \`...list\``);
    }
    throw new Refused(node, `a compiled rule has no \`Math.${name}\`. It has \`abs\`, \`ceil\`, \`floor\`, \`max\`, \`min\`, \`round\`, \`sqrt\` and \`trunc\``);
  }
  /** `SOFT.has(group)`, with a set at the top of a file that is written out. */
  member(node, name, owner, [value]) {
    const set = this.constant(bare(owner));
    const list = set.kind === Is.NewExpression && set.arguments?.length === 1 && bare(set.arguments[0]);
    if (name !== "has" || !list || list.kind !== Is.ArrayLiteralExpression || !this.isPlain(list)) {
      throw new Refused(node, "a compiled rule has lists, and only `has` of a set that is written out at the top of a file");
    }
    const before = this.inline;
    this.inline ??= owner;
    const all = this.expr(list);
    this.inline = before;
    return this.make(node, "compare", this.expr(value), [["in", all]]);
  }

  // Lists.

  /** What a list calls for each of its values: `(one, index) => …`, or a function by its name. */
  by(node, list, most, isTest = false) {
    if (node?.kind === Is.Identifier) {
      const measure = this.measureOf(node);
      const own = measure ? null : this.functionOf(node, this.passes(node, list));
      if (!own && !measure) throw new Refused(node, "write this as `(one) => value`");
      if (isTest) {
        const [signature] = this.checker.getSignaturesOfType(this.typeAt(node), SignatureKind.Call);
        const gives = this.checker.getReturnTypeOfSignature(signature);
        if (this.sort(gives) !== "truth") throw new Refused(node, "write out what is asked, as in `(one) => near(one) !== null`");
      }
      const count = own ? own.node.parameters.length : 1;
      if (count > most) throw new Refused(node, `\`${node.text}\` would get the list itself as well: write \`(one) => ${node.text}(one)\``);
      const names = Array.from({ length: Math.max(1, count) }, () => this.make(node, "name", this.fresh("one")));
      const whole = own ? this.passedWhole(node, list) : measure.gives === "whole number";
      const call = () => (own
        ? this.user(node, node, own, names.slice(0, count))
        : this.make(node, "call", this.lox(node, measure.name, "kinds"), names, []));
      return { names, value: call, test: call, whole };
    }
    const value = [Is.ArrowFunction, Is.FunctionExpression].includes(node?.kind) ? arrowValue(node) : null;
    if (!value) throw new Refused(node, "write this as `(one) => value`, or write a loop");
    if (node.parameters.length > most) throw new Refused(node.parameters[most], "a compiled rule has no such value here");
    const names = node.parameters.map((own) => {
      if (own.initializer || own.dotDotDotToken) throw new Refused(own, "write a plain name here");
      return this.each(own);
    });
    if (!names.length) names.push(this.make(node, "name", this.fresh("one")));
    const whole = this.isAllWhole(value);
    return { names, value: () => this.fit(value, whole), test: () => this.condition(value), whole };
  }
  list(node, name, owner, given) {
    if (!this.asList(owner)) throw new Refused(owner, "write this as a list, such as `const both: Place[] = [here, there]`");
    if (name === "slice") {
      const [from, to] = given.map((one) => this.counted(one, "a position"));
      return this.make(node, "index", this.expr(owner), this.make(node, "slice", from ?? null, to ?? null));
    }
    if (name === "concat") {
      const whole = this.holdsWhole(node);
      const other = given.find((one) => !this.isList(one));
      if (other) throw new Refused(other, "write `[...list, one]`");
      return [owner, ...given].map((one) => this.copy(one, whole)).reduce((before, one) => this.make(node, "math", "+", before, one));
    }
    if (name === "at") return this.script(node, "maybe_at_end", this.expr(owner), this.counted(given[0], "a position"));
    if (["indexOf", "includes"].includes(name) && given.length === 1) return this.finds(node, name, owner, given[0]);
    const isNew = this.isFresh(owner);
    if (name === "toSorted" || (name === "sort" && isNew)) return this.sorts(node, owner, given[0]);
    if (name === "toReversed" && this.checker.isArrayType(this.typeAt(owner))) {
      const [item] = this.checker.getTypeArguments(this.typeAt(owner));
      if (this.checker.isTupleType(item)) {
        const pair = this.checker.getTypeArguments(item);
        if (pair.length === 2 && this.sort(pair[0]) === "Place" && this.sort(pair[1]) === "Angle") {
          throw new Refused(node, "a compiled rule cannot use `toReversed` on turns. Visit the corners in drawing order");
        }
      }
    }
    if (name === "toReversed" || (name === "reverse" && isNew)) return this.turned(node, this.fit(owner, this.holdsWhole(owner)));
    if (name === "reduce") return this.reduces(node, owner, given);
    if (name === "find" && given.length === 1) return this.search(node, owner, given[0], "first");
    if (!["map", "filter", "some", "every"].includes(name) || given.length !== 1) {
      const more = ["sort", "reverse"].includes(name) ? `write \`to${name === "sort" ? "Sorted" : "Reversed"}\`, which leaves the list as it is` : "write a loop";
      throw new Refused(node, `a compiled rule has no \`${name}\` for a list: ${more}`);
    }
    const { one, target, list, value, test } = this.asked(node, owner, given[0], name !== "map");
    if (name === "map") return this.make(node, "list", [this.make(node, "each", value(), target, list, null)]);
    if (name === "filter") return this.make(node, "list", [this.make(node, "each", one, target, list, test())]);
    const each = this.make(node, "each", this.built(node, "bool", test()), target, list, null);
    return this.built(node, name === "some" ? "any" : "all", each);
  }
  /** What goes through a list: the name of each of its values, and what is asked of them. */
  asked(node, owner, by, isTest) {
    // In JavaScript the list is there before its parts are looked at. So are the names, in both.
    const source = this.expr(owner);
    const { names: [one, at], value, test } = this.by(by, owner, 2, isTest);
    const target = at ? this.make(node, "tuple", [at, one]) : one;
    return { one, target, list: at ? this.built(node, "enumerate", source) : source, value, test };
  }
  /** `list.find(…)`, or with `found` the same behind a `!`: then the rule stops if there is none. */
  search(node, owner, by, word) {
    const { one, target, list, test } = this.asked(node, owner, by, true);
    return this.script(node, word, this.make(node, "each", one, target, list, test()));
  }
  finds(node, name, owner, value) {
    if (!["number", "text"].includes(this.sortOf(value))) throw new Refused(value, "a compiled rule looks for numbers and texts: write `list.some((one) => one.equals(…))`");
    if (!this.isSettled(value) && (name === "indexOf" || !this.isSettled(owner))) {
      throw new Refused(value, "give this value a name first, as in `const steepest = …`");
    }
    if (name === "includes") return this.make(node, "compare", this.expr(value), [["in", this.expr(owner)]]);
    // The first position of those that hold it.
    const [at, one] = [this.fresh("at"), this.fresh("one")].map((own) => this.make(node, "name", own));
    const every = this.make(node, "each", at, this.make(node, "tuple", [at, one]),
      this.built(node, "enumerate", this.expr(owner)), this.make(node, "compare", one, [["==", this.expr(value)]]));
    const none = this.make(node, "minus", this.make(node, "int", 1));
    return this.make(node, "call", this.make(node, "name", "min"), [this.make(node, "list", [every])], [["default", none]]);
  }
  turned(node, list) {
    return this.make(node, "index", list, this.make(node, "slice", null, null, true));
  }
  /** `(a, b) => a - b`, or the same with what a quantity counts. */
  sorts(node, owner, by) {
    const usage = "a compiled rule sorts numbers with `(a, b) => a - b`, and quantities with `(a, b) => a.count(\"mm\") - b.count(\"mm\")`. For the least of some things use `reduce`";
    const value = FUNCTIONS.includes(by?.kind) && by.parameters.length === 2 ? bare(arrowValue(by)) : null;
    if (value?.kind !== Is.BinaryExpression || value.operatorToken.kind !== Is.MinusToken) throw new Refused(by ?? node, usage);
    const names = by.parameters.map((one) => one.name.text);
    const units = [];
    const sides = [value.left, value.right].map(bare).map((side) => {
      const isCount = side.kind === Is.CallExpression && side.expression.kind === Is.PropertyAccessExpression
        && side.expression.name.text === "count" && this.quantities.has(this.sortOf(side.expression.expression));
      if (isCount) units.push(side.arguments[0].getText());
      const one = isCount ? bare(side.expression.expression) : side;
      return one.kind === Is.Identifier ? names.indexOf(one.text) : -1;
    });
    const isSame = units.length === 0 || (units.length === 2 && units[0] === units[1]);
    if (!isSame || !["0,1", "1,0"].includes(String(sides))) {
      const sorted = this.typeAt(by.parameters[0].name);
      const isPlain = this.sort(sorted) === "number" || this.quantities.has(this.sort(sorted));
      throw new Refused(by, isPlain ? usage : "a compiled rule sorts only numbers and quantities: make a list of those with `map`, sort that, and look with `find` for what a value belongs to. For the least of some things use `reduce`");
    }
    const sorted = this.built(node, "sorted", this.expr(owner));
    return sides[0] === 0 ? sorted : this.turned(node, sorted);
  }
  reduces(node, owner, [by, start]) {
    if (!FUNCTIONS.includes(by?.kind) || by.parameters.length !== 2) throw new Refused(by ?? node, "write this as `list.reduce((before, one) => value, start)`");
    const whole = this.isWhole(node);
    const source = this.expr(owner);
    const begins = start ? this.fit(start, whole) : null;
    const { names: [before, one] } = this.by(by, owner, 2);
    if (!start && !whole && this.sortOf(node) === "number" && this.holdsWhole(owner)) {
      throw new Refused(node, "give `reduce` what it starts with, such as `0`");
    }
    if (by.parameters[0].name.kind !== Is.Identifier) throw new Refused(by.parameters[0], "write a plain name here");
    const type = this.type(this.typeAt(by.parameters[0].name), by, whole);
    return this.make(node, "fold", before.at(-1), type, one, source, begins, this.fit(arrowValue(by), whole));
  }
}
