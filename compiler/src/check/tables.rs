//! A dict is a list of pairs in the order of their first write. Only the
//! compiler sees that list.
//!
//! A table at the top of a file is fixed, and so is what comes in as a
//! `Mapping`: the type says it, so a second name cannot make it writable. A
//! function can fill a dict that it or its caller made. A key never goes away
//! again. So a row keeps its place, and the count alone tells whether a dict
//! has changed under a loop.

use std::collections::HashSet;

use wasm_encoder::{BlockType, Instruction as W, ValType};

use super::loops::Source;
use super::{Body, Done, Fault, code, get, gets, set, store};
use crate::Problem;
use crate::ast::{Each, Expr, Kind, Span};
use crate::code::{Helper, Op, at as offset};
use crate::types::{Table, Type, View};

pub(super) const FIXED: &str = "a table at the top of a file is read-only, and so is a `Mapping`. Fill a dict that a function makes, such as `counts: dict[str, int] = {}`";
pub(super) const WORDS: &str = "A dict has `counts[key] = …`, `get`, `setdefault`, `keys`, `values` and `items`. To leave entries out write `{k: n for k, n in counts.items() if n > 0}`";
pub(super) const SHOWS: &str = "`keys`, `values` and `items` only show what a dict holds. Change the dict itself, as in `counts[key] = …`, or make a list of them, such as `list(counts.keys())`";
pub(super) const COPY: &str = "a compiled rule has no `dict(…)`. For a copy write `{k: n for k, n in counts.items()}`, and for an empty one `counts: dict[str, int] = {}`";
const KEYS: &str = "Write whole numbers, text, choices, bools, things or tuples of these as keys. Floats and quantities can compare equal after rounding";
const NONE: &str = "a table key cannot be None. Check `if key is not None` before looking it up";
const UNKNOWN: &str = "say what the empty list holds before putting it in a table, such as `sizes: list[int] = []`";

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
    _ => {
      return Err(Problem::new(
        key.at,
        format!("write the key itself here, or in a line below: `sizes[key] = …`. {KEYS}"),
      ));
    }
  })
}

/// Whether a value can be a key of this type as it lies there. A bool is no
/// int: who reads the keys later would get another value than in Python.
fn is_key(expr: &Expr, got: &Type, wanted: &Type) -> bool {
  match (&expr.kind, got, wanted) {
    (Kind::Tuple(parts), Type::Tuple(ones), Type::Tuple(twos)) => {
      parts.len() == twos.len()
        && parts
          .iter()
          .zip(ones.iter().zip(twos))
          .all(|(part, (one, two))| is_key(part, one, two))
    }
    (Kind::Text(text), _, Type::Choice(all)) => all.contains(text),
    (_, Type::Bool, Type::Int) => false,
    _ => got.fits(wanted) && got.slots() == wanted.slots(),
  }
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

/// Python and the module both tell things apart by their number on the map.
fn valid(kind: &Type) -> bool {
  match kind {
    Type::Int | Type::Bool | Type::Text | Type::Choice(_) | Type::Thing(_) => true,
    Type::Tuple(parts) => parts.iter().all(valid),
    _ => false,
  }
}

/// Whether a rule can write to this dict.
pub(super) fn writable(table: &Table, at: Span) -> Done {
  match (table.view, table.fixed) {
    (View::Table, false) => Ok(()),
    (View::Table, true) => Err(Problem::new(at, FIXED)),
    _ => Err(Problem::new(at, SHOWS)),
  }
}

/// What to write instead of `|=`.
pub(super) fn merged(kind: &Type) -> String {
  match kind {
    Type::Table(table) if table.fixed => FIXED.into(),
    Type::Table(_) => "set each entry by itself: `counts[key] = …`".into(),
    other => format!("`|=` does not work with {}", other.shown()),
  }
}

/// The dict that should come out. `{…}` never makes a view, so a name that
/// holds `sizes.values()` says nothing about it.
fn declared_table(declared: Option<&Type>, at: Span) -> Done<Option<&Table>> {
  match declared {
    Some(Type::Table(table)) if table.view != View::Table => Ok(None),
    Some(Type::Table(table)) if !valid(&table.key) => Err(Problem::new(at, KEYS)),
    Some(Type::Table(table)) => Ok(Some(table)),
    Some(Type::Maybe(of)) => declared_table(Some(of), at),
    _ => Ok(None),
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
    let declared = declared_table(declared, at)?;
    let fixed = self.constants > 0 || self.shared.world.is_script() || declared.is_some_and(|table| table.fixed);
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
      return Ok(Type::Table(Box::new(table.clone())));
    }
    let mut rows = Vec::new();
    let mut key_type = Type::Unknown;
    let mut value_type = Type::Unknown;
    for (key, value) in entries {
      let mut k = self.value(key, out)?;
      let mut v = self.declared_value(value, declared.map(|table| &table.value), out)?;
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
      return Err(Problem::new(at, UNKNOWN));
    }
    let (list, _) = self.gather(&rows, at, out)?;
    out.push(get(list));
    Ok(Type::Table(Box::new(Table {
      key: key_type,
      value: value_type,
      view: View::Table,
      fixed,
    })))
  }

  /// `{key: value for … in … if …}`: the last value of a key counts, and its
  /// first place.
  pub(super) fn table_of(
    &mut self,
    key: &Expr,
    each: &Each,
    declared: Option<&Type>,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    let declared = declared_table(declared, at)?.map(|table| Box::new(table.clone()));
    let value = &each.value;
    let keys = Expr {
      at: key.at.to(value.at),
      kind: Kind::Each(Box::new(Each {
        value: key.clone(),
        ..each.clone()
      })),
    };
    let source = self.stream(&keys, out)?;
    // Without room, since nobody knows yet how large an entry is.
    out.extend([Op::W(W::I32Const(0)), Op::W(W::I32Const(0))]);
    let list = self.help(Helper::New, at, out);
    let mut made = Type::Unknown;
    self.walk(&keys, &source, out, |own, kind, out| {
      let wanted = declared.as_ref().map_or(kind, |table| &table.key);
      let slots = own.as_key(key, kind, wanted, out)?;
      let got = own.declared_value(value, declared.as_ref().map(|table| &table.value), out)?;
      let table = declared.clone().unwrap_or_else(|| {
        Box::new(Table {
          key: kind.clone(),
          value: got.clone(),
          view: View::Table,
          fixed: false,
        })
      });
      if table.value.has_unknown() {
        return Err(Problem::new(value.at, UNKNOWN));
      }
      own.hint(value, &got, &table.value);
      own.convert(&got, &table.value, "this dict holds", value.at, out)?;
      let values = own.keep(&table.value, out);
      own.put_entry(list, &table, &slots, &values, at, out)?;
      made = Type::Table(table);
      Ok(())
    })?;
    out.push(get(list));
    Ok(made)
  }

  /// Work out a key that is going to be written.
  pub(super) fn key(&mut self, index: &Expr, table: &Table, out: &mut Vec<Op>) -> Done<Vec<u32>> {
    let got = self.value(index, out)?;
    self.as_key(index, &got, &table.key, out)
  }

  /// Take the key on the stack into locals, as the type that the dict has.
  fn as_key(&mut self, index: &Expr, got: &Type, wanted: &Type, out: &mut Vec<Op>) -> Done<Vec<u32>> {
    if matches!(got, Type::Maybe(_) | Type::Nothing) {
      return Err(Problem::new(index.at, NONE));
    }
    if !valid(got) || !valid(wanted) {
      return Err(Problem::new(index.at, KEYS));
    }
    if !is_key(index, got, wanted) {
      self.convert(got, wanted, "a key of this dict is", index.at, out)?;
    }
    Ok(self.keep(wanted, out))
  }

  /// `table[key] = value`. An entry that is there keeps its place and its key.
  pub(super) fn put_entry(
    &mut self,
    list: u32,
    table: &Table,
    key: &[u32],
    value: &[u32],
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done {
    let address = self.find_row(list, table, key, at, out)?;
    out.extend([get(address), Op::W(W::If(BlockType::Empty))]);
    Self::save(address, table.key.stride(), &table.value, value, out);
    out.push(Op::W(W::Else));
    gets(key, out);
    gets(value, out);
    self.add(list, &table.row(), at, out);
    out.push(Op::W(W::End));
    Ok(())
  }

  /// `table.setdefault(key, default)`. The default is worked out even on a hit.
  pub(super) fn or_put(
    &mut self,
    table: &Table,
    index: &Expr,
    default: &Expr,
    at: Span,
    out: &mut Vec<Op>,
  ) -> Done<Type> {
    self.shared.fills = true;
    let list = self.keep(&Type::Place, out)[0];
    let key = self.key(index, table, out)?;
    self.fitting(default, &table.value, "this dict holds", out)?;
    let value = self.keep(&table.value, out);
    let address = self.find_row(list, table, &key, at, out)?;
    out.extend([get(address), Op::W(W::If(BlockType::Empty))]);
    Self::load(address, table.key.stride(), &table.value, out);
    store(&value, out);
    out.push(Op::W(W::Else));
    gets(&key, out);
    gets(&value, out);
    self.add(list, &table.row(), at, out);
    out.push(Op::W(W::End));
    gets(&value, out);
    Ok(table.value.clone())
  }

  /// The address of the row with this key, or 0. The key has the type of the
  /// dict already.
  fn find_row(&mut self, list: u32, table: &Table, key: &[u32], at: Span, out: &mut Vec<Op>) -> Done<u32> {
    let found = self.local(ValType::I32);
    out.extend([Op::W(W::I32Const(0)), set(found)]);
    let rows = Source::Rows(list, table.row().stride());
    self.each(&rows, at, out, |own, _, out| {
      let row = own.keep(&Type::Place, out)[0];
      for (part, (&slot, kind)) in key.iter().zip(table.key.slots()).enumerate() {
        let (from, at) = if kind == ValType::I64 {
          (W::I64Load(offset(8 * part as u64, 3)), W::I64Ne)
        } else {
          (W::I32Load(offset(8 * part as u64, 2)), W::I32Ne)
        };
        out.extend([get(row), Op::W(from), get(slot), Op::W(at), Op::W(W::BrIf(0))]);
      }
      out.extend([get(row), set(found), Op::W(W::Br(2))]);
      Ok(())
    })?;
    Ok(found)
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
      return Err(Problem::new(at, NONE));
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
