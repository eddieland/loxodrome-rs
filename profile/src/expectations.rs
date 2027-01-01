//! Offline facts for schema-change and find. Keep the declaration checked by
//! the host intact.

use std::collections::BTreeSet;

use loxodrome_digest::module::section;
use loxodrome_engine::judge;
use serde_json::{Value, json};
use wasmparser::{ElementItems, ExternalKind, Operator, Parser, Payload, TypeRef};

use crate::lines::Lines;

/// Return JSON for offline analysis. Include the rule's measurement
/// modules to follow indirect reads. For Rust, the declaration's property
/// and text lists span the layout. The analysis rebuilds the reads from
/// the code instead of counting every declaration as used.
///
/// # Errors
/// Refuses a mismatched build or unreadable module.
pub fn read(layout: &str, module: &[u8], measures: &[Vec<u8>]) -> Result<String, String> {
  let text = loxodrome_host::says(module)?;
  let rule = judge::open_rule(layout, &text, "", "")?;
  let checked = judge::rule_facts(rule);
  judge::drop_rule(rule);
  checked?;
  let mut facts: Value = serde_json::from_str(&text).map_err(|e| e.to_string())?;
  if let Some(bytes) = section(module, "lox.units") {
    let units: Vec<(String, String)> = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
    facts["units"] = json!(units);
  } else if let Some(bytes) = section(module, "lox.literals") {
    // Older compilers recorded the units of literals, but not conversions
    // on a variable. Plain numbers and shares have no unit.
    let sites: Vec<Value> = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
    facts["units"] = sites
      .iter()
      .filter(|s| s["unit"].as_str().is_some_and(|u| !u.is_empty()))
      .map(|s| json!([s["of"], s["unit"]]))
      .collect();
  }
  if let Some(bytes) = section(module, "lox.reports") {
    let targets: Vec<(String, String)> = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
    facts["reports"] = json!(targets);
  }
  if section(module, "lox.reachable").is_some() {
    facts["reachable"] = json!(true);
  }
  if section(module, "lox.in_order").is_some() {
    facts["in_order"] = json!(true);
  }
  if let Some(bytes) = section(module, "lox.calls")
    && let Ok(calls) = serde_json::from_slice::<Vec<String>>(bytes)
  {
    facts["calls"] = json!(calls);
  }
  // Older modules only mark the presence of a test, with an empty section.
  if let Some(bytes) = section(module, "lox.asks_known")
    && let Ok(properties) = serde_json::from_slice::<Vec<usize>>(bytes)
  {
    facts["known_properties"] = json!(properties);
  }
  let mut reads = Reads::default();
  let file = facts["files"][0].as_str().unwrap_or_default();
  let symbolic = file.ends_with(".py") || file.ends_with(".ts");
  if file.ends_with(".rs") {
    // Rust's properties and texts are the entire layout in slot order.
    facts["properties"] = json!([]);
    facts["texts"] = json!([]);
  }
  let files = facts["files"]
    .as_array()
    .into_iter()
    .flatten()
    .filter_map(Value::as_str)
    .map(str::to_owned);
  let lines = Lines::new(module, files.collect())?;
  reads
    .follow(module, "judge", symbolic, Some(&lines))
    .map_err(|e| e.to_string())?;
  let mut missing: BTreeSet<_> = facts["measures"]
    .as_object()
    .into_iter()
    .flat_map(|m| m.keys())
    .collect();
  for bytes in measures {
    let (edition, names) = loxodrome_host::Measures::said_in(bytes);
    for name in names {
      if facts["measures"][&name] == edition && missing.remove(&name) {
        reads.follow(bytes, &name, false, None).map_err(|e| e.to_string())?;
      }
    }
  }
  if let Some(name) = missing.first() {
    return Err(format!(
      "missing or different measurement module for {name}. Supply the same build"
    ));
  }
  facts["sites"] = Value::Array(reads.sites);
  facts["slots"] = json!(reads.slots);
  facts["search"] = json!(reads.search);
  facts["uncertain"] = json!(reads.uncertain);
  Ok(facts.to_string())
}

#[derive(Default)]
struct Reads {
  sites: Vec<Value>,
  slots: BTreeSet<i32>,
  search: BTreeSet<i64>,
  uncertain: BTreeSet<String>,
}

impl Reads {
  // Only follow calls from the named exports. A single measurement module
  // can contain many unrelated functions. No examples have to hit a branch.
  fn follow(&mut self, bytes: &[u8], export: &str, symbolic: bool, lines: Option<&Lines>) -> wasmparser::Result<()> {
    let mut globals = Vec::new();
    let mut imports = Vec::new();
    let mut bodies = Vec::new();
    let mut todo = Vec::new();
    let mut indirect = Vec::new();
    for part in Parser::new(0).parse_all(bytes) {
      match part? {
        Payload::ImportSection(all) => {
          for one in all.into_imports() {
            let one = one?;
            if matches!(one.ty, TypeRef::Func(_)) {
              imports.push((one.module, one.name));
            } else if matches!(one.ty, TypeRef::Global(_)) {
              globals.push((one.module, one.name.parse::<usize>().ok()));
            }
          }
        }
        Payload::ExportSection(all) => {
          for one in all {
            let one = one?;
            if one.kind == ExternalKind::Func && one.name == export {
              todo.push((one.index as usize, false));
            }
          }
        }
        Payload::ElementSection(all) => {
          for element in all {
            match element?.items {
              ElementItems::Functions(functions) => {
                for index in functions {
                  indirect.push((index? as usize, true));
                }
              }
              ElementItems::Expressions(_, expressions) => {
                for expression in expressions {
                  for op in expression?.get_operators_reader() {
                    if let Operator::RefFunc { function_index } = op? {
                      indirect.push((function_index as usize, true));
                    }
                  }
                }
              }
            }
          }
        }
        Payload::CodeSectionEntry(body) => bodies.push(body),
        _ => {}
      }
    }
    let mut near = false;
    let mut list = BTreeSet::new();
    let mut visited = BTreeSet::new();
    while let Some((index, guarded)) = todo.pop() {
      if !visited.insert((index, guarded)) {
        continue;
      }
      if let Some(&(_, word)) = imports.get(index) {
        self.sites.push(json!({"word":word, "via":export, "when":"possible"}));
        // A table can contain an imported word. Its operands are unknown.
        match word {
          "near_thing"
          | "near_pair"
          | "near_place"
          | "near_place_drawn"
          | "near_place_if_covered"
          | "near_thing_drawn"
          | "near_thing_if_covered" => {
            self.uncertain.insert("near".into());
          }
          "number_of" | "text_of" | "drawing_state" | "written" | "incoming" | "link_count" | "links_to"
          | "geometry_of" | "link_at" => {
            self.uncertain.insert(word.into());
          }
          _ => {}
        }
        continue;
      }
      let Some(body) = index.checked_sub(imports.len()).and_then(|i| bodies.get(i)) else {
        continue;
      };
      let (mut before, mut last) = (Operator::Nop, Operator::Nop);
      let mut branch = Branch::new(guarded);
      let mut mask = None;
      for (i, op) in body.get_operators_reader()?.into_iter_with_offsets().enumerate() {
        let (op, offset) = op?;
        branch.visit(&op, symbolic && i == 2);
        let mut site = |mut item: Value| {
          item["when"] = branch.when().into();
          item["via"] = export.into();
          if let Some(lines) = lines.filter(|l| l.are_there())
            && let Some(frame) = lines.at(offset as usize).into_iter().find(|f| !f.file.is_empty())
          {
            item["file"] = frame.file.into();
            item["line"] = frame.line.into();
          }
          self.sites.push(item);
        };
        if let Operator::GlobalGet { global_index } = op {
          match globals.get(global_index as usize) {
            Some(("property", Some(n))) => site(json!({"property":n})),
            Some(("kind", Some(n))) => mask = Some(*n),
            _ => {}
          }
        }

        // A Rust helper can be called through a table instead of by index.
        // Visit its possible targets once when it is used.
        if matches!(
          op,
          Operator::CallIndirect { .. }
            | Operator::ReturnCallIndirect { .. }
            | Operator::CallRef { .. }
            | Operator::ReturnCallRef { .. }
        ) {
          todo.append(&mut indirect);
        }
        if let Operator::Call { function_index } | Operator::ReturnCall { function_index } = op {
          let index = function_index as usize;
          if let Some(&(from, word)) = imports.get(index) {
            if from == "measure" {
              site(json!({"measure":word}));
            } else if from == "core" {
              if matches!(
                word,
                "near_thing"
                  | "near_pair"
                  | "near_place"
                  | "near_place_drawn"
                  | "near_place_if_covered"
                  | "near_thing_drawn"
                  | "near_thing_if_covered"
              ) {
                // The shared compiler builds a list from the last imported kind
                // mask immediately before calling near. Rust uses literal
                // slots.
                site(json!({"word":word,"target":mask.take()}));
              } else {
                site(json!({"word":word}));
              }
            }
            // The shared compiler passes property globals to generic helpers.
            // Only Rust embeds raw schema slots at the actual core call.
            if !symbolic && from == "core" {
              // Only an immediate at the exact argument position proves a slot.
              let slot = match word {
                "number_of" | "text_of" | "drawing_state" | "written" | "incoming" | "link_count" => Some(&last),
                "links_to" | "geometry_of" | "link_at"
                  if matches!(last, Operator::I32Const { .. } | Operator::LocalGet { .. }) =>
                {
                  Some(&before)
                }
                "links_to" | "geometry_of" | "link_at" => Some(&Operator::Nop),
                "near_thing"
                | "near_pair"
                | "near_place"
                | "near_place_drawn"
                | "near_place_if_covered"
                | "near_thing_drawn"
                | "near_thing_if_covered" => {
                  near = true;
                  None
                }
                // near::<T> passes T::KINDS as a list of widened integers.
                // Other lists can only widen our estimate of its targets.
                "list_add" => {
                  list.insert(match (&before, &last) {
                    (Operator::I64Const { value }, Operator::Call { .. }) => *value,
                    // The same with the conversion already done.
                    (_, Operator::F64Const { value }) if f64::from(*value).fract() == 0.0 => f64::from(*value) as i64,
                    _ => -1,
                  });
                  None
                }
                _ => None,
              };
              match slot {
                Some(Operator::I32Const { value: -1 }) if word == "drawing_state" => {
                  self.uncertain.insert(word.into());
                }
                Some(Operator::I32Const { value }) => {
                  self.slots.insert(*value);
                  site(json!({"slot":value}));
                }
                Some(_) => {
                  // A non-inlined drawing accessor still gives the survey type.
                  let what = match (word, &last) {
                    ("geometry_of", Operator::I32Const { value }) => {
                      ["line", "line_z", "line_maybe_z", "point", "polygon"]
                        .get(*value as usize)
                        .copied()
                        .unwrap_or(word)
                    }
                    _ => word,
                  };
                  self.uncertain.insert(what.to_owned());
                }
                None => {}
              }
            }
          } else {
            todo.push((index, branch.when() != "always"));
          }
        }
        (before, last) = (last, op);
      }
    }
    if near {
      if list.is_empty() || list.contains(&-1) {
        self.uncertain.insert("near".to_owned());
      } else {
        self.search.extend(list);
      }
    }
    Ok(())
  }
}

// Only a straight-line prefix earns "always". After a potential early
// exit, a later site is conditional even if it is outside the block.
struct Branch {
  conditional: bool,
  blocks: Vec<bool>,
  budget: bool,
}

impl Branch {
  fn new(conditional: bool) -> Self {
    Self {
      conditional,
      blocks: Vec::new(),
      budget: false,
    }
  }

  fn when(&self) -> &'static str {
    if self.conditional || self.blocks.contains(&true) {
      "branch"
    } else {
      "always"
    }
  }

  fn visit(&mut self, op: &Operator<'_>, prologue: bool) {
    match op {
      // The first instructions in a shared-compiler function debit
      // fuel. A stopped rule has no judgement.
      Operator::I64LtS if prologue => self.budget = true,
      Operator::If { .. } => self.blocks.push(true),
      Operator::Block { .. } | Operator::Loop { .. } => self.blocks.push(false),
      Operator::End => {
        self.blocks.pop();
        if self.blocks.is_empty() {
          self.budget = false;
        }
      }
      Operator::Return if self.budget => {}
      Operator::Return
      | Operator::Br { .. }
      | Operator::BrIf { .. }
      | Operator::BrTable { .. }
      | Operator::Unreachable
      | Operator::ReturnCall { .. }
      | Operator::ReturnCallIndirect { .. } => self.conditional = true,
      _ => {}
    }
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn follows_a_measurement_through_a_function_table() {
    let wasm = wat::parse_str(
      r#"(module
        (type $ask (func (param i32) (result f64)))
        (import "core" "link_at" (func $link (param i32 i32 i32) (result i32)))
        (import "core" "number_of" (func $number (param i32 i32) (result f64)))
        (table 1 funcref)
        (elem (i32.const 0) $helper)
        (func $helper (type $ask) (param i32) (result f64)
          local.get 0 i32.const 4 i32.const 0 call $link
          i32.const 8 i32.const 0 call $link
          i32.const 12 call $number)
        (func (export "other") (type $ask) (param i32) (result f64)
          local.get 0 i32.const 16 call $number)
        (func (export "measure") (type $ask) (param i32) (result f64)
          local.get 0 i32.const 0 call_indirect (type $ask)))"#,
    )
    .unwrap();
    let mut reads = Reads::default();
    reads.follow(&wasm, "measure", false, None).unwrap();
    assert_eq!(reads.slots, BTreeSet::from([4, 8, 12]));
    assert!(reads.uncertain.is_empty());
  }

  #[test]
  fn distinguishes_an_unconditional_helper_from_a_branch() {
    let wasm = wat::parse_str(
      r#"(module
      (import "property" "0" (global $a i32))
      (import "property" "1" (global $b i32))
      (func $first global.get $a drop)
      (func $sometimes global.get $b drop)
      (func (export "judge") (param i32)
        call $first local.get 0 if call $sometimes end))"#,
    )
    .unwrap();
    let mut reads = Reads::default();
    reads.follow(&wasm, "judge", true, None).unwrap();
    for (number, when) in [(0, "always"), (1, "branch")] {
      assert!(
        reads
          .sites
          .contains(&json!({"property":number,"via":"judge","when":when}))
      );
    }
  }

  #[test]
  fn finds_a_target_with_or_without_a_call_that_widens_it() {
    let wasm = wat::parse_str(
      r#"(module
      (import "core" "list_add" (func $add (param i32 f64)))
      (import "core" "near_place" (func $near (param i32 i32 f64)))
      (func $wide (param i64) (result f64) local.get 0 f64.convert_i64_s)
      (func (export "judge") (param i32)
        i32.const 4 i64.const 2 call $wide call $add
        i32.const 4 f64.const 3 call $add
        i32.const 0 i32.const 4 f64.const 50 call $near))"#,
    )
    .unwrap();
    let mut reads = Reads::default();
    reads.follow(&wasm, "judge", false, None).unwrap();
    assert_eq!(reads.search, BTreeSet::from([2, 3]));
    assert!(reads.uncertain.is_empty());
  }

  #[test]
  fn computed_target_does_not_become_an_empty_search() {
    let wasm = wat::parse_str(
      r#"(module
      (import "core" "list_add" (func $add (param i32 f64)))
      (import "core" "near_place" (func $near (param i32 i32 f64)))
      (func (export "judge") (param i32)
        i32.const 4 local.get 0 f64.convert_i32_u call $add
        i32.const 0 i32.const 4 f64.const 50 call $near))"#,
    )
    .unwrap();
    let mut reads = Reads::default();
    reads.follow(&wasm, "judge", false, None).unwrap();
    assert!(reads.uncertain.contains("near"));
  }
}
