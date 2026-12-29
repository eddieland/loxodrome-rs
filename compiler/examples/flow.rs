//! Module-only experiment for docs/lint.md. Run on trusted compiler outputs.
//! Track the value stack and locals in instruction order. No fixed point at
//! loops, path joins, memory model, or general interprocedural summaries.
use std::collections::{BTreeSet, HashMap};
use std::{env, fs};

use serde_json::Value;
use wasmparser::{Operator as Op, Parser, Payload, TypeRef, Validator};

#[derive(Clone, Copy, Debug, Default)]
enum Fact {
  #[default]
  Other,
  Number(f64),
  Pin,
  Length(u64),
  Rounded,
  Test(&'static str),
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
  for file in env::args().skip(1) {
    let bytes = fs::read(&file)?;
    let mut words = Vec::new();
    let mut results = BTreeSet::new();
    let mut section = Value::Null;
    let mut calls = HashMap::<&str, usize>::new();
    let mut in_loop = false;
    let mut whole = BTreeSet::new();
    let mut radii = Vec::new();
    for item in Parser::new(0).parse_all(&bytes) {
      match item? {
        Payload::CustomSection(s) if s.name() == "rule" => {
          section = serde_json::from_slice::<Value>(s.data())?;
        }
        Payload::ImportSection(imports) => {
          for import in imports.into_imports() {
            let import = import?;
            if matches!(import.ty, TypeRef::Func(_)) {
              words.push(if import.module == "core" { import.name } else { "" });
            }
          }
        }
        Payload::CodeSectionEntry(body) => {
          // The shared compiler lowers .rounded through a small helper.
          let ops = body
            .get_operators_reader()?
            .into_iter()
            .collect::<Result<Vec<_>, _>>()?;
          if ops.len() < 30
            && ops.iter().any(|op| matches!(op, Op::F64Copysign))
            && ops.iter().any(|op| matches!(op, Op::F64Trunc))
          {
            whole.insert(words.len() as u32);
          }
          words.push("");
        }
        _ => {}
      }
    }
    let mut validator = Validator::new();
    for item in Parser::new(0).parse_all(&bytes) {
      let item = item?;
      let Payload::CodeSectionEntry(body) = item else {
        validator.payload(&item)?;
        continue;
      };
      let mut check = validator.code_section_entry(&body)?.into_validator(Default::default());
      check.read_locals(&mut body.get_binary_reader())?;
      let mut locals = HashMap::new();
      let mut stack = Vec::new();
      let mut loops = Vec::new();
      for op in body.get_operators_reader()?.into_iter_with_offsets() {
        use Fact::*;
        let (op, at) = op?;
        let (take, give) = op.operator_arity(&check).ok_or("unknown arity")?;
        check.op(at, &op)?;
        match op {
          Op::Block { .. } | Op::If { .. } => loops.push(false),
          Op::Loop { .. } => loops.push(true),
          Op::End => {
            loops.pop();
          }
          Op::Call { function_index } => {
            let word = words[function_index as usize];
            *calls.entry(word).or_default() += 1;
            in_loop |= word == "line_length" && loops.contains(&true);
          }
          _ => {}
        }
        let args = stack.split_off(stack.len().saturating_sub(take as usize));
        let last = args.last().copied().unwrap_or_default();
        let value = match op {
          Op::LocalSet { local_index } | Op::LocalTee { local_index } => {
            locals.insert(local_index, last);
            last
          }
          Op::LocalGet { local_index } => locals.get(&local_index).copied().unwrap_or_default(),
          Op::F64Const { value } => Number(f64::from_bits(value.bits())),
          Op::I64Const { value } => Number(value as f64),
          Op::F64ConvertI64S | Op::I64TruncF64S | Op::F64Abs | Op::I32Eqz => last,
          Op::Call { function_index } if whole.contains(&function_index) => match last {
            Length(_) => Rounded,
            Number(n) => Number(n.round()),
            _ => Other,
          },
          Op::Call { function_index } => match words[function_index as usize] {
            "line_nearest" | "border_nearest" => Pin,
            "place_distance" | "distance_to_thing" | "thing_distance" => {
              if args.iter().any(|v| matches!(v, Pin)) {
                results.insert("pin");
              }
              Length(at)
            }
            "line_length" | "geometry_length" | "geometry_height" | "vertex_height" | "left_of" => Length(at),
            "precedes" => Test("id"),
            "near_thing" | "near_place" => {
              if let Number(n) = last {
                radii.push(n);
              }
              Other
            }
            _ => Other,
          },
          Op::F64Mul | Op::F64Div | Op::I64Mul => match args.as_slice() {
            [Number(a), Number(b)] => Number(if matches!(op, Op::F64Div) { a / b } else { a * b }),
            [v, Number(_)] => *v,
            _ => Other,
          },
          Op::F64Eq | Op::F64Ne | Op::F64Lt | Op::F64Gt | Op::F64Le | Op::F64Ge => match args.as_slice() {
            [Length(a), Length(b)] if a != b && matches!(op, Op::F64Eq | Op::F64Ne) => Test("equal"),
            [Rounded, _] | [_, Rounded] => Test("rounded"),
            [Length(_), Number(n)] | [Number(n), Length(_)] if *n > 0. && n.is_finite() => Test("literal"),
            _ => Other,
          },
          Op::If { .. } | Op::BrIf { .. } | Op::Select => {
            if let Test(kind) = last {
              results.insert(kind);
            }
            Other
          }
          _ => Other,
        };
        stack.extend(std::iter::repeat_n(value, give as usize));
        stack.resize(check.operand_stack_height() as usize, Other);
      }
    }
    // Deliberately weak screens to compare with the source review. A
    // positive here only identifies a file to read, never a verdict.
    let rule = &section["rule"];
    let limit = &rule["limit"];
    let mut screens = BTreeSet::new();
    for (condition, label) in [
      (calls.contains_key("number_of"), "nullable"),
      (calls.contains_key("emit"), "emit"),
      (calls.contains_key("position_count"), "vertices"),
      (calls.get("line_length").copied().unwrap_or_default() > 1, "duplicate"),
      (in_loop, "loop"),
      (
        (calls.contains_key("near_thing") || calls.contains_key("near_place")) && calls.contains_key("list_at"),
        "first",
      ),
    ] {
      if condition {
        screens.insert(label);
      }
    }
    let unit = &limit["value"]["unit"];
    if unit == "m"
      && limit["value"]["of"] == "Length"
      && limit["exact"] != true
      && rule["comparison"][limit["name"].as_str().unwrap_or("")] != "exact"
    {
      results.insert("metres");
    }
    if unit == "mm" && limit["stricter"] == -1 {
      let high = rule["range"][1]
        .as_f64()
        .or_else(|| limit["value"]["count"].as_f64())
        .unwrap_or_default();
      if radii.iter().any(|n| *n < high * 1000.) {
        results.insert("radius");
      }
    }
    if unit == "mm"
      && (limit["exact"] == true || rule["comparison"][limit["name"].as_str().unwrap_or("")] == "exact")
      && let Some(edge) = limit["value"]["count"].as_f64()
      && section["examples"]
        .as_array()
        .into_iter()
        .flatten()
        .flat_map(|e| e["expect"].as_array().into_iter().flatten())
        .any(|e| e["value"]["unit"] == "um" && e["value"]["count"].as_f64() == Some(edge * 1000.))
    {
      results.insert("edge");
    }
    println!("{file} {results:?} {radii:?} {screens:?}");
  }
  Ok(())
}
