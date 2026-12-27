//! Offline facts for schema-change. Keep the declaration checked by the host
//! intact.

use std::collections::BTreeSet;

use loxodrome_digest::module::section;
use loxodrome_engine::judge;
use serde_json::{Value, json};
use wasmparser::{ElementItems, ExternalKind, Operator, Parser, Payload, TypeRef};

/// Check a declaration against its original layout and describe its reads.
/// Only the comparison sees the additional facts.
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
  let mut reads = Reads::default();
  if facts["files"][0].as_str().is_some_and(|f| f.ends_with(".rs")) {
    // Rust's properties and texts are the entire layout in slot order.
    facts["properties"] = json!([]);
    facts["texts"] = json!([]);
    reads
      .follow(module, |name| name == "judge")
      .map_err(|e| e.to_string())?;
  }
  for bytes in measures {
    let (edition, names) = loxodrome_host::Measures::said_in(bytes);
    let used = |name: &str| facts["measures"][name] == edition;
    if names.iter().any(|name| used(name)) {
      reads.follow(bytes, used).map_err(|e| e.to_string())?;
    }
  }
  facts["slots"] = json!(reads.slots);
  facts["search"] = json!(reads.search);
  facts["uncertain"] = json!(reads.uncertain);
  Ok(facts.to_string())
}

#[derive(Default)]
struct Reads {
  slots: BTreeSet<i32>,
  search: BTreeSet<i64>,
  uncertain: BTreeSet<String>,
}

impl Reads {
  // Only follow calls from the named exports. A single measurement module
  // can contain many unrelated functions. No examples have to hit a branch.
  fn follow(&mut self, bytes: &[u8], used: impl Fn(&str) -> bool) -> wasmparser::Result<()> {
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
              imports.push(if one.module == "core" { one.name } else { "" });
            }
          }
        }
        Payload::ExportSection(all) => {
          for one in all {
            let one = one?;
            if one.kind == ExternalKind::Func && used(one.name) {
              todo.push(one.index as usize);
            }
          }
        }
        Payload::ElementSection(all) => {
          for element in all {
            match element?.items {
              ElementItems::Functions(functions) => {
                for index in functions {
                  indirect.push(index? as usize);
                }
              }
              ElementItems::Expressions(_, expressions) => {
                for expression in expressions {
                  for op in expression?.get_operators_reader() {
                    if let Operator::RefFunc { function_index } = op? {
                      indirect.push(function_index as usize);
                    }
                  }
                }
              }
            }
          }
        }
        Payload::CodeSectionEntry(body) => bodies.push(Some(body)),
        _ => {}
      }
    }
    let mut near = false;
    let mut list = BTreeSet::new();
    while let Some(index) = todo.pop() {
      if let Some(&word) = imports.get(index) {
        // A table can contain an imported word. Its operands are unknown.
        match word {
          "near_thing" | "near_place" | "near_place_if_covered" | "near_thing_if_covered" => {
            self.uncertain.insert("near".into());
          }
          "number_of" | "text_of" | "written" | "link_count" | "links_to" | "geometry_of" | "link_at" => {
            self.uncertain.insert(word.into());
          }
          _ => {}
        }
        continue;
      }
      let Some(body) = index
        .checked_sub(imports.len())
        .and_then(|i| bodies.get_mut(i))
        .and_then(Option::take)
      else {
        continue;
      };
      let (mut before, mut last) = (Operator::Nop, Operator::Nop);
      for op in body.get_operators_reader()? {
        let op = op?;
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
          if let Some(&word) = imports.get(index) {
            // Only an immediate at the exact argument position proves a slot.
            let slot = match word {
              "number_of" | "text_of" | "written" | "link_count" => Some(&last),
              "links_to" | "geometry_of" | "link_at"
                if matches!(last, Operator::I32Const { .. } | Operator::LocalGet { .. }) =>
              {
                Some(&before)
              }
              "links_to" | "geometry_of" | "link_at" => Some(&Operator::Nop),
              "near_thing" | "near_place" | "near_place_if_covered" | "near_thing_if_covered" => {
                near = true;
                None
              }
              // near::<T> passes T::KINDS as a list of widened integers.
              // Other lists can only widen our estimate of its targets.
              "list_add" => {
                list.insert(match (&before, &last) {
                  (Operator::I64Const { value }, Operator::Call { .. }) => *value,
                  _ => -1,
                });
                None
              }
              _ => None,
            };
            match slot {
              Some(Operator::I32Const { value }) => {
                self.slots.insert(*value);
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
          } else {
            todo.push(index);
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
    reads.follow(&wasm, |name| name == "measure").unwrap();
    assert_eq!(reads.slots, BTreeSet::from([4, 8, 12]));
    assert!(reads.uncertain.is_empty());
  }
}
