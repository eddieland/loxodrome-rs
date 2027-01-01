//! A fixed table is a list of pairs in source order. Only the compiler
//! sees that list, so a second name for the table cannot make it writable.

use std::collections::HashSet;

use wasm_encoder::{Instruction as W, ValType};

use super::loops::Source;
use super::{Body, Done, Fault, code, get, gets, set, store};
use crate::Problem;
use crate::ast::{Expr, Kind, Span};
use crate::code::{Helper, Op};
use crate::types::{Table, Type, View};
use crate::world::{Item, Used, World};

pub(super) const FIXED: &str = "a table is read-only. Write all its entries together, or use a list of pairs";
const KEYS: &str = "Write whole numbers, text, choices, bools or tuples of these as keys. Floats and quantities can compare equal after rounding";

/// Even an unused constant runs at import. Do not let it hand a table
/// to unchecked code or change it with e.g. `OLD = SIZES.pop("shed")`.
pub(super) fn check_imports(world: &World, used: &Used) -> Done {
  let tables: HashSet<_> = used
    .constants
    .iter()
    .copied()
    .filter(|&n| matches!(world.constants[n].1.value.kind, Kind::Dict(_)))
    .collect();
  if tables.is_empty() {
    return Ok(());
  }
  let mut wrong = None;
  let mut pending = Vec::new();
  let mut reference = |file, name: &str, at, pending: &mut Vec<usize>| match world.item(file, name) {
    Some(Item::Function(n)) => pending.push(*n),
    Some(Item::Constant(n)) if tables.contains(n) => {
      wrong.get_or_insert(at);
    }
    _ => {}
  };
  let mut check = |file, value: &Expr| {
    let mut read = None;
    value.walk(&mut |part| match &part.kind {
      Kind::Index(owner, _) => read = Some(owner.at),
      Kind::Attribute(owner, word) if matches!(word.as_str(), "get" | "keys" | "items" | "values") => {
        read = Some(owner.at)
      }
      Kind::Name(name) if Some(part.at) != read => reference(file, name, part.at, &mut pending),
      _ => {}
    });
  };
  for (file, constant) in &world.constants {
    check(*file, &constant.value);
  }
  for word in &world.functions {
    for default in word.function.parameters.iter().filter_map(|arg| arg.default.as_ref()) {
      check(word.file, default);
    }
  }
  // A helper called during import need never be compiled. Follow its
  // references too, including aliases, without mistaking locals for globals.
  let mut seen = HashSet::new();
  while let Some(n) = pending.pop() {
    if !seen.insert(n) {
      continue;
    }
    let word = &world.functions[n];
    let mut own: HashSet<_> = word.function.parameters.iter().map(|arg| arg.name.clone()).collect();
    for statement in &word.function.body {
      statement.walk(&mut |_| {}, &mut |target, _| super::targets(target, &mut own));
    }
    for statement in &word.function.body {
      statement.walk(
        &mut |part| {
          if let Kind::Name(name) = &part.kind
            && !own.contains(name)
          {
            reference(word.file, name, part.at, &mut pending);
          }
        },
        &mut |_, _| {},
      );
    }
  }
  wrong.map_or(Ok(()), |at| {
    Err(Problem::new(
      at,
      "a table is read-only. At the top of a file use an entry such as SIZES[key], or read the table inside the rule",
    ))
  })
}

/// Python counts True as 1 and False as 0, also inside a tuple.
#[derive(Eq, Hash, PartialEq)]
enum Key<'a> {
  Whole(i64),
  Text(&'a str),
  Tuple(Vec<Self>),
}

fn literal(key: &Expr) -> Done<Key<'_>> {
  Ok(match &key.kind {
    Kind::Int(n) => Key::Whole(*n),
    Kind::Bool(b) => Key::Whole(i64::from(*b)),
    Kind::Text(s) => Key::Text(s),
    Kind::Tuple(parts) => Key::Tuple(parts.iter().map(literal).collect::<Done<_>>()?),
    _ => return Err(Problem::new(key.at, format!("write the key itself here. {KEYS}"))),
  })
}

/// A literal text can stand for a member of a declared schema choice.
/// Both use the same text slot. Never reinterpret a bool as an int here:
/// iterating the keys must still give a bool.
fn matches_key(expr: &Expr, kind: &Type) -> bool {
  match (&expr.kind, kind) {
    (Kind::Text(s), Type::Choice(all)) => all.contains(s),
    (Kind::Text(_), Type::Text) | (Kind::Int(_), Type::Int) | (Kind::Bool(_), Type::Bool) => true,
    (Kind::Tuple(parts), Type::Tuple(types)) => {
      parts.len() == types.len() && parts.iter().zip(types).all(|(part, kind)| matches_key(part, kind))
    }
    _ => false,
  }
}

fn valid(kind: &Type) -> bool {
  match kind {
    Type::Int | Type::Bool | Type::Text | Type::Choice(_) => true,
    Type::Tuple(parts) => parts.iter().all(valid),
    _ => false,
  }
}

impl Body<'_, '_> {
  pub(super) fn table(
    &mut self,
    entries: &[(Expr, Expr)],
    declared: Option<&Type>,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let declared = match declared {
      Some(Type::Table(table)) if !valid(&table.key) => return Err(Problem::new(at, KEYS)),
      Some(Type::Table(table)) => Some(table),
      _ => None,
    };
    let mut seen = HashSet::new();
    for (key, _) in entries {
      if !seen.insert(literal(key)?) {
        return Err(Problem::new(
          key.at,
          "the same key occurs twice. Write each key once (True equals 1 and False equals 0)",
        ));
      }
    }
    if entries.is_empty() {
      let Some(table) = declared else {
        return Err(Problem::new(
          at,
          "say what the empty table holds, such as `sizes: dict[str, int] = {}`",
        ));
      };
      out.extend([Op::W(W::I32Const(0)), Op::W(W::I32Const(table.row().stride()))]);
      let list = self.help(Helper::New, at, out);
      out.push(get(list));
      return Ok(Type::Table(table.clone()));
    }
    let mut rows = Vec::new();
    let mut key_type = Type::Unknown;
    let mut value_type = Type::Unknown;
    for (key, value) in entries {
      let mut k = self.value(key, out)?;
      let mut v = self.value(value, out)?;
      if let Some(table) = declared {
        if !matches_key(key, &table.key) {
          return Err(Problem::new(
            key.at,
            format!("write a key of type {}", table.key.shown()),
          ));
        }
        k = table.key.clone();
        self.convert(&v, &table.value, "the table holds", value.at, out)?;
        v = table.value.clone();
      }
      if key_type != Type::Unknown && key_type != k {
        return Err(Problem::new(key.at, "write all keys of a table with the same type"));
      }
      key_type = k.clone();
      value_type = value_type.join(&v).ok_or_else(|| {
        Problem::new(
          value.at,
          format!(
            "a table holds values of one type, and here are {} and {}",
            value_type.shown(),
            v.shown()
          ),
        )
      })?;
      rows.push(Type::Tuple(vec![k, v]));
    }
    if value_type.has_unknown() {
      return Err(Problem::new(
        at,
        "say what the empty list holds before putting it in a table, such as `sizes: list[int] = []`",
      ));
    }
    let (list, _) = self.gather(&rows, at, out)?;
    out.push(get(list));
    Ok(Type::Table(Box::new(Table {
      key: key_type,
      value: value_type,
      view: View::Table,
    })))
  }

  /// Both arguments of get are evaluated once, even on a hit.
  pub(super) fn lookup(
    &mut self,
    table: &Table,
    index: &Expr,
    default: Option<&Expr>,
    required: bool,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let list = self.local(ValType::I32);
    out.push(set(list));
    let kind = self.value(index, out)?;
    let slots = self.keep(&kind, out);
    let fallback = match default {
      Some(expr) => self.value(expr, out)?,
      None => Type::Nothing,
    };
    let other = self.keep(&fallback, out);
    let found = self.find_key(list, table, &kind, &slots, index.at, out)?;
    if required {
      out.push(Op::W(W::I32Eqz));
      self.fail_if(code(Fault::Key, at), out);
      gets(&found, out);
      return Ok(table.value.clone());
    }
    let mut yes = Vec::new();
    let mut no = Vec::new();
    gets(&found, &mut yes);
    gets(&other, &mut no);
    self.depth += 1;
    self.join_both((&table.value, at, yes), (&fallback, at, no), at, out)
  }

  /// Leave the presence flag on the stack. A stored None is still a hit.
  pub(super) fn find_key(
    &mut self,
    list: u32,
    table: &Table,
    kind: &Type,
    slots: &[u32],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Vec<u32>> {
    if matches!(kind, Type::Maybe(_) | Type::Nothing) {
      return Err(Problem::new(
        at,
        "a table key cannot be None. Check `if key is not None` before looking it up",
      ));
    }
    if !valid(kind) {
      return Err(Problem::new(at, KEYS));
    }
    let common = table.key.join(kind).ok_or_else(|| {
      Problem::new(
        at,
        format!(
          "this table has {} keys, and this is {}",
          table.key.shown(),
          kind.shown()
        ),
      )
    })?;
    gets(slots, out);
    self.convert(kind, &common, "this is", at, out)?;
    let wanted = self.keep(&common, out);
    let found = self.local(ValType::I32);
    let answer = self.slots(&table.value);
    out.extend([Op::W(W::I32Const(0)), set(found)]);
    self.each(&Source::List(list, table.row()), at, out, |own, _, out| {
      store(&answer, out);
      own.convert(&table.key, &common, "this is", at, out)?;
      let key = own.keep(&common, out);
      // Texts and choices share the host's interned text numbers. The
      // type check above keeps unrelated handles out of this comparison.
      for ((&a, &b), slot) in key.iter().zip(&wanted).zip(common.slots()) {
        let different = if slot == ValType::I64 { W::I64Ne } else { W::I32Ne };
        out.extend([get(a), get(b), Op::W(different), Op::W(W::BrIf(0))]);
      }
      out.extend([Op::W(W::I32Const(1)), set(found), Op::W(W::Br(2))]);
      Ok(())
    })?;
    out.push(get(found));
    Ok(answer)
  }
}
