//! Writes the bytes of a module.

use std::borrow::Cow;
use std::collections::BTreeSet;

use serde_json::Value;
use wasm_encoder::{
  BlockType, CodeSection, ConstExpr, CustomSection, EntityType, ExportKind, ExportSection, FunctionSection,
  GlobalSection, GlobalType, ImportSection, Instruction as W, MemorySection, MemoryType, Module, NameMap, NameSection,
  TypeSection, ValType,
};

use crate::check::Code;
use crate::code::{Body, FAILED, HEAP, Helper, IS, MEASURED_AT, Op, Own, PLACE, SHOWN, START, STEPS_LEFT, VALUE, at};
use crate::helpers::Step;
use crate::lines::{self, Function};
use crate::types::Type;
use crate::words::{FROM, WORDS};
use crate::world::World;
use crate::{Build, STEPS};

/// 16 MB.
const PAGES: u64 = 256;

/// A module with the function `judge(first, second) -> i32`: 0 if something was
/// measured, 1 for nothing, 2 for no verdict, or less than 0 for a
/// fault with its file and line. The rest of the answer lies in
/// its memory.
///
/// With `lines` it also says which line of which file its code is from.
///
/// It imports the words of the core that it uses, and then numbers: one for
/// each property, one for each kind and one for each text. `needs` becomes its
/// section `rule`. `times` is for its steps and its memory.
///
/// # Errors
/// Says why the lines cannot be written.
pub(super) fn module(world: &World, code: &Code, needs: &Value, times: u8, build: Build) -> Result<Vec<u8>, String> {
  let marked = build == Build::Explain;
  let ops = || code.functions.iter().flat_map(|function| &function.body.ops);
  let mut words = BTreeSet::new();
  let mut helpers = BTreeSet::new();
  let mut own = BTreeSet::new();
  for op in ops() {
    collect(op, &mut words, &mut helpers, &mut own);
  }
  let (words, helpers, own): (Vec<_>, Vec<_>, Vec<_>) = (
    words.into_iter().collect(),
    helpers.into_iter().collect(),
    own.into_iter().collect(),
  );
  let first_helper = words.len() + code.measures.len() + usize::from(marked);
  let first_own = first_helper + helpers.len();
  let first = first_own + own.len();
  let (properties, kinds) = (code.used.properties.len() as u32, code.used.kinds.len() as u32);
  let globals = properties + kinds + code.texts.len() as u32;

  let mut types = Types::default();
  let mut imports = ImportSection::new();
  for &word in &words {
    let kind = types.number(WORDS[word].takes.to_vec(), vec![WORDS[word].gives]);
    imports.import(FROM, WORDS[word].name, EntityType::Function(kind));
  }
  for one in &code.measures {
    let kind = types.number(one.takes.clone(), vec![one.gives]);
    imports.import(one.from, &one.name, EntityType::Function(kind));
  }
  // A fault normally unwinds as a return code. Only the private explanation
  // build can show the live callers before they return.
  if marked {
    let kind = types.number(vec![ValType::I32], vec![]);
    imports.import("debug", "fault", EntityType::Function(kind));
  }
  let mut number = |from: &str, count: u32, val_type| {
    for one in 0..count {
      let kind = GlobalType {
        val_type,
        mutable: false,
        shared: false,
      };
      imports.import(from, &one.to_string(), EntityType::Global(kind));
    }
  };
  number("property", properties, ValType::I32);
  number("kind", kinds, ValType::I64);
  number("text", code.texts.len() as u32, ValType::I32);

  let place = |found: Option<usize>, from: usize| W::Call((from + found.unwrap_or_default()) as u32);
  let step = |op: &Op| {
    Some(match op {
      // Its own globals come after those that it imports.
      Op::W(W::GlobalGet(one)) => W::GlobalGet(one + globals),
      Op::W(W::GlobalSet(one)) => W::GlobalSet(one + globals),
      Op::W(op) => op.clone(),
      Op::At(_) | Op::Literal(..) | Op::Mark(_) => return None,
      Op::Measured(at) => W::I32Const(if !marked {
        1
      } else if at.line <= 0xffff && at.file <= 0xff {
        ((at.file as i32) << 16) | at.line as i32
      } else {
        -1
      }),
      Op::Word(word) => place(words.iter().position(|one| one == word), 0),
      Op::Measure(one) => W::Call((words.len() + one) as u32),
      Op::Help(helper) => place(helpers.iter().position(|one| one == helper), first_helper),
      Op::Own(one) => place(own.iter().position(|known| known == one), first_own),
      Op::Function(number) => place(code.functions.iter().position(|one| one.number == *number), first),
      Op::Property(one) => W::GlobalGet(*one as u32),
      Op::Covers(one) => W::GlobalGet(properties + *one as u32),
      Op::Text(one) => W::GlobalGet(properties + kinds + *one as u32),
    })
  };
  let mut functions = FunctionSection::new();
  let mut bodies = CodeSection::new();
  // Of each function, its length and where in it which line begins.
  let mut written = Vec::new();
  let mut literals = Vec::new();
  let mut write = |body: &Body| {
    functions.function(types.number(body.takes.clone(), body.gives.clone()));
    let mut out = wasm_encoder::Function::new_with_locals_types(body.locals.iter().copied());
    let mut lines: Vec<(u64, usize, u32)> = Vec::new();
    let mut now = None;
    for (i, op) in body.ops.iter().enumerate() {
      if let Op::Literal(at, count, units, constant, target) = op {
        let (of, unit, factor) = match units.as_deref() {
          Some((of, unit, factor)) => (of.as_str(), unit.as_str(), *factor),
          None if matches!(body.ops.get(i + 1), Some(Op::W(W::I64Const(_)))) => ("count", "", 1.0),
          None => ("share", "", 1.0),
        };
        let source = world.inlined.get(&(at.file, at.line, at.column, count.to_bits()));
        let constant = *constant || source.is_some();
        let (file, line, column) = source.map_or(
          (&world.names[at.file as usize], at.line, at.column),
          |(name, row, col)| (name, *row, *col),
        );
        let mut site = serde_json::json!({
          "file":file, "line":line, "column":column,
          "of":of, "unit":unit, "factor":factor, "count":count, "constant":constant,
          "site":[written.len(), out.byte_len()]
        });
        if let Some(target) = target {
          site["target"] = (**target).clone();
        }
        literals.push(site);
      }
      if let Op::At(at) = op {
        now = Some((at.file as usize, at.line));
      }
      if marked && let Op::Mark(address) = op {
        out.instruction(&W::I32Const(0));
        if let Some(address) = address {
          out.instruction(&W::LocalGet(*address));
          out.instruction(&W::I32Load(at(IS, 2)));
        } else {
          out.instruction(&W::GlobalGet(FAILED + globals));
        }
        out.instruction(&W::I32Store(at(56, 2)));
      }
      let Some(op) = step(op) else { continue };
      if let Some((file, line)) = now
        && lines.last().is_none_or(|last| (last.1, last.2) != (file, line))
      {
        lines.push((out.byte_len() as u64, file, line));
      }
      out.instruction(&op);
      if marked && matches!(op, W::GlobalSet(n) if n == FAILED + globals) {
        out.instruction(&W::GlobalGet(FAILED + globals));
        out.instruction(&W::Call((first_helper - 1) as u32));
      }
    }
    out.instruction(&W::End);
    bodies.function(&out);
    written.push((out.byte_len() as u64, lines));
  };
  helpers.iter().for_each(|helper| write(&helper_body(*helper)));
  own.iter().for_each(|one| write(&one.body()));
  code.functions.iter().for_each(|function| write(&function.body));
  write(&entry(
    code,
    STEPS * i64::from(times),
    marked,
    world.form == crate::plain::Form::Decisions,
  ));

  let mut module = Module::new();
  module.section(&types.section()).section(&imports).section(&functions);
  let mut memories = MemorySection::new();
  memories.memory(MemoryType {
    minimum: 1,
    maximum: Some(PAGES * u64::from(times)),
    memory64: false,
    shared: false,
    page_size_log2: None,
  });
  let mut globals = GlobalSection::new();
  let mut global = |val_type, value: &ConstExpr| {
    let kind = GlobalType {
      val_type,
      mutable: true,
      shared: false,
    };
    globals.global(kind, value);
  };
  global(ValType::I32, &ConstExpr::i32_const(0));
  global(ValType::I64, &ConstExpr::i64_const(0));
  global(ValType::I32, &ConstExpr::i32_const(START));
  if code.order_subject {
    global(ValType::I32, &ConstExpr::i32_const(-1));
  }
  let mut exports = ExportSection::new();
  exports.export("judge", ExportKind::Func, (first + code.functions.len()) as u32);
  exports.export("memory", ExportKind::Memory, 0);
  module
    .section(&memories)
    .section(&globals)
    .section(&exports)
    .section(&bodies);
  // Derived after lowering branches and helpers. This is an audit of possible
  // imports. Which owner and column are actually read is checked at each call.
  let mut needs = needs.clone();
  let mut reads: Vec<_> = words.iter().map(|&word| WORDS[word].name).collect();
  reads.extend(code.measures.iter().filter(|m| m.from == FROM).map(|m| m.name.as_str()));
  let newer = code.newer_units || world.form == crate::plain::Form::Decisions;
  loxodrome_digest::module::finish_rule(&mut needs, reads, newer);
  loxodrome_digest::module::mark_map_literals(&mut needs);
  module.section(&CustomSection {
    name: Cow::Borrowed("rule"),
    data: Cow::Owned(needs.to_string().into_bytes()),
  });
  // Optional advice for fuzz. Keep the closed rule section and the
  // executable instructions identical with or without this section.
  module.section(&CustomSection {
    name: Cow::Borrowed("lox.literals"),
    data: Cow::Owned(Value::Array(literals).to_string().into_bytes()),
  });
  // A conversion in a helper can depend on a unit absent from every limit.
  if !code.used.units.is_empty() {
    let units = code
      .used
      .units
      .iter()
      .map(|(q, unit, _)| (&world.quantities[*q].name, unit));
    module.section(&CustomSection {
      name: Cow::Borrowed("lox.units"),
      data: Cow::Owned(serde_json::json!(units.collect::<Vec<_>>()).to_string().into_bytes()),
    });
  }
  // A search in the same function can visit things it will never
  // name. Keep the partner types as optional evidence for find.
  if !code.used.reports.is_empty() {
    let targets = code
      .used
      .reports
      .iter()
      .map(|(op, kind)| (op, &world.kinds[*kind].table));
    module.section(&CustomSection {
      name: Cow::Borrowed("lox.reports"),
      data: Cow::Owned(serde_json::json!(targets.collect::<Vec<_>>()).to_string().into_bytes()),
    });
  }
  if !code.used.calls.is_empty() {
    module.section(&CustomSection {
      name: Cow::Borrowed("lox.calls"),
      data: Cow::Owned(serde_json::json!(code.used.calls).to_string().into_bytes()),
    });
  }
  if code.used.asks_known {
    module.section(&CustomSection {
      name: Cow::Borrowed("lox.asks_known"),
      data: Cow::Owned(serde_json::json!(code.used.known_properties).to_string().into_bytes()),
    });
  }
  let mut names = NameMap::new();
  let known = words.iter().map(|&word| WORDS[word].name.to_owned());
  let known = known.chain(code.measures.iter().map(|one| one.name.clone()));
  let known = known.chain(marked.then(|| "fault".to_owned()));
  let known = known.chain(helpers.iter().map(|one| one.name().to_owned()));
  let known = known.chain(own.iter().map(|one| one.name().to_owned()));
  let known = known.chain(code.functions.iter().map(|one| world.functions[one.number].shown()));
  let known: Vec<_> = known.collect();
  for (number, name) in known.iter().enumerate() {
    names.append(number as u32, name);
  }
  let mut section = NameSection::new();
  section.functions(&names);
  module.section(&section);
  if marked {
    module.section(&CustomSection {
      name: Cow::Borrowed(".debug_lox"),
      data: Cow::Borrowed(b"1"),
    });
  }
  if build != Build::Normal {
    let mut known = known.into_iter().skip(first_helper).chain(["judge".to_owned()]);
    let places = code.functions.iter().map(|one| {
      let word = &world.functions[one.number];
      Some((word.file, word.function.at.line))
    });
    let none = std::iter::repeat_n(None, first - first_helper);
    let mut places = none.chain(places);
    // Before them stands how many there are, and before each one its length.
    let mut start = counted(written.len() as u64);
    let functions = written.into_iter().map(|(length, lines)| {
      start += counted(length);
      let one = Function {
        name: known.next().unwrap_or_default(),
        at: places.next().flatten(),
        start,
        length,
        lines,
      };
      start += length;
      one
    });
    let made = lines::sections(&world.names, &functions.collect::<Vec<_>>());
    for (name, data) in made.map_err(|error| error.to_string())? {
      module.section(&CustomSection {
        name: name.into(),
        data: data.into(),
      });
    }
  }
  Ok(module.finish())
}

/// Bytes that a count takes, in groups of 7 bits.
const fn counted(count: u64) -> u64 {
  let bits = 64 - (count | 1).leading_zeros() as u64;
  bits.div_ceil(7)
}

/// Everything that a step needs, and what that needs.
fn collect(op: &Op, words: &mut BTreeSet<usize>, helpers: &mut BTreeSet<Helper>, own: &mut BTreeSet<Own>) {
  match op {
    Op::Word(word) => {
      words.insert(*word);
    }
    Op::Help(helper) => {
      helpers.insert(*helper);
      for more in helper.needs() {
        collect(&Op::Help(*more), words, helpers, own);
      }
    }
    Op::Own(one) if own.insert(*one) => {
      one.body().ops.iter().for_each(|op| collect(op, words, helpers, own));
    }
    _ => {}
  }
}

fn helper_body(helper: Helper) -> Body {
  let made = helper.body();
  let ops = made.ops.into_iter().map(|op| match op {
    Step::W(op) => Op::W(op),
    Step::Help(helper) => Op::Help(helper),
  });
  Body {
    takes: made.takes,
    gives: made.gives,
    locals: made.locals,
    ops: ops.collect(),
  }
}

/// Starts each call afresh, and puts the answer where the host reads it.
fn entry(code: &Code, steps: i64, marked: bool, decisions: bool) -> Body {
  let mut ops = vec![
    W::I32Const(0),
    W::GlobalSet(FAILED),
    W::I64Const(steps),
    W::GlobalSet(STEPS_LEFT),
    W::I32Const(START),
    W::GlobalSet(HEAP),
  ];
  if code.order_subject {
    ops.extend([W::I32Const(-1), W::GlobalSet(crate::helpers::ORDERING)]);
  }
  if code.used.calls.contains("in_order") || code.used.calls.contains("reachable") {
    ops.extend([
      // Keep the judged handle for comparisons inside helpers, even after
      // reassignment.
      W::I32Const(0),
      W::LocalGet(0),
      W::I32Store(at(crate::code::FIRST, 2)),
    ]);
  }
  ops.push(W::LocalGet(0));
  if code.judges.len() > 1 {
    ops.push(W::LocalGet(1));
  }
  let mut ops: Vec<Op> = ops.into_iter().map(Op::W).collect();
  ops.push(Op::Function(code.functions[0].number));
  let end = |value| [W::I32Const(value), W::Return, W::End];
  let mut more = vec![W::LocalSet(2), W::GlobalGet(FAILED), W::If(BlockType::Empty)];
  if marked {
    more.extend([W::I32Const(0), W::GlobalGet(FAILED), W::I32Store(at(56, 2))]);
  }
  more.extend([
    // The host knows why there is no verdict from the memory.
    W::GlobalGet(FAILED),
    W::I32Const(24),
    W::I32ShrU,
    W::I32Const(crate::check::MISSING),
    W::I32Eq,
    W::If(BlockType::Empty),
  ]);
  more.extend(end(2));
  // Only this compiler knows what a fault number means. Translate it before
  // crossing the module boundary, also for division inside a helper.
  for fault in crate::check::ARITHMETIC {
    more.extend([
      W::GlobalGet(FAILED),
      W::I32Const(24),
      W::I32ShrU,
      W::I32Const(fault),
      W::I32Eq,
      W::If(BlockType::Empty),
      W::I32Const(0),
      W::I32Const(crate::words::reason("arithmetic")),
      W::I32Store(at(crate::code::REASON, 2)),
      W::I32Const(0),
      W::I32Const(crate::code::ABOUT_THING),
      W::I32Store(at(crate::code::ABOUT, 2)),
      W::I32Const(0),
      W::LocalGet(0),
      W::I32Store(at(crate::code::SUBJECT, 2)),
    ]);
    more.extend(end(2));
  }
  more.extend([W::I32Const(0), W::GlobalGet(FAILED), W::I32Sub, W::Return, W::End]);
  more.extend([
    W::LocalGet(2),
    W::I32Load(at(IS, 2)),
    W::I32Eqz,
    W::If(BlockType::Empty),
  ]);
  more.extend(end(1));
  if decisions {
    more.extend([
      W::LocalGet(2),
      W::I32Load(at(crate::code::STATUS, 2)),
      W::If(BlockType::Empty),
      W::I32Const(0),
      W::LocalGet(2),
      W::I32Load(at(MEASURED_AT + 4, 2)),
      W::I32Store(at(crate::code::REASON, 2)),
      W::Else,
    ]);
  }
  let float = code.limit != Type::Int;
  more.extend([W::I32Const(0), W::LocalGet(2)]);
  more.extend(if float {
    [W::F64Load(at(MEASURED_AT + 4, 3)), W::F64Store(at(VALUE, 3))]
  } else {
    [W::I64Load(at(MEASURED_AT + 4, 3)), W::I64Store(at(VALUE, 3))]
  });
  if decisions {
    more.push(W::End);
  }
  for (from, to) in [(MEASURED_AT, PLACE), (MEASURED_AT + 12, SHOWN)] {
    more.extend([
      W::I32Const(0),
      W::LocalGet(2),
      W::I32Load(at(from, 2)),
      W::I32Store(at(to, 2)),
    ]);
  }
  if marked {
    // Private to an explanation build. The normal host reads only the
    // public answer at bytes 16..56.
    more.extend([
      W::I32Const(0),
      W::LocalGet(2),
      W::I32Load(at(IS, 2)),
      W::I32Store(at(56, 2)),
    ]);
  }
  if decisions {
    more.extend([W::LocalGet(2), W::I32Load(at(crate::code::STATUS, 2))]);
  } else {
    more.push(W::I32Const(0));
  }
  ops.extend(more.into_iter().map(Op::W));
  Body {
    takes: vec![ValType::I32; 2],
    gives: vec![ValType::I32],
    locals: vec![ValType::I32],
    ops,
  }
}

#[derive(Default)]
struct Types(Vec<(Vec<ValType>, Vec<ValType>)>);

impl Types {
  fn number(&mut self, takes: Vec<ValType>, gives: Vec<ValType>) -> u32 {
    let kind = (takes, gives);
    let known = self.0.iter().position(|known| *known == kind);
    known.unwrap_or_else(|| {
      self.0.push(kind);
      self.0.len() - 1
    }) as u32
  }

  fn section(&self) -> TypeSection {
    let mut section = TypeSection::new();
    for (takes, gives) in &self.0 {
      section.ty().function(takes.iter().copied(), gives.iter().copied());
    }
    section
  }
}
