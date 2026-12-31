//! Functions that a module brings along if its rule needs them: lists in
//! memory, and whole numbers as in Python.
//!
//! A list is an address of 16 bytes: how many values it holds, how many it has
//! room for, and where they are. Values lie 8 bytes for each local apart, or a
//! `stride` for the whole value. Memory is handed out one piece after the
//! other, and all of it is free again when the next thing is judged.

use wasm_encoder::{BlockType, Instruction as W, MemArg, ValType};

/// One step of a helper: an instruction, or a call of another helper.
#[derive(Debug, Clone)]
pub enum Step {
  W(W<'static>),
  Help(Helper),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Helper {
  /// Bytes to an address, or 0 if there is no room.
  Alloc,
  /// Room and stride to an empty list, or 0.
  New,
  /// List and stride to the address of one more value, or 0.
  Room,
  /// Two lists and their stride to a new list, or 0.
  Join,
  /// List, from, to and stride to a new list, or 0.
  Part,
  /// List, and the fault that is set if a value is no number.
  SortInt,
  SortFloat,
  FloorMod,
  /// These take two numbers, and the fault that is set if the result needs more
  /// than 64 bits.
  FloorDiv,
  Add,
  Sub,
  Mul,
}

pub struct Body {
  pub takes: Vec<ValType>,
  pub gives: Vec<ValType>,
  pub locals: Vec<ValType>,
  pub ops: Vec<Step>,
}

/// Numbers of the globals of a module.
pub const FAILED: u32 = 0;
pub const STEPS_LEFT: u32 = 1;
/// First free byte of the memory.
pub const HEAP: u32 = 2;
/// Thing whose in_order key is being read, or -1 outside a key.
pub const ORDERING: u32 = 3;
/// Most bytes of the values of one list, more than any module has. Beyond it,
/// an address could begin again at zero.
const LARGEST: i64 = 1 << 31;

const PAGE: i32 = 65_536;

/// Where a list keeps its count, its room and its values.
pub const COUNT: u64 = 0;
pub const HAS: u64 = 4;
pub const VALUES: u64 = 8;

pub const fn at(offset: u64, align: u32) -> MemArg {
  MemArg {
    offset,
    align,
    target: wasm_encoder::MemArgTarget::Memory(0),
    ordering: None,
  }
}

impl Helper {
  pub const fn name(self) -> &'static str {
    match self {
      Self::Alloc => "alloc",
      Self::New => "new_list",
      Self::Room => "one_more",
      Self::Join => "join_lists",
      Self::Part => "part_of_list",
      Self::SortInt | Self::SortFloat => "sort",
      Self::FloorDiv => "floor_div",
      Self::FloorMod => "floor_mod",
      Self::Add => "add",
      Self::Sub => "subtract",
      Self::Mul => "multiply",
    }
  }

  /// Other helpers that this one calls.
  pub const fn needs(self) -> &'static [Self] {
    match self {
      Self::New | Self::Room => &[Self::Alloc],
      Self::Join | Self::Part => &[Self::New],
      _ => &[],
    }
  }

  pub fn body(self) -> Body {
    let (int, long) = (ValType::I32, ValType::I64);
    let body = |takes: &[ValType], gives: &[ValType], locals: &[ValType], ops: Vec<W<'static>>| Body {
      takes: takes.to_vec(),
      gives: gives.to_vec(),
      locals: locals.to_vec(),
      ops: ops.into_iter().map(Step::W).collect(),
    };
    match self {
      Self::Alloc => body(&[int], &[int], &[int, int], alloc()),
      Self::New => new(),
      Self::Room => room(),
      Self::Join => join(),
      Self::Part => part(),
      Self::SortInt => sort(long),
      Self::SortFloat => sort(ValType::F64),
      Self::FloorDiv => body(&[long, long, int], &[long], &[long], floor_div()),
      Self::FloorMod => body(&[long, long], &[long], &[long], floor_mod()),
      Self::Add => body(&[long, long, int], &[long], &[long], add_or_sub(true)),
      Self::Sub => body(&[long, long, int], &[long], &[long], add_or_sub(false)),
      Self::Mul => body(&[long, long, int], &[long], &[long], mul()),
    }
  }
}

const fn get(local: u32) -> W<'static> {
  W::LocalGet(local)
}

const fn set(local: u32) -> W<'static> {
  W::LocalSet(local)
}

const fn load(offset: u64) -> W<'static> {
  W::I32Load(at(offset, 2))
}

const fn store(offset: u64) -> W<'static> {
  W::I32Store(at(offset, 2))
}

fn body(takes: &[ValType], gives: &[ValType], locals: &[ValType], ops: Vec<Step>) -> Body {
  Body {
    takes: takes.to_vec(),
    gives: gives.to_vec(),
    locals: locals.to_vec(),
    ops,
  }
}

/// Instructions and calls of helpers side by side.
macro_rules! ops {
  ($($op:expr),* $(,)?) => { vec![$(Step::from($op)),*] };
}

impl From<W<'static>> for Step {
  fn from(op: W<'static>) -> Self {
    Self::W(op)
  }
}

impl From<Helper> for Step {
  fn from(helper: Helper) -> Self {
    Self::Help(helper)
  }
}

fn alloc() -> Vec<W<'static>> {
  vec![
    W::GlobalGet(HEAP),
    W::LocalTee(1),
    get(0),
    W::I32Add,
    W::LocalTee(2),
    W::MemorySize(0),
    W::I32Const(16),
    W::I32Shl,
    W::I32GtU,
    W::If(BlockType::Empty),
    // As many more pages as are missing.
    get(2),
    W::MemorySize(0),
    W::I32Const(16),
    W::I32Shl,
    W::I32Sub,
    W::I32Const(PAGE - 1),
    W::I32Add,
    W::I32Const(16),
    W::I32ShrU,
    W::MemoryGrow(0),
    W::I32Const(-1),
    W::I32Eq,
    W::If(BlockType::Empty),
    W::I32Const(0),
    W::Return,
    W::End,
    W::End,
    get(2),
    W::GlobalSet(HEAP),
    get(1),
  ]
}

/// Return 0 if the address in this local is 0.
fn or_none(local: u32) -> [W<'static>; 6] {
  [
    get(local),
    W::I32Eqz,
    W::If(BlockType::Empty),
    W::I32Const(0),
    W::Return,
    W::End,
  ]
}

fn new() -> Body {
  // 0 room, 1 stride, 2 list
  let mut ops = ops![
    get(0),
    W::I64ExtendI32U,
    get(1),
    W::I64ExtendI32U,
    W::I64Mul,
    W::I64Const(LARGEST),
    W::I64GtU,
    W::If(BlockType::Empty),
    W::I32Const(0),
    W::Return,
    W::End,
    get(0),
    get(1),
    W::I32Mul,
    W::I32Const(16),
    W::I32Add,
    Helper::Alloc,
    set(2),
  ];
  ops.extend(or_none(2).map(Step::W));
  ops.extend(ops![
    get(2),
    W::I32Const(0),
    store(COUNT),
    get(2),
    get(0),
    store(HAS),
    get(2),
    get(2),
    W::I32Const(16),
    W::I32Add,
    store(VALUES),
    get(2),
  ]);
  body(&[ValType::I32; 2], &[ValType::I32], &[ValType::I32], ops)
}

fn room() -> Body {
  // 0 list, 1 stride, 2 count, 3 new room, 4 new values
  let mut ops = ops![
    get(0),
    load(COUNT),
    W::LocalTee(2),
    get(0),
    load(HAS),
    W::I32Eq,
    W::If(BlockType::Empty),
    get(2),
    W::I32Const(1),
    W::I32Shl,
    W::I32Const(4),
    W::I32Add,
    W::LocalTee(3),
    W::I64ExtendI32U,
    get(1),
    W::I64ExtendI32U,
    W::I64Mul,
    W::I64Const(LARGEST),
    W::I64GtU,
    W::If(BlockType::Empty),
    W::I32Const(0),
    W::Return,
    W::End,
    get(3),
    get(1),
    W::I32Mul,
    Helper::Alloc,
    set(4),
  ];
  ops.extend(or_none(4).map(Step::W));
  ops.extend(ops![
    get(4),
    get(0),
    load(VALUES),
    get(2),
    get(1),
    W::I32Mul,
    W::MemoryCopy { src_mem: 0, dst_mem: 0 },
    get(0),
    get(3),
    store(HAS),
    get(0),
    get(4),
    store(VALUES),
    W::End,
    get(0),
    get(2),
    W::I32Const(1),
    W::I32Add,
    store(COUNT),
    get(0),
    load(VALUES),
    get(2),
    get(1),
    W::I32Mul,
    W::I32Add,
  ]);
  body(&[ValType::I32; 2], &[ValType::I32], &[ValType::I32; 3], ops)
}

fn join() -> Body {
  // 0 and 1 lists, 2 stride, 3 new list
  let mut ops = ops![
    get(0),
    load(COUNT),
    get(1),
    load(COUNT),
    W::I32Add,
    get(2),
    Helper::New,
    set(3),
  ];
  ops.extend(or_none(3).map(Step::W));
  ops.extend(ops![
    get(3),
    get(3),
    load(HAS),
    store(COUNT),
    get(3),
    load(VALUES),
    get(0),
    load(VALUES),
    get(0),
    load(COUNT),
    get(2),
    W::I32Mul,
    W::MemoryCopy { src_mem: 0, dst_mem: 0 },
    get(3),
    load(VALUES),
    get(0),
    load(COUNT),
    get(2),
    W::I32Mul,
    W::I32Add,
    get(1),
    load(VALUES),
    get(1),
    load(COUNT),
    get(2),
    W::I32Mul,
    W::MemoryCopy { src_mem: 0, dst_mem: 0 },
    get(3),
  ]);
  body(&[ValType::I32; 3], &[ValType::I32], &[ValType::I32], ops)
}

fn part() -> Body {
  // 0 list, 1 from, 2 to, 3 stride, 4 count of the list, 5 new count, 6 new
  // list
  let mut ops = ops![get(0), load(COUNT), W::I64ExtendI32U, set(4)];
  for end in [1, 2] {
    // Below 0 counts from the end, and nothing lies outside.
    ops.extend(ops![
      get(end),
      W::I64Const(0),
      W::I64LtS,
      W::If(BlockType::Empty),
      get(end),
      get(4),
      W::I64Add,
      W::LocalTee(end),
      W::I64Const(0),
      get(end),
      W::I64Const(0),
      W::I64GeS,
      W::Select,
      set(end),
      W::End,
      get(end),
      get(4),
      get(end),
      get(4),
      W::I64LtS,
      W::Select,
      set(end),
    ]);
  }
  ops.extend(ops![
    get(2),
    get(1),
    W::I64Sub,
    W::I32WrapI64,
    W::I32Const(0),
    get(2),
    get(1),
    W::I64GtS,
    W::Select,
    W::LocalTee(5),
    get(3),
    Helper::New,
    set(6),
  ]);
  ops.extend(or_none(6).map(Step::W));
  ops.extend(ops![
    get(6),
    get(5),
    store(COUNT),
    get(6),
    load(VALUES),
    get(0),
    load(VALUES),
    get(1),
    W::I32WrapI64,
    get(3),
    W::I32Mul,
    W::I32Add,
    get(5),
    get(3),
    W::I32Mul,
    W::MemoryCopy { src_mem: 0, dst_mem: 0 },
    get(6),
  ]);
  let (int, long) = (ValType::I32, ValType::I64);
  body(&[int, long, long, int], &[int], &[long, int, int], ops)
}

/// Put each value before the larger ones that come before it. Equal ones keep
/// their order. The caller pays for the steps.
fn sort(kind: ValType) -> Body {
  // 0 list, 1 fault, 2 next one, 3 where it goes, 4 end of the values, 5 value
  let (load8, store8, less, not_equal) = if kind == ValType::I64 {
    (W::I64Load(at(0, 3)), W::I64Store(at(0, 3)), W::I64LtS, W::I64Ne)
  } else {
    (W::F64Load(at(0, 3)), W::F64Store(at(0, 3)), W::F64Lt, W::F64Ne)
  };
  let before = |local: u32| [get(local), W::I32Const(8), W::I32Sub];
  let mut ops = ops![
    get(0),
    load(VALUES),
    W::LocalTee(2),
    get(0),
    load(COUNT),
    W::I32Const(3),
    W::I32Shl,
    W::I32Add,
    set(4),
    W::Block(BlockType::Empty),
    W::Loop(BlockType::Empty),
    get(2),
    get(4),
    W::I32GeU,
    W::BrIf(1),
    get(2),
    load8.clone(),
    W::LocalTee(5),
    get(5),
    not_equal,
    W::If(BlockType::Empty),
    get(1),
    W::GlobalSet(FAILED),
    W::Return,
    W::End,
    get(2),
    set(3),
    W::Block(BlockType::Empty),
    W::Loop(BlockType::Empty),
    get(3),
    get(0),
    load(VALUES),
    W::I32Eq,
    W::BrIf(1),
    get(5),
  ];
  ops.extend(before(3).map(Step::W));
  ops.extend(ops![load8.clone(), less, W::I32Eqz, W::BrIf(1), get(3)]);
  ops.extend(before(3).map(Step::W));
  ops.extend(ops![load8, store8.clone()]);
  ops.extend(before(3).map(Step::W));
  ops.extend(ops![
    set(3),
    W::Br(0),
    W::End,
    W::End,
    get(3),
    get(5),
    store8,
    get(2),
    W::I32Const(8),
    W::I32Add,
    set(2),
    W::Br(0),
    W::End,
    W::End,
  ]);
  let int = ValType::I32;
  body(&[int, int], &[], &[int, int, int, kind], ops)
}

/// `a // b` as in Python: down, not toward 0. `b` is not 0.
fn floor_div() -> Vec<W<'static>> {
  vec![
    // The smallest number divided by -1 is too large, and would trap.
    get(0),
    W::I64Const(i64::MIN),
    W::I64Eq,
    get(1),
    W::I64Const(-1),
    W::I64Eq,
    W::I32And,
    W::If(BlockType::Empty),
    get(2),
    W::GlobalSet(FAILED),
    W::I64Const(0),
    W::Return,
    W::End,
    get(0),
    get(1),
    W::I64DivS,
    // One less if there is a rest and the signs differ.
    get(0),
    get(1),
    W::I64RemS,
    W::LocalTee(3),
    W::I64Const(0),
    W::I64Ne,
    get(3),
    get(1),
    W::I64Xor,
    W::I64Const(0),
    W::I64LtS,
    W::I32And,
    W::I64ExtendI32U,
    W::I64Sub,
  ]
}

/// `a % b` as in Python: with the sign of `b`. `b` is not 0.
fn floor_mod() -> Vec<W<'static>> {
  vec![
    get(0),
    get(1),
    W::I64RemS,
    W::LocalTee(2),
    get(1),
    W::I64Const(0),
    get(2),
    W::I64Const(0),
    W::I64Ne,
    get(2),
    get(1),
    W::I64Xor,
    W::I64Const(0),
    W::I64LtS,
    W::I32And,
    W::Select,
    W::I64Add,
  ]
}

/// The end of the three below: set the fault if the condition holds, and give
/// the result.
fn or_fault() -> [W<'static>; 5] {
  [W::If(BlockType::Empty), get(2), W::GlobalSet(FAILED), W::End, get(3)]
}

fn add_or_sub(add: bool) -> Vec<W<'static>> {
  let mut ops = vec![
    get(0),
    get(1),
    if add { W::I64Add } else { W::I64Sub },
    set(3),
    // The sign is wrong: both had the other one, or for `-` the first had it
    // and the second had not.
    get(0),
    get(3),
    W::I64Xor,
  ];
  ops.extend(if add {
    [get(1), get(3), W::I64Xor]
  } else {
    [get(0), get(1), W::I64Xor]
  });
  ops.extend([W::I64And, W::I64Const(0), W::I64LtS]);
  ops.extend(or_fault());
  ops
}

fn mul() -> Vec<W<'static>> {
  let mut ops = vec![
    get(0),
    get(1),
    W::I64Mul,
    set(3),
    // Small enough for certain: both fit into 32 bits.
    get(0),
    W::I32WrapI64,
    W::I64ExtendI32S,
    get(0),
    W::I64Eq,
    get(1),
    W::I32WrapI64,
    W::I64ExtendI32S,
    get(1),
    W::I64Eq,
    W::I32And,
    W::If(BlockType::Empty),
    get(3),
    W::Return,
    W::End,
    get(0),
    W::I64Eqz,
    W::If(BlockType::Empty),
    get(3),
    W::Return,
    W::End,
    // -1 times the smallest number would trap when it is divided again.
    get(0),
    W::I64Const(-1),
    W::I64Eq,
    W::If(BlockType::Result(ValType::I32)),
    get(1),
    W::I64Const(i64::MIN),
    W::I64Eq,
    W::Else,
    get(3),
    get(0),
    W::I64DivS,
    get(1),
    W::I64Ne,
    W::End,
  ];
  ops.extend(or_fault());
  ops
}
