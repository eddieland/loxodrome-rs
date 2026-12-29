//! Instrument a private copy of a rule. Comparisons still run in Wasm. Save
//! their operands in fresh locals and pass their bits and the actual result to
//! the watch. The callback returns its first argument verbatim, so a nonzero
//! branch condition, including a table index, is never normalized.
use std::collections::{HashMap, VecDeque};

use serde_json::{Value, json};
use wasm_encoder::reencode::{Error, Reencode, utils};
use wasm_encoder::{
  CodeSection, EntityType, Function, FunctionSection, ImportSection, Instruction as Op, Module, SectionId, TypeSection,
  ValType,
};
use wasmparser::{FunctionBody, Parser, Payload, TypeRef};

use crate::lines::Lines;

type Problem = Error<&'static str>;

pub(super) struct Probes {
  sites: Vec<Site>,
  pub calls: HashMap<usize, usize>,
}

struct Site {
  code: Value,
  kind: Kind,
  offset: usize,
}

enum Kind {
  Branch(&'static str),
  Compare(&'static str, ValType),
  Arithmetic(&'static str, ValType),
  Return,
}

impl Probes {
  pub fn event(&self, site: i32, result: i64, left: i64, right: i64) -> Option<Value> {
    let site = self.sites.get(site as usize)?;
    let mut event = match site.kind {
      Kind::Branch("br_table") => json!({"kind":"branch","op":"br_table","index":result as u32}),
      Kind::Branch(op) => json!({"kind":"branch","op":op,"taken":result != 0}),
      Kind::Compare(op, ty) | Kind::Arithmetic(op, ty) => {
        let value = |bits| match ty {
          ValType::I32 if op.ends_with("_u") => json!(bits as u32),
          ValType::I32 => json!(bits as i32),
          ValType::I64 if op.ends_with("_u") => json!(bits as u64),
          ValType::I64 => json!(bits),
          ValType::F32 => json!(f64::from(f32::from_bits(bits as u32))),
          ValType::F64 => json!(f64::from_bits(bits as u64)),
          _ => Value::Null,
        };
        if matches!(site.kind, Kind::Arithmetic(..)) {
          json!({"kind":"arithmetic","op":op,"left":value(left),"right":value(right),"result":value(result)})
        } else {
          json!({"kind":"compare","op":op,"left":value(left),"right":value(right),"result":result != 0})
        }
      }
      Kind::Return => json!({"kind":"return","op":"return"}),
    };
    event["code"] = site.code.clone();
    event["offset"] = site.offset.into();
    Some(event)
  }
}

struct Copy<'a> {
  location: &'a dyn Fn(usize) -> Option<Value>,
  sites: Vec<Site>,
  signature: u32,
  callback: u32,
  parameters: Vec<u32>,
  functions: VecDeque<u32>,
  // Re-encoding changes section lengths, LEBs and instruction positions.
  // DWARF addresses refer to the original module, never the copy. Track
  // actual call instructions, leaving an unmapped frame unknown.
  calls: Vec<Vec<(usize, usize)>>,
}

pub(super) fn instrument(bytes: &[u8], lines: &Lines) -> Result<(Vec<u8>, Probes), String> {
  rewrite(bytes, &|at| {
    let frame = lines.at(at).into_iter().next().filter(|frame| !frame.file.is_empty())?;
    Some(json!({"file":frame.file,"line":frame.line}))
  })
}

fn rewrite(bytes: &[u8], location: &dyn Fn(usize) -> Option<Value>) -> Result<(Vec<u8>, Probes), String> {
  let mut copy = Copy {
    location,
    sites: Vec::new(),
    signature: 0,
    callback: 0,
    parameters: Vec::new(),
    functions: VecDeque::new(),
    calls: Vec::new(),
  };
  let mut module = Module::new();
  copy
    .parse_core_module(&mut module, Parser::new(0), bytes)
    .map_err(|e| e.to_string())?;
  let bytes = module.finish();
  let mut calls = HashMap::new();
  let mut offsets = copy.calls.into_iter();
  for part in Parser::new(0).parse_all(&bytes) {
    if let Payload::CodeSectionEntry(body) = part.map_err(|e| e.to_string())? {
      let start = body.range().start as usize;
      for (relative, original) in offsets.next().ok_or("unexpected function in recording")? {
        calls.insert(start + relative, original);
      }
    }
  }
  Ok((
    bytes,
    Probes {
      sites: copy.sites,
      calls,
    },
  ))
}

impl Reencode for Copy<'_> {
  type Error = &'static str;

  fn parse_type_section(
    &mut self,
    types: &mut TypeSection,
    section: wasmparser::TypeSectionReader<'_>,
  ) -> Result<(), Problem> {
    for ty in section.clone().into_iter_err_on_gc_types() {
      self.parameters.push(ty?.params().len() as u32);
    }
    utils::parse_type_section(self, types, section)?;
    self.signature = types.len();
    use ValType::{I32, I64};
    types.ty().function([I64, I32, I64, I64], [I64]);
    Ok(())
  }

  fn parse_import_section(
    &mut self,
    imports: &mut ImportSection,
    section: wasmparser::ImportSectionReader<'_>,
  ) -> Result<(), Problem> {
    for item in section.clone().into_imports() {
      let item = item?;
      if item.module == "debug" && item.name == "decision" {
        return Err(Error::UserError("a rule cannot supply its own decision probes"));
      }
      self.callback += u32::from(matches!(item.ty, TypeRef::Func(_) | TypeRef::FuncExact(_)));
    }
    utils::parse_import_section(self, imports, section)?;
    imports.import("debug", "decision", EntityType::Function(self.signature));
    Ok(())
  }

  fn intersperse_section_hook(
    &mut self,
    module: &mut Module,
    after: Option<SectionId>,
    before: Option<SectionId>,
  ) -> Result<(), Problem> {
    if after == Some(SectionId::Type) && before != Some(SectionId::Import) {
      let mut imports = ImportSection::new();
      imports.import("debug", "decision", EntityType::Function(self.signature));
      module.section(&imports);
    }
    Ok(())
  }

  // The extra import moves every defined function, including those invoked
  // through a table. Reencode applies this to exports, elements and calls.
  fn function_index(&mut self, index: u32) -> Result<u32, Problem> {
    index
      .checked_add(u32::from(index >= self.callback))
      .ok_or(Error::UserError("bad function index"))
  }

  fn parse_function_section(
    &mut self,
    functions: &mut FunctionSection,
    section: wasmparser::FunctionSectionReader<'_>,
  ) -> Result<(), Problem> {
    for index in section {
      let ty = index?;
      self.functions.push_back(
        *self
          .parameters
          .get(ty as usize)
          .ok_or(Error::UserError("missing function type"))?,
      );
      functions.function(ty);
    }
    Ok(())
  }

  fn parse_function_body(&mut self, code: &mut CodeSection, body: FunctionBody<'_>) -> Result<(), Problem> {
    let mut temp = self.functions.pop_front().ok_or(Error::UserError("missing function"))?;
    let mut locals = Vec::new();
    for group in body.get_locals_reader()? {
      let (count, ty) = group?;
      temp = temp.checked_add(count).ok_or(Error::UserError("too many locals"))?;
      locals.push((count, self.val_type(ty)?));
    }
    locals.extend([ValType::I32, ValType::I64, ValType::F32, ValType::F64].map(|ty| (2, ty)));
    let mut out = Function::new(locals);
    let mut calls = Vec::new();
    let mut reader = body.get_operators_reader()?;
    while !reader.eof() {
      let offset = reader.original_position() as usize;
      let op = self.parse_instruction(&mut reader)?;
      if matches!(op, Op::Call(_) | Op::CallIndirect { .. } | Op::CallRef(_)) {
        calls.push((out.byte_len(), offset));
      }
      if let Some(kind) = classify(&op)
        && let Some(code) = (self.location)(offset)
      {
        let site = self.sites.len() as i32;
        inject(&mut out, &op, &kind, self.callback, site, temp);
        self.sites.push(Site { code, kind, offset });
      } else {
        out.instruction(&op);
      }
    }
    self.calls.push(calls);
    code.function(&out);
    Ok(())
  }
}

fn as_bits(out: &mut Function, ty: ValType) {
  match ty {
    ValType::F32 => {
      out.instruction(&Op::I32ReinterpretF32).instruction(&Op::I64ExtendI32U);
    }
    ValType::F64 => {
      out.instruction(&Op::I64ReinterpretF64);
    }
    ValType::I32 => {
      out.instruction(&Op::I64ExtendI32U);
    }
    _ => {}
  }
}

fn from_bits(out: &mut Function, ty: ValType) {
  match ty {
    ValType::F32 => {
      out.instruction(&Op::I32WrapI64).instruction(&Op::F32ReinterpretI32);
    }
    ValType::F64 => {
      out.instruction(&Op::F64ReinterpretI64);
    }
    ValType::I32 => {
      out.instruction(&Op::I32WrapI64);
    }
    _ => {}
  }
}

fn inject(out: &mut Function, op: &Op<'_>, kind: &Kind, callback: u32, site: i32, temp: u32) {
  if let Kind::Compare(name, ty) | Kind::Arithmetic(name, ty) = kind {
    let at = temp
      + match ty {
        ValType::I32 => 0,
        ValType::I64 => 2,
        ValType::F32 => 4,
        ValType::F64 => 6,
        _ => unreachable!(),
      };
    let unary = name.ends_with("eqz");
    if unary {
      out.instruction(&Op::LocalTee(at));
    } else {
      out
        .instruction(&Op::LocalSet(at + 1))
        .instruction(&Op::LocalTee(at))
        .instruction(&Op::LocalGet(at + 1));
    }
    out.instruction(op);
    let result = if matches!(kind, Kind::Compare(..)) {
      ValType::I32
    } else {
      *ty
    };
    as_bits(out, result);
    out.instruction(&Op::I32Const(site));
    for slot in [at, at + 1] {
      if unary && slot != at {
        out.instruction(&Op::I64Const(0));
        continue;
      }
      out.instruction(&Op::LocalGet(slot));
      as_bits(out, *ty);
    }
    out.instruction(&Op::Call(callback));
    from_bits(out, result);
  } else {
    if matches!(kind, Kind::Return) {
      out.instruction(&Op::I32Const(0));
    }
    as_bits(out, ValType::I32);
    out
      .instruction(&Op::I32Const(site))
      .instruction(&Op::I64Const(0))
      .instruction(&Op::I64Const(0))
      .instruction(&Op::Call(callback));
    from_bits(out, ValType::I32);
    if matches!(kind, Kind::Return) {
      out.instruction(&Op::Drop);
    }
    out.instruction(op);
  }
}

fn classify(op: &Op<'_>) -> Option<Kind> {
  use ValType::{F32, F64, I32, I64};
  let (name, ty) = match op {
    Op::If(_) => return Some(Kind::Branch("if")),
    Op::BrIf(_) => return Some(Kind::Branch("br_if")),
    Op::BrTable(..) => return Some(Kind::Branch("br_table")),
    Op::Select | Op::TypedSelect(_) => return Some(Kind::Branch("select")),
    Op::Return => return Some(Kind::Return),
    Op::I32Add => return Some(Kind::Arithmetic("i32.add", I32)),
    Op::I32Sub => return Some(Kind::Arithmetic("i32.sub", I32)),
    Op::I32Mul => return Some(Kind::Arithmetic("i32.mul", I32)),
    Op::I32DivS => return Some(Kind::Arithmetic("i32.div_s", I32)),
    Op::I32DivU => return Some(Kind::Arithmetic("i32.div_u", I32)),
    Op::I32RemS => return Some(Kind::Arithmetic("i32.rem_s", I32)),
    Op::I32RemU => return Some(Kind::Arithmetic("i32.rem_u", I32)),
    Op::I64Add => return Some(Kind::Arithmetic("i64.add", I64)),
    Op::I64Sub => return Some(Kind::Arithmetic("i64.sub", I64)),
    Op::I64Mul => return Some(Kind::Arithmetic("i64.mul", I64)),
    Op::I64DivS => return Some(Kind::Arithmetic("i64.div_s", I64)),
    Op::I64DivU => return Some(Kind::Arithmetic("i64.div_u", I64)),
    Op::I64RemS => return Some(Kind::Arithmetic("i64.rem_s", I64)),
    Op::I64RemU => return Some(Kind::Arithmetic("i64.rem_u", I64)),
    Op::F32Add => return Some(Kind::Arithmetic("f32.add", F32)),
    Op::F32Sub => return Some(Kind::Arithmetic("f32.sub", F32)),
    Op::F32Mul => return Some(Kind::Arithmetic("f32.mul", F32)),
    Op::F32Div => return Some(Kind::Arithmetic("f32.div", F32)),
    Op::F64Add => return Some(Kind::Arithmetic("f64.add", F64)),
    Op::F64Sub => return Some(Kind::Arithmetic("f64.sub", F64)),
    Op::F64Mul => return Some(Kind::Arithmetic("f64.mul", F64)),
    Op::F64Div => return Some(Kind::Arithmetic("f64.div", F64)),
    Op::I32Eqz => ("i32.eqz", I32),
    Op::I32Eq => ("i32.eq", I32),
    Op::I32Ne => ("i32.ne", I32),
    Op::I32LtS => ("i32.lt_s", I32),
    Op::I32LtU => ("i32.lt_u", I32),
    Op::I32LeS => ("i32.le_s", I32),
    Op::I32LeU => ("i32.le_u", I32),
    Op::I32GtS => ("i32.gt_s", I32),
    Op::I32GtU => ("i32.gt_u", I32),
    Op::I32GeS => ("i32.ge_s", I32),
    Op::I32GeU => ("i32.ge_u", I32),
    Op::I64Eqz => ("i64.eqz", I64),
    Op::I64Eq => ("i64.eq", I64),
    Op::I64Ne => ("i64.ne", I64),
    Op::I64LtS => ("i64.lt_s", I64),
    Op::I64LtU => ("i64.lt_u", I64),
    Op::I64LeS => ("i64.le_s", I64),
    Op::I64LeU => ("i64.le_u", I64),
    Op::I64GtS => ("i64.gt_s", I64),
    Op::I64GtU => ("i64.gt_u", I64),
    Op::I64GeS => ("i64.ge_s", I64),
    Op::I64GeU => ("i64.ge_u", I64),
    Op::F32Eq => ("f32.eq", F32),
    Op::F32Ne => ("f32.ne", F32),
    Op::F32Lt => ("f32.lt", F32),
    Op::F32Le => ("f32.le", F32),
    Op::F32Gt => ("f32.gt", F32),
    Op::F32Ge => ("f32.ge", F32),
    Op::F64Eq => ("f64.eq", F64),
    Op::F64Ne => ("f64.ne", F64),
    Op::F64Lt => ("f64.lt", F64),
    Op::F64Le => ("f64.le", F64),
    Op::F64Gt => ("f64.gt", F64),
    Op::F64Ge => ("f64.ge", F64),
    _ => return None,
  };
  Some(Kind::Compare(name, ty))
}

#[cfg(test)]
mod tests {
  use serde_json::{Value, json};
  use wasmtime::{Caller, Engine, Linker, Module, Store};

  use super::{Probes, rewrite};

  #[test]
  fn preserves_indirect_calls_locals_and_raw_precision_in_execution_order() {
    let rule = wat::parse_str(
      r#"
      (module
        (type $convert (func (param f64) (result i32)))
        (table 1 funcref)
        (elem (i32.const 0) $double)
        (func $double (type $convert) (local f32)
          local.get 0 f64.const 2 f64.mul f64.const 1234 f64.gt)
        (func (export "ask") (param f64) (result i64) (local i64)
          i64.const 9007199254740993 local.set 1
          local.get 0 i32.const 0 call_indirect (type $convert)
          if
            local.get 1 i64.const 2 i64.add return
          end
          local.get 1))"#,
    )
    .unwrap();
    let (copy, probes) = rewrite(&rule, &|at| Some(json!({"file":"park.rs","line":at}))).unwrap();
    let engine = Engine::default();
    let mut linker = Linker::new(&engine);
    type State = (Probes, Vec<Value>);
    linker
      .func_wrap(
        "debug",
        "decision",
        |mut caller: Caller<'_, State>, result: i64, site: i32, a: i64, b: i64| {
          let (probes, events) = caller.data_mut();
          events.push(probes.event(site, result, a, b).unwrap());
          result
        },
      )
      .unwrap();
    let module = Module::new(&engine, copy).unwrap();
    let mut store = Store::new(&engine, (probes, Vec::new()));
    let instance = linker.instantiate(&mut store, &module).unwrap();
    let ask = instance.get_typed_func::<f64, i64>(&mut store, "ask").unwrap();
    assert_eq!(ask.call(&mut store, 617.1).unwrap(), 9007199254740995);
    assert_eq!(ask.call(&mut store, 617.).unwrap(), 9007199254740993);
    let (probes, events) = store.data();
    assert_eq!(probes.calls.len(), 1);
    let ops: Vec<_> = events.iter().map(|event| event["op"].as_str().unwrap()).collect();
    assert_eq!(
      ops,
      [
        "f64.mul", "f64.gt", "if", "i64.add", "return", "f64.mul", "f64.gt", "if"
      ]
    );
    assert_eq!(events[0]["result"], 1234.2);
    assert_eq!(events[1]["left"], 1234.2);
    assert_eq!(events[1]["right"], 1234.0);
    assert_eq!(events[2]["taken"], true);
    assert_eq!(events[7]["taken"], false);
    assert_eq!(events[3]["left"], 9007199254740993_i64);
    for event in events {
      assert_eq!(event["offset"], event["code"]["line"]);
    }
  }

  #[test]
  fn does_not_guess_a_nearby_line_or_admit_existing_probes() {
    let rule = wat::parse_str("(module (func i32.const 1 if nop end))").unwrap();
    let (_, probes) = rewrite(&rule, &|_| None).unwrap();
    assert!(probes.sites.is_empty());
    let rule = wat::parse_str(r#"(module (import "debug" "decision" (func)))"#).unwrap();
    assert!(rewrite(&rule, &|_| None).is_err());
  }
}
