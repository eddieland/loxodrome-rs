// What TypeScript lets pass and is a mistake in every rule: two lengths or two things compared with `===` are two objects,
// so never equal. The types cannot say so, because each type can be compared with itself. This asks the type checker what
// each side is.

import { SyntaxKind as Is } from "typescript/ast";
import { TypeFlags } from "typescript/sync";

const SAME = new Set([
  Is.EqualsEqualsToken, Is.EqualsEqualsEqualsToken, Is.ExclamationEqualsToken, Is.ExclamationEqualsEqualsToken,
]);
const ORDERS = new Set([Is.LessThanToken, Is.LessThanEqualsToken, Is.GreaterThanToken, Is.GreaterThanEqualsToken]);
const KEEPS = new Set(["add", "delete", "get", "has", "set"]);
const SEARCHES = new Set(["includes", "indexOf", "lastIndexOf"]);
const SORTS = new Set(["sort", "toSorted"]);

/** The types that a value can have. */
const each = (type) => (type.flags & TypeFlags.Union ? type.getTypes() : [type]);
const NOT_THERE = TypeFlags.Null | TypeFlags.Undefined | TypeFlags.Void;
const BOTH = new Set([Is.AmpersandAmpersandToken, Is.BarBarToken]);
const AND = new Set([Is.AmpersandAmpersandToken]);
const ASKS = new Set([...BOTH, Is.AmpersandAmpersandEqualsToken, Is.BarBarEqualsToken]);
const PICKS = new Set(["some", "every", "filter", "find", "findIndex", "findLast", "findLastIndex"]);

/** Problems of one file: where each begins, and what it says. */
export function lint(checker, file) {
  const found = [];
  const say = (node, text) => {
    const start = node.getStart();
    if (!found.some((one) => one.start === start && one.text === text)) found.push({ start, text });
  };
  const typeOf = (node) => checker.getTypeAtLocation(node);
  /** The name of an object that this can be. A class of `loxodrome.rules` has no value of its own for `===`. */
  const object = (type) => {
    const one = type && each(type).find((one) => one.flags & (TypeFlags.Object | TypeFlags.NonPrimitive));
    return one && checker.typeToString(one);
  };
  const isList = (type) => each(type).some((one) => checker.isArrayLikeType(one));
  const isQuantity = (type) =>
    each(type).every((one) => !(one.flags & TypeFlags.Object) || checker.getPropertyOfType(one, "dividedBy"));
  const instead = (name) =>
    name === "Place" ? "measure how far apart they are" : name.endsWith("[]") ? "compare what is in them" : "write `a.equals(b)`";
  const never = (node, name) =>
    say(node, `\`===\` asks whether two values of type ${name} are one object, not whether they are equal: ${instead(name)}`);
  const always = (node, type) => {
    if (type && each(type).every(object)) say(node, `a value of type ${object(type)} always counts as true, also a length of 0`);
  };
  const bare = (node) => (node.kind === Is.ParenthesizedExpression ? bare(node.expression) : node);
  const joins = (node, signs) => node.kind === Is.BinaryExpression && signs.has(node.operatorToken.kind);
  const condition = (node) => {
    node = bare(node);
    if (joins(node, BOTH)) [node.left, node.right].forEach(condition);
    else always(node, typeOf(node));
  };

  /** What a function gives back, without the functions in it. */
  const returned = (node) => {
    const found = [];
    const look = (one) => {
      if (one.kind === Is.ReturnStatement && one.expression) found.push(one.expression);
      if (![Is.ArrowFunction, Is.FunctionExpression, Is.FunctionDeclaration].includes(one.kind)) one.forEachChild(look);
    };
    look(node);
    return found;
  };

  const visit = (node) => {
    switch (node.kind) {
      case Is.BinaryExpression: {
        const sign = node.operatorToken.kind;
        if (SAME.has(sign)) {
          const [left, right] = [object(typeOf(node.left)), object(typeOf(node.right))];
          // `kind === Net` is sound: there is one object for each class.
          if (left && right && !(left.startsWith("typeof ") && right.startsWith("typeof "))) never(node, left);
        } else if (ORDERS.has(sign)) {
          for (const side of [typeOf(node.left), typeOf(node.right)]) {
            if (!isQuantity(side)) say(node, `a value of type ${object(side)} is neither smaller nor larger than another`);
          }
        } else if (ASKS.has(sign)) {
          // `isWide && length || mm(3)` is sound: the length, or something else.
          if (sign !== Is.BarBarToken || !joins(bare(node.left), AND)) condition(node.left);
        }
        break;
      }
      case Is.SwitchStatement: {
        const name = object(typeOf(node.expression));
        for (const one of node.caseBlock.clauses) {
          if (one.expression && name && object(typeOf(one.expression))) never(one.expression, name);
        }
        break;
      }
      case Is.PrefixUnaryExpression: {
        if (node.operator === Is.ExclamationToken) condition(node.operand);
        else if (object(typeOf(node.operand))) {
          say(node, `this makes a plain number of a ${object(typeOf(node.operand))}: write \`.times(-1)\``);
        }
        break;
      }
      case Is.VariableStatement:
        if (node.parent.kind === Is.SourceFile && !node.getText().match(/^(export\s+|declare\s+)*const\b/)) {
          say(node, "this outlives one judgement, and a rule must not keep anything: write `const`, or move it into `judge`");
        }
        break;
      case Is.IfStatement:
      case Is.WhileStatement:
      case Is.DoStatement:
        condition(node.expression);
        break;
      case Is.ForStatement:
        if (node.condition) condition(node.condition);
        break;
      case Is.ConditionalExpression:
        condition(node.condition);
        break;
      case Is.CallExpression: {
        const { expression: called, arguments: given } = node;
        if (called.kind !== Is.PropertyAccessExpression) break;
        if (called.getText() === "Object.is" && given.length === 2 && given.every((one) => object(typeOf(one)))) {
          never(node, object(typeOf(given[0])));
          break;
        }
        // `new Set()` does not say what it holds.
        if (KEEPS.has(called.name.text) && given.length && /^(Readonly)?(Set|Map)</.test(object(typeOf(called.expression)) ?? "")) {
          const name = object(typeOf(given[0]));
          if (name) never(node, name);
          break;
        }
        const list = each(typeOf(called.expression)).find((one) => !(one.flags & NOT_THERE));
        if (!list || !checker.isArrayLikeType(list)) break;
        const held = checker.getIndexTypeOfType(list, checker.getNumberType());
        if (SEARCHES.has(called.name.text) && object(held)) never(called.name, object(held));
        if (SORTS.has(called.name.text) && !given.length && !each(held).every((one) => one.flags & TypeFlags.StringLike)) {
          say(called.name, "without a function this sorts by the letters, so 10 comes before 9: write `(a, b) => …`");
        }
        if (PICKS.has(called.name.text) && given.length) {
          const [by] = given;
          if (by.kind === Is.ArrowFunction || by.kind === Is.FunctionExpression) {
            if (by.body.kind === Is.Block) returned(by.body).forEach(condition);
            else condition(by.body);
          }
          if (by.getText() === "Boolean") always(by, held);
        }
        break;
      }
      case Is.NewExpression: {
        if (!["Set", "Map"].includes(node.expression.getText())) break;
        const name = object(checker.getTypeArguments(typeOf(node))[0]);
        if (name) never(node, name);
      }
    }
    node.forEachChild(visit);
  };
  visit(file);
  return found;
}
