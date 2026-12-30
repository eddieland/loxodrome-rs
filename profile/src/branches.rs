//! Exact edge probes in a second copy of a module. This copy never decides
//! a verdict or spends any of the real run's fuel.

use std::collections::HashSet;

use loxodrome_engine::session;
use loxodrome_host::{Host, Measures, Rule, open_map};
use serde_json::{Value, json};
use wasm_encoder::{
  CodeSection, ConstExpr, Encode, ExportKind, GlobalType, Instruction as Op, Module, RawSection, SectionId, ValType,
};
use wasmparser::{Operator, Parser, Payload, TypeRef};

use crate::lines::Lines;

/// One probe per compiled conditional, including more than one per line.
pub struct Branches {
  rule: Rule,
  layout: String,
  sites: Vec<(String, i32)>,
  incomplete: usize,
  /// True when the module signals a test for known data, including an
  /// optional height probe. This is static evidence, independent of coverage.
  pub asks_known: bool,
}

/// Run the examples on a separate instrumented copy. The copy cannot
/// change the real run's verdicts or fuel. An interruption increments
/// `incomplete` in the report. See [`Branches::report`] for the counts.
///
/// # Errors
/// The copy cannot be instrumented or loaded.
pub fn examples(host: &Host, layout: &str, module: &[u8], measures: &[Measures], times: u32) -> Result<Value, String> {
  let mut branches = Branches::load(host, layout, module, measures, "", times)?;
  let sites = &mut branches.sites;
  if !sites.is_empty() && branches.rule.probe_examples(|rule| record(rule, sites)).is_err() {
    branches.incomplete += 1;
  }
  Ok(branches.report())
}

fn record(rule: &mut Rule, sites: &mut [(String, i32)]) {
  for (i, (_, bits)) in sites.iter_mut().enumerate() {
    *bits |= rule.probe(&format!("lox.edge.{i}")).unwrap_or(0);
  }
}

impl Branches {
  /// Supply layout JSON, a rule, its measurement modules and a positive
  /// budget multiplier. If the rule names no source files, use `file` as
  /// the fallback source path. With line information, count only branches
  /// that map to the author's files. Otherwise use module byte offsets.
  ///
  /// # Errors
  /// Reports incompatible modules and unreadable instrumentation.
  pub fn new(layout: &str, module: &[u8], measures: &[Vec<u8>], file: &str, times: u32) -> Result<Self, String> {
    let host = Host::new()?;
    let measures = measures
      .iter()
      .map(|m| Measures::new(&host, layout, m))
      .collect::<Result<Vec<_>, _>>()?;
    Self::load(&host, layout, module, &measures, file, times)
  }

  fn load(
    host: &Host,
    layout: &str,
    module: &[u8],
    measures: &[Measures],
    file: &str,
    times: u32,
  ) -> Result<Self, String> {
    // DWARF lists the innermost frame first. Keep imported helpers so
    // that an inlined branch retains its own line instead of the call.
    let section: Value = serde_json::from_str(&loxodrome_host::says(module)?).map_err(|e| e.to_string())?;
    let mut files: Vec<_> = section["files"]
      .as_array()
      .into_iter()
      .flatten()
      .filter_map(|f| f.as_str().map(str::to_owned))
      .collect();
    if files.is_empty() && !file.is_empty() {
      files.push(file.to_owned());
    }
    let lines = Lines::new(module, files)?;
    let (copy, sites, asks_known) = instrument(module, &lines).map_err(|e| e.to_string())?;
    let mut rule = Rule::new(host, layout, &copy, measures)?;
    rule.allow(times);
    Ok(Self {
      rule,
      layout: layout.to_owned(),
      sites: sites.into_iter().map(|s| (s, 0)).collect(),
      incomplete: 0,
      asks_known,
    })
  }

  /// Judge one JSON map with the instrumented copy. Accumulate successful
  /// observations across calls. An unreadable map or failed rule increments
  /// `incomplete`. With no sites this returns without opening the map.
  pub fn observe(&mut self, data: &str) {
    if self.sites.is_empty() {
      return;
    }
    let previous = session::selected();
    let Ok(map) = open_map(&self.layout, data) else {
      self.incomplete += 1;
      return;
    };
    if self.rule.all().is_err() {
      self.incomplete += 1;
    } else {
      record(&mut self.rule, &mut self.sites);
    }
    session::drop_map(map);
    session::select(previous);
  }

  /// Each conditional contributes two sides, taken and fallthrough.
  /// Returns `total`, unseen sides in `missing` and a count of interrupted
  /// runs in `incomplete`. Reading the report keeps the accumulated counts.
  pub fn report(&self) -> Value {
    // In a short listing, show different lines before further compiler
    // checks at the same call. JSON still includes every missed side.
    let mut shown = HashSet::new();
    let mut missing = Vec::new();
    let mut rest = Vec::new();
    for (site, bits) in &self.sites {
      let place = site.rsplit_once(" +").map_or(site.as_str(), |(place, _)| place);
      for (flag, side) in [(1, "taken"), (2, "fallthrough")] {
        if bits & flag == 0 {
          let list = if shown.insert(place) { &mut missing } else { &mut rest };
          list.push(format!("{site} {side}"));
        }
      }
    }
    missing.extend(rest);
    json!({"total":2*self.sites.len(),"missing":missing,"incomplete":self.incomplete})
  }
}

// Add globals at the end. No existing index changes, including those used
// by indirect calls, data and the module's own mutable state.
fn instrument(bytes: &[u8], lines: &Lines) -> wasmparser::Result<(Vec<u8>, Vec<String>, bool)> {
  let mut code = CodeSection::new();
  let mut sites = Vec::new();
  let mut temp = 0;
  let mut functions = 0;
  let mut vertex_height = None;
  let mut asks_known = false;
  let parse = || Parser::new(0).parse_all(bytes);
  for part in parse() {
    match part? {
      Payload::CustomSection(section) if section.name() == "lox.asks_known" => asks_known = true,
      Payload::ImportSection(imports) => {
        for import in imports.into_imports() {
          let import = import?;
          temp += u32::from(matches!(import.ty, TypeRef::Global(_)));
          if matches!(import.ty, TypeRef::Func(_)) {
            if import.module == "core" {
              match import.name {
                "knows_height" | "drawing_state" => asks_known = true,
                "vertex_height" => vertex_height = Some(functions),
                _ => {}
              }
            }
            functions += 1;
          }
        }
      }
      Payload::GlobalSection(globals) => temp += globals.count(),
      Payload::CodeSectionEntry(body) => {
        let mut start = body.range().start as usize;
        let mut made = Vec::new();
        let mut reader = body.get_operators_reader()?;
        let mut optional = false;
        while !reader.eof() {
          let (op, offset) = reader.read_with_offset()?;
          // Rust has no compiler marker. Its Option-returning height
          // accessor passes 2, a required survey passes 1.
          if optional && matches!(op, Operator::Call { function_index } if Some(function_index) == vertex_height) {
            asks_known = true;
          }
          optional = matches!(op, Operator::I32Const { value: 2 });
          if !matches!(op, Operator::If { .. } | Operator::BrIf { .. }) {
            continue;
          }
          let at = offset as usize;
          let mut site = format!("+{offset}");
          if lines.are_there() {
            let Some(frame) = lines.at(at).into_iter().find(|f| !f.file.is_empty()) else {
              continue;
            };
            site = format!("{}:{} {site}", frame.file, frame.line);
          }
          let slot = temp + 1 + sites.len() as u32;
          sites.push(site);
          made.extend_from_slice(&bytes[start..at]);
          start = at;
          // Save the condition, OR in 1 for true or 2 for false, restore.
          for op in [
            Op::GlobalSet(temp),
            Op::GlobalGet(slot),
            Op::I32Const(1),
            Op::GlobalGet(temp),
            Op::I32Eqz,
            Op::I32Shl,
            Op::I32Or,
            Op::GlobalSet(slot),
            Op::GlobalGet(temp),
          ] {
            op.encode(&mut made);
          }
        }
        made.extend_from_slice(&bytes[start..body.range().end as usize]);
        code.raw(&made);
      }
      _ => {}
    }
  }
  if sites.is_empty() {
    return Ok((bytes.to_vec(), sites, asks_known));
  }
  let mut out = Module::new();
  let add = sites.len() as u32;
  let mut made_globals = false;
  for part in parse() {
    let part = part?;
    let Some((id, range)) = part.as_section() else {
      continue;
    };
    let end = range.end as usize;
    let mut raw = Vec::new();
    match part {
      Payload::CodeSectionStart { .. } => {
        out.section(&code);
        continue;
      }
      Payload::GlobalSection(g) => {
        raw = globals(g.count(), &bytes[g.original_position() as usize..end], add);
        made_globals = true;
      }
      Payload::ExportSection(e) => {
        if !made_globals {
          out.section(&RawSection {
            id: SectionId::Global as u8,
            data: &globals(0, &[], add),
          });
        }
        (e.count() + add).encode(&mut raw);
        raw.extend_from_slice(&bytes[e.original_position() as usize..end]);
        for i in 0..add {
          format!("lox.edge.{i}").encode(&mut raw);
          ExportKind::Global.encode(&mut raw);
          (temp + 1 + i).encode(&mut raw);
        }
      }
      _ => raw.extend_from_slice(&bytes[range.start as usize..end]),
    }
    out.section(&RawSection { id, data: &raw });
  }
  Ok((out.finish(), sites, asks_known))
}

fn globals(count: u32, previous: &[u8], add: u32) -> Vec<u8> {
  let mut raw = Vec::new();
  (count + 1 + add).encode(&mut raw);
  raw.extend_from_slice(previous);
  for _ in 0..=add {
    GlobalType {
      val_type: ValType::I32,
      mutable: true,
      shared: false,
    }
    .encode(&mut raw);
    ConstExpr::i32_const(0).encode(&mut raw);
  }
  raw
}

#[cfg(test)]
mod tests {
  use wasmtime::{Engine, Instance, Module, Store};

  use super::{Lines, instrument};

  #[test]
  fn only_optional_heights_can_be_queried_for_absence() {
    for survey in [1, 2] {
      let bytes = wat::parse_str(format!(
        r#"(module
            (import "core" "vertex_height" (func $height (param i32 i32) (result f64)))
            (func (param i32) local.get 0 i32.const {survey} call $height drop))"#,
      ))
      .unwrap();
      let (_, _, asks_known) = instrument(&bytes, &Lines::new(&bytes, vec![]).unwrap()).unwrap();
      assert_eq!(asks_known, survey == 2);
    }
  }

  #[test]
  fn a_rule_can_have_no_globals_of_its_own() {
    let bytes = wat::parse_str(r#"(module (func (export "ask") (param i32) local.get 0 if nop end))"#).unwrap();
    let (copy, sites, _) = instrument(&bytes, &Lines::new(&bytes, vec![]).unwrap()).unwrap();
    assert_eq!(sites.len(), 1);
    Module::validate(&Engine::default(), &copy).unwrap();
  }

  #[test]
  fn probes_observe_both_sides_and_leave_the_condition_unchanged() {
    let bytes = wat::parse_str(
      r#"(module
          (global (mut i32) (i32.const 17))
          (func (export "ask") (param i32) (result i32)
            local.get 0
            if
              local.get 0
              br_if 0
            end
            global.get 0))"#,
    )
    .unwrap();
    let lines = Lines::new(&bytes, vec![]).unwrap();
    let (copy, sites, _) = instrument(&bytes, &lines).unwrap();
    assert_eq!(sites.len(), 2);
    let engine = Engine::default();
    let module = Module::new(&engine, copy).unwrap();
    let mut store = Store::new(&engine, ());
    let instance = Instance::new(&mut store, &module, &[]).unwrap();
    let ask = instance.get_typed_func::<i32, i32>(&mut store, "ask").unwrap();
    for value in [0, -12] {
      assert_eq!(ask.call(&mut store, value).unwrap(), 17);
    }
    for (name, bits) in [("lox.edge.0", 3), ("lox.edge.1", 1)] {
      let probe = instance.get_global(&mut store, name).unwrap();
      assert_eq!(probe.get(&mut store).i32(), Some(bits));
    }
  }
}
