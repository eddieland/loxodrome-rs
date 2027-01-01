//! The steps of the code, and functions that a module brings along to ask the
//! core for links and to say what is missing.
//!
//! What a call gave lies at a fixed place at the start of the memory, so the
//! host needs no words of its own.

use serde_json::Value;
use wasm_encoder::{BlockType, Instruction as W, ValType};

use crate::ast::Span;
pub use crate::helpers::{COUNT, FAILED, HEAP, Helper, STEPS_LEFT, VALUES, at};
use crate::words::{number, reason};

/// Quantity, unit symbol and factor of a source number.
pub type LiteralUnit = (String, String, f64);

/// One step of the code. Numbers of functions and globals are filled in at the
/// end.
#[derive(Debug, Clone)]
pub enum Op {
  W(W<'static>),
  Word(usize),
  Function(usize),
  /// A measurement of the schema.
  Measure(usize),
  Help(Helper),
  Own(Own),
  /// Number of a property on the map that is judged.
  Property(usize),
  /// A bit for each table that a kind covers.
  Covers(usize),
  /// Number of a text on the map that is judged.
  Text(usize),
  /// No instruction: the next ones belong to this line. See `lines.rs`.
  At(Span),
  /// A nonzero marker on this measurement. For explain it identifies
  /// the constructor, even when the rule returns a stored measurement.
  Measured(Span),
  /// Before emit, copy the constructor (or failure) site for an explanation.
  Mark(Option<u32>),
  /// The next constant is an author's number. The quantity constructor
  /// fills in its units when folding the conversion into the constant.
  /// The flag marks file constants. Optional drawing advice is separate
  /// from the literal that the coverage checker may edit.
  Literal(Span, f64, Option<Box<LiteralUnit>>, bool, Option<Box<Value>>),
}

impl From<W<'static>> for Op {
  fn from(op: W<'static>) -> Self {
    Self::W(op)
  }
}

/// Where the last instruction is, if there is one.
pub fn last(ops: &[Op]) -> Option<usize> {
  ops.iter().rposition(|op| !matches!(op, Op::At(_) | Op::Literal(..)))
}

pub struct Body {
  pub takes: Vec<ValType>,
  pub gives: Vec<ValType>,
  pub locals: Vec<ValType>,
  pub ops: Vec<Op>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Own {
  /// Fault, reason, what it is about, a number for that, and the property.
  Miss,
  /// Thing, number of a property, its place in the module, least count, tables,
  /// fault. Gives a list, 0 after a failure.
  Links,
  /// Thing, number, place, whether there can be none, tables, fault. Gives the
  /// thing there, -1 for none.
  One,
  /// Thing to a list of its places, 0 without memory.
  Places,
  /// To a whole number, half away from zero.
  Whole,
}

/// Where the result of a call lies.
pub const VALUE: u64 = 16;
pub const PLACE: u64 = 24;
pub const SHOWN: u64 = 28;
pub const REASON: u64 = 32;
pub const ABOUT: u64 = 36;
pub const SUBJECT: u64 = 40;
pub const PROPERTY: u64 = 44;
/// In what `Measured(…)` makes: whether it is something, and where the place
/// lies. The value and the list of shown places follow.
pub const IS: u64 = 0;
/// Plain answers carry their return code independently of the debug location.
pub const STATUS: u64 = 32;
pub const MEASURED_AT: u64 = 4;
/// The judged handle for comparisons inside list operations.
pub const FIRST: u64 = 60;
/// First address that is handed out.
pub const START: i32 = 64;

/// What a gap is about: a text, a thing, or a
/// property of a thing.
pub const ABOUT_TEXT: i32 = 0;
pub const ABOUT_THING: i32 = 1;
pub const ABOUT_PROPERTY: i32 = 2;

const fn get(local: u32) -> Op {
  Op::W(W::LocalGet(local))
}
const fn set(local: u32) -> Op {
  Op::W(W::LocalSet(local))
}
const fn int(value: i32) -> Op {
  Op::W(W::I32Const(value))
}
fn word(name: &str) -> Op {
  Op::Word(number(name))
}

macro_rules! ops {
  ($($op:expr),* $(,)?) => { vec![$(Op::from($op)),*] };
}

/// Say what is missing, and return 0.
fn miss(code: u32, why: &str, about: i32, subject: Op, property: Op) -> Vec<Op> {
  ops![
    get(code),
    int(reason(why)),
    int(about),
    subject,
    property,
    Op::Own(Own::Miss),
    int(0),
    W::Return,
  ]
}

/// Whether the table of the thing in a local is among some.
pub fn covered(thing: u32, tables: u32, kind: u32) -> Vec<Op> {
  ops![
    get(thing),
    word("kind"),
    W::LocalTee(kind),
    int(0),
    W::I32GeS,
    get(tables),
    get(kind),
    W::I64ExtendI32U,
    W::I64ShrU,
    W::I32WrapI64,
    W::I32And,
  ]
}

impl Own {
  pub const fn name(self) -> &'static str {
    match self {
      Self::Miss => "missing",
      Self::Links => "links",
      Self::One => "link",
      Self::Places => "places",
      Self::Whole => "whole",
    }
  }

  pub fn body(self) -> Body {
    let (i, l, f) = (ValType::I32, ValType::I64, ValType::F64);
    let body = |takes: &[ValType], gives: &[ValType], locals: &[ValType], ops| Body {
      takes: takes.to_vec(),
      gives: gives.to_vec(),
      locals: locals.to_vec(),
      ops,
    };
    match self {
      Self::Miss => {
        let mut ops = Vec::new();
        for (local, to) in [(1, REASON), (2, ABOUT), (3, SUBJECT), (4, PROPERTY)] {
          ops.extend([int(0), get(local), Op::W(W::I32Store(at(to, 2)))]);
        }
        ops.extend([get(0), Op::W(W::GlobalSet(FAILED))]);
        body(&[i; 5], &[], &[], ops)
      }
      Self::Links => body(&[i, i, i, i, l, i], &[i], &[i; 5], links()),
      Self::One => body(&[i, i, i, i, l, i], &[i], &[i; 3], one()),
      Self::Places => {
        let mut ops = ops![get(0), word("position_count"), set(1)];
        ops.extend(gather(&[get(0), get(3), word("place_on")]));
        body(&[i], &[i], &[i; 3], ops)
      }
      Self::Whole => body(&[f], &[f], &[f], whole()),
    }
  }
}

/// Locals: 6 count, 7 list, 8 index, 9 target, 10 kind.
fn links() -> Vec<Op> {
  let mut ops = ops![
    get(0),
    get(1),
    word("link_count"),
    W::LocalTee(6),
    get(3),
    W::I32LtS,
    W::If(BlockType::Empty)
  ];
  ops.extend(miss(5, "missing_link", ABOUT_PROPERTY, get(0), get(2)));
  ops.extend(ops![
    W::End,
    // At least 0 are wanted, so there are not fewer.
    get(6),
    int(8),
    Op::Help(Helper::New),
    W::LocalTee(7),
    W::I32Eqz,
    W::If(BlockType::Empty),
    int(0),
    W::Return,
    W::End,
    get(7),
    get(6),
    W::I32Store(at(COUNT, 2)),
    W::Block(BlockType::Empty),
    W::Loop(BlockType::Empty),
    get(8),
    get(6),
    W::I32GeU,
    W::BrIf(1),
    get(0),
    get(1),
    get(8),
    word("link_at"),
    set(9),
  ]);
  ops.extend(covered(9, 4, 10));
  ops.extend(ops![W::I32Eqz, W::If(BlockType::Empty)]);
  ops.extend(miss(5, "missing_thing", ABOUT_THING, get(9), int(0)));
  ops.extend(ops![
    W::End,
    get(7),
    get(8),
    int(3),
    W::I32Shl,
    W::I32Add,
    get(9),
    // The values of a new list lie right behind it.
    W::I32Store(at(16, 2)),
    get(8),
    int(1),
    W::I32Add,
    set(8),
    W::Br(0),
    W::End,
    W::End,
    get(7),
  ]);
  ops
}

/// Locals: 6 count, 7 target, 8 kind.
fn one() -> Vec<Op> {
  let mut ops = ops![
    get(0),
    get(1),
    word("link_count"),
    W::LocalTee(6),
    int(1),
    W::I32LtS,
    W::If(BlockType::Empty),
    get(6),
    W::I32Eqz,
    get(3),
    W::I32And,
    W::If(BlockType::Empty),
    int(-1),
    W::Return,
    W::End,
  ];
  ops.extend(miss(5, "missing_link", ABOUT_PROPERTY, get(0), get(2)));
  ops.extend(ops![W::End, get(0), get(1), int(0), word("link_at"), set(7)]);
  ops.extend(covered(7, 4, 8));
  ops.extend(ops![W::I32Eqz, W::If(BlockType::Empty)]);
  ops.extend(miss(5, "missing_thing", ABOUT_THING, get(7), int(0)));
  ops.extend(ops![W::End, get(7)]);
  ops
}

/// A list with one value for each number below the count, made by some steps.
/// Locals: 1 count, 2 list, 3 index.
fn gather(value: &[Op]) -> Vec<Op> {
  let mut ops = ops![
    get(1),
    int(8),
    Op::Help(Helper::New),
    W::LocalTee(2),
    W::I32Eqz,
    W::If(BlockType::Empty),
    int(0),
    W::Return,
    W::End,
    get(2),
    get(1),
    W::I32Store(at(COUNT, 2)),
    W::Block(BlockType::Empty),
    W::Loop(BlockType::Empty),
    get(3),
    get(1),
    W::I32GeU,
    W::BrIf(1),
    get(2),
    get(3),
    int(3),
    W::I32Shl,
    W::I32Add,
  ];
  ops.extend_from_slice(value);
  ops.extend(ops![
    W::I32Store(at(16, 2)),
    get(3),
    int(1),
    W::I32Add,
    set(3),
    W::Br(0),
    W::End,
    W::End,
    get(2),
  ]);
  ops
}

/// Local 1 is the number without its fraction.
fn whole() -> Vec<Op> {
  let float = |value: f64| W::F64Const(value.into());
  ops![
    get(0),
    W::F64Trunc,
    W::LocalTee(1),
    float(1.0),
    get(0),
    W::F64Copysign,
    float(0.0),
    get(0),
    get(1),
    W::F64Sub,
    W::F64Abs,
    float(0.5),
    W::F64Ge,
    W::Select,
    W::F64Add,
    // -0.0 becomes 0.0, since Python goes through a whole number.
    float(0.0),
    W::F64Add,
  ]
}
