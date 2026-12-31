//! From where and how far each search of a module looks, as far as its code
//! says so. The operands are followed through locals, constants and calls.
//! What differs between two ways through the code, or comes from memory, a
//! setting or the map, stays unknown.

use std::collections::{BTreeMap, BTreeSet};

use wasmparser::{ElementItems, ExternalKind, Operator, Parser, Payload, TypeRef};

/// What a search starts from.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum From {
  /// All of the drawing of what is judged: 0, or 1 for the other end of a link.
  Thing(u8),
  /// A drawn position of it, by its number.
  Place(u8, i64),
}

/// The two operands that the code of a search can give away.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Looks {
  pub from: Option<From>,
  /// In micrometers.
  pub within: Option<f64>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Known {
  No,
  Origin(From),
  Whole(i64),
  Float(f64),
}

struct Function<'a> {
  takes: usize,
  gives: usize,
  body: Option<wasmparser::FunctionBody<'a>>,
  /// Module and name, if it is an import.
  import: Option<(&'a str, &'a str)>,
}

/// Each search by the offset of its call in the module.
pub fn trace(bytes: &[u8]) -> wasmparser::Result<BTreeMap<u64, Looks>> {
  let mut types = Vec::new();
  let mut functions: Vec<Function> = Vec::new();
  let mut own = 0;
  let mut indirect = BTreeSet::new();
  let mut judge = None;
  for part in Parser::new(0).parse_all(bytes) {
    match part? {
      Payload::TypeSection(all) => {
        for one in all.into_iter_err_on_gc_types() {
          let one = one?;
          types.push((one.params().len(), one.results().len()));
        }
      }
      Payload::ImportSection(all) => {
        for one in all.into_imports() {
          let one = one?;
          if let TypeRef::Func(kind) = one.ty {
            let (takes, gives) = types[kind as usize];
            let import = Some((one.module, one.name));
            functions.push(Function {
              takes,
              gives,
              body: None,
              import,
            });
          }
        }
        own = functions.len();
      }
      Payload::FunctionSection(all) => {
        for kind in all {
          let (takes, gives) = types[kind? as usize];
          functions.push(Function {
            takes,
            gives,
            body: None,
            import: None,
          });
        }
      }
      Payload::ExportSection(all) => {
        for one in all {
          let one = one?;
          if one.kind == ExternalKind::Func && one.name == "judge" {
            judge = Some(one.index as usize);
          }
        }
      }
      Payload::ElementSection(all) => {
        for element in all {
          match element?.items {
            ElementItems::Functions(all) => {
              for one in all {
                indirect.insert(one? as usize);
              }
            }
            ElementItems::Expressions(_, all) => {
              for one in all {
                for op in one?.get_operators_reader() {
                  if let Operator::RefFunc { function_index } = op? {
                    indirect.insert(function_index as usize);
                  }
                }
              }
            }
          }
        }
      }
      Payload::CodeSectionEntry(body) => {
        functions[own].body = Some(body);
        own += 1;
      }
      _ => {}
    }
  }
  let mut found = BTreeMap::new();
  // With which operands each function is called, where all calls agree. A
  // function is read again when another call takes something of that away.
  let mut given: BTreeMap<usize, Vec<Known>> = BTreeMap::new();
  let mut todo = Vec::new();
  let mut call = |to: usize, with: Vec<Known>, todo: &mut Vec<usize>| {
    let known = given.entry(to).or_insert_with(|| {
      todo.push(to);
      with.clone()
    });
    for (one, other) in known.iter_mut().zip(with) {
      if *one != other && *one != Known::No {
        *one = Known::No;
        todo.push(to);
      }
    }
    known.clone()
  };
  if let Some(judge) = judge {
    let ends = (0..functions[judge].takes).map(|end| Known::Origin(From::Thing(end as u8)));
    call(judge, ends.collect(), &mut todo);
  }
  while let Some(at) = todo.pop() {
    let Some(body) = &functions[at].body else { continue };
    let with = call(at, vec![], &mut Vec::new());
    let mut calls = Vec::new();
    walk(body, &functions, with, &indirect, &mut calls, &mut found)?;
    for (to, with) in calls {
      call(to, with, &mut todo);
    }
  }
  Ok(found)
}

/// Go through one function from top to bottom.
fn walk(
  body: &wasmparser::FunctionBody<'_>,
  functions: &[Function<'_>],
  mut locals: Vec<Known>,
  indirect: &BTreeSet<usize>,
  calls: &mut Vec<(usize, Vec<Known>)>,
  found: &mut BTreeMap<u64, Looks>,
) -> wasmparser::Result<()> {
  for local in body.get_locals_reader()? {
    locals.extend(std::iter::repeat_n(Known::No, local?.0 as usize));
  }
  let ops = body
    .get_operators_reader()?
    .into_iter_with_offsets()
    .collect::<wasmparser::Result<Vec<_>>>()?;
  let written = written_in_loops(&ops);
  // A missing entry is one that nobody knows, so an empty stack is always safe.
  let mut stack: Vec<Known> = Vec::new();
  let mut blocks: Vec<BTreeSet<usize>> = Vec::new();
  for (at, (op, offset)) in ops.into_iter().enumerate() {
    match op {
      Operator::LocalGet { local_index } => stack.push(locals[local_index as usize]),
      Operator::LocalSet { local_index } | Operator::LocalTee { local_index } => {
        let value = stack.pop().unwrap_or(Known::No);
        if matches!(op, Operator::LocalTee { .. }) {
          stack.push(value);
        }
        locals[local_index as usize] = value;
        if let Some(block) = blocks.last_mut() {
          block.insert(local_index as usize);
        }
      }
      Operator::I32Const { value } => stack.push(Known::Whole(value.into())),
      Operator::I64Const { value } => stack.push(Known::Whole(value)),
      Operator::F64Const { value } => stack.push(Known::Float(f64::from_bits(value.bits()))),
      Operator::F64ConvertI64S => {
        let value = match stack.pop() {
          Some(Known::Whole(whole)) => Known::Float(whole as f64),
          _ => Known::No,
        };
        stack.push(value);
      }
      Operator::GlobalGet { .. } => stack.push(Known::No),
      Operator::Drop => {
        stack.pop();
      }
      Operator::Block { .. } | Operator::If { .. } | Operator::TryTable { .. } => {
        stack.clear();
        blocks.push(BTreeSet::new());
      }
      Operator::Loop { .. } => {
        stack.clear();
        // The second turn begins with what the first one left.
        for &local in &written[&at] {
          locals[local] = Known::No;
        }
        blocks.push(BTreeSet::new());
      }
      // Somebody can come here without having gone through all of the block.
      Operator::Else | Operator::End => {
        stack.clear();
        if let Some(block) = blocks.pop() {
          for &local in &block {
            locals[local] = Known::No;
          }
          if matches!(op, Operator::Else) {
            blocks.push(block);
          } else if let Some(outer) = blocks.last_mut() {
            outer.extend(block);
          }
        }
      }
      Operator::Call { function_index } | Operator::ReturnCall { function_index } => {
        let function = &functions[function_index as usize];
        let mut with = vec![Known::No; function.takes];
        for one in with.iter_mut().rev() {
          *one = stack.pop().unwrap_or(Known::No);
        }
        let mut gives = Known::No;
        match function.import {
          Some(("core", "place_on")) => {
            if let [Known::Origin(From::Thing(end)), Known::Whole(position)] = with[..] {
              gives = Known::Origin(From::Place(end, position));
            }
          }
          Some(("core", word)) if is_search(word) => {
            let from = match with[0] {
              Known::Origin(from) => Some(from),
              _ => None,
            };
            let within = match with[2] {
              Known::Float(within) => Some(within),
              _ => None,
            };
            found.insert(offset, Looks { from, within });
          }
          Some(_) => {}
          None => calls.push((function_index as usize, with)),
        }
        stack.extend(std::iter::repeat_n(gives, function.gives));
      }
      Operator::CallIndirect { .. }
      | Operator::ReturnCallIndirect { .. }
      | Operator::CallRef { .. }
      | Operator::ReturnCallRef { .. } => {
        stack.clear();
        calls.extend(indirect.iter().map(|&to| (to, vec![Known::No; functions[to].takes])));
      }
      // Nothing that a search needs comes from here.
      _ => stack.clear(),
    }
  }
  Ok(())
}

/// For each loop, by its place among the operators, the locals that it sets.
fn written_in_loops(ops: &[(Operator<'_>, u64)]) -> BTreeMap<usize, BTreeSet<usize>> {
  let (mut loops, mut open) = (BTreeMap::new(), Vec::new());
  for (at, (op, _)) in ops.iter().enumerate() {
    match op {
      Operator::Block { .. } | Operator::If { .. } | Operator::TryTable { .. } | Operator::Loop { .. } => {
        open.push((at, BTreeSet::new()));
      }
      Operator::LocalSet { local_index } | Operator::LocalTee { local_index } => {
        if let Some((_, set)) = open.last_mut() {
          set.insert(*local_index as usize);
        }
      }
      Operator::End => {
        if let Some((at, set)) = open.pop() {
          if let Some((_, outer)) = open.last_mut() {
            outer.extend(&set);
          }
          loops.insert(at, set);
        }
      }
      _ => {}
    }
  }
  loops
}

/// Whether a word of the engine is a search.
pub fn is_search(word: &str) -> bool {
  word.starts_with("near_")
}

#[cfg(test)]
mod tests {
  use super::*;

  fn looks(body: &str) -> Vec<Looks> {
    let wasm = wat::parse_str(format!(
      r#"(module
        (import "core" "place_on" (func $place (param i32 i32) (result i32)))
        (import "core" "rule_input" (func $input (param i32) (result f64)))
        (import "core" "near_place" (func $near_place (param i32 i32 f64) (result i32)))
        (import "core" "near_thing" (func $near (param i32 i32 f64) (result i32)))
        (table 1 funcref)
        {body})"#
    ))
    .expect("the module is sound");
    trace(&wasm).expect("it can be read").into_values().collect()
  }

  fn thing(end: u8, within: f64) -> Looks {
    Looks {
      from: Some(From::Thing(end)),
      within: Some(within),
    }
  }

  #[test]
  fn a_search_is_followed_through_locals_and_a_helper() {
    let found = looks(
      r#"(func $look (param $from i32) (param $far f64) (local $kept i32)
          (local.set $kept (local.get $from))
          (drop (call $near (local.get $kept) (i32.const 0) (local.get $far))))
        (func (export "judge") (param i32 i32) (result i32) (local $spot i32)
          (local.set $spot (call $place (local.get 1) (i32.const 0)))
          (call $look (local.get 0) (f64.const 2000000))
          (drop (call $near_place (local.get $spot) (i32.const 0) (f64.convert_i64_s (i64.const 300000))))
          (i32.const 1))"#,
    );
    let place = Looks {
      from: Some(From::Place(1, 0)),
      within: Some(300_000.0),
    };
    assert_eq!(found, [thing(0, 2e6), place]);
  }

  #[test]
  fn two_calls_that_differ_leave_only_what_they_share() {
    let found = looks(
      r#"(func $look (param $from i32) (param $far f64)
          (drop (call $near (local.get $from) (i32.const 0) (local.get $far))))
        (func (export "judge") (param i32 i32) (result i32)
          (call $look (local.get 0) (f64.const 1000))
          (call $look (local.get 0) (f64.const 2000))
          (i32.const 1))"#,
    );
    assert_eq!(
      found,
      [Looks {
        from: Some(From::Thing(0)),
        within: None
      }]
    );
  }

  #[test]
  fn what_a_branch_a_loop_or_a_setting_decides_is_unknown() {
    let near = "(drop (call $near (local.get $from) (i32.const 0) (local.get $far)))";
    let judge = |body: &str| {
      looks(&format!(
        r#"(func (export "judge") (param $from i32) (param $other i32) (result i32) (local $far f64)
          {body} (i32.const 1))"#
      ))
    };
    let unknown = [Looks {
      from: Some(From::Thing(0)),
      within: None,
    }];
    let branch = "(local.set $far (f64.const 1)) (if (local.get $other) (then (local.set $far (f64.const 2))))";
    assert_eq!(judge(&format!("{branch}{near}")), unknown);
    let turns = format!(
      "(local.set $far (f64.const 1)) (loop $on {near} (local.set $far (f64.const 2)) (br_if $on (local.get $other)))"
    );
    assert_eq!(judge(&turns), unknown);
    assert_eq!(
      judge(&format!("(local.set $far (call $input (i32.const 0))) {near}")),
      unknown
    );
    let moved = format!("(local.set $far (f64.const 1)) (local.set $from (i32.load (i32.const 0))) {near}");
    let moved = moved.replace("(i32.load (i32.const 0))", "(i32.add (local.get $from) (i32.const 1))");
    assert_eq!(
      judge(&moved),
      [Looks {
        from: None,
        within: Some(1.0)
      }]
    );
  }

  #[test]
  fn a_function_behind_a_table_gets_nothing_for_certain() {
    let found = looks(
      r#"(type $look (func (param i32)))
        (elem (i32.const 0) $look)
        (func $look (type $look) (param $from i32)
          (drop (call $near (local.get $from) (i32.const 0) (f64.const 5))))
        (func (export "judge") (param i32 i32) (result i32)
          (call $look (local.get 0))
          (call_indirect (type $look) (local.get 0) (i32.const 0))
          (i32.const 1))"#,
    );
    assert_eq!(
      found,
      [Looks {
        from: None,
        within: Some(5.0)
      }]
    );
  }
}
