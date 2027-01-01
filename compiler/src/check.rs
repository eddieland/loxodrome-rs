//! Gives every expression a type and writes the instructions for it.
//!
//! Every step that can go wrong is followed by a test that ends the call, so
//! the code never traps. What Python would answer with another value, such as a
//! number of more than 64 bits, ends the call too.

mod calls;
mod guide;
mod loops;
mod measures;
mod order;
mod reach;
mod script;
mod tables;
mod targets;
mod values;

use std::collections::{BTreeSet, HashMap, HashSet};

use loxodrome_digest::module::Fault;
use wasm_encoder::{BlockType, Ieee64, Instruction as W, ValType};

use crate::ast::{Do, Expr, Function, Kind, Span, Statement};
use crate::code::{ABOUT_TEXT, ABOUT_THING, Body as Made, FAILED, Helper, Op, Own, STEPS_LEFT, at as offset};
use crate::parse::SELF;
use crate::types::{Type, View};
use crate::words::{REASONS, number, reason};
use crate::world::{Item, Used, Word, World};
use crate::{Problem, hint};

type Done<T = ()> = Result<T, Problem>;
/// Names of what is known at a place: `x` has a value, and `x?` is not `None`.
type Facts = HashSet<String>;

/// A function ready to be written into a module.
pub struct Compiled {
  /// Its number in the [`World`].
  pub number: usize,
  pub body: Made,
}

/// A rule with types, before it is bytes.
pub struct Code {
  /// `judge` is the first.
  pub functions: Vec<Compiled>,
  pub order_subject: bool,
  pub checked_units: bool,
  /// Such a rule needs format 4.
  pub newer_units: bool,
  /// What `judge` takes: one kind, or two for a link.
  pub judges: Vec<Type>,
  /// Texts that the code names by number.
  pub texts: Vec<String>,
  /// Names of shown places, by number.
  pub labels: Vec<String>,
  /// Type of the limit.
  pub limit: Type,
  pub used: Used,
  pub measures: Vec<Measure>,
}

/// A measurement that a rule asks.
#[derive(Clone)]
pub struct Measure {
  /// The module that has it: that of the engine, or one for the schema.
  pub from: &'static str,
  /// Its number in the [`World`].
  number: usize,
  pub name: String,
  pub takes: Vec<ValType>,
  pub gives: ValType,
  pub at: Span,
}

/// A fault that is none: something is missing.
pub const MISSING: i32 = Fault::Missing as i32;
/// Operations whose domain depends on this input. Keep overflow, precision
/// loss and faulty measurements loud.
pub const ARITHMETIC: [i32; 2] = [Fault::Zero as i32, Fault::Root as i32];

#[derive(Clone)]
struct Signature {
  takes: Vec<Type>,
  gives: Type,
}

struct Shared<'a> {
  world: &'a World,
  checked_units: bool,
  /// It has a unit or an operation that 0.1.1 does not know.
  newer_units: bool,
  /// Type of the limit.
  limit: Type,
  numbers: &'a [crate::declare::Number],
  /// A function that `judge` reaches can give a dict a new key. Only then a
  /// loop looks whether its dict has grown, so other rules pay nothing for it.
  fills: bool,
  signatures: HashMap<usize, Signature>,
  /// Functions that are used, in the order in which they were first called.
  wanted: Vec<usize>,
  calls: HashMap<usize, BTreeSet<usize>>,
  texts: Vec<String>,
  labels: Vec<String>,
  used: Used,
  measures: Vec<Measure>,
  /// Expressions that may still be written. Constants are written out at each
  /// use, so a short file could ask for a very long module.
  left: usize,
}

impl Shared<'_> {
  fn new_units(&mut self) {
    (self.checked_units, self.newer_units) = (true, true);
  }

  /// What a function takes and gives. It is compiled later.
  fn signature(&mut self, number: usize) -> Done<Signature> {
    if let Some(known) = self.signatures.get(&number) {
      return Ok(known.clone());
    }
    let word = &self.world.functions[number];
    let function = &word.function;
    let Some(returns) = &function.returns else {
      return Err(Problem::new(
        function.at,
        format!("say what `{}` returns, such as `-> Length`", function.name),
      ));
    };
    let takes = function
      .parameters
      .iter()
      .map(|one| match (&one.kind.kind, &word.owner) {
        (Kind::Name(name), Some(owner)) if name == SELF => Ok(owner.clone()),
        _ => self.world.type_of(word.file, &one.kind),
      });
    let made = Signature {
      takes: takes.collect::<Done<_>>()?,
      gives: self.world.type_of(word.file, returns)?,
    };
    self.signatures.insert(number, made.clone());
    self.wanted.push(number);
    if word.file > 0 {
      self.used.words.push(number);
    }
    Ok(made)
  }
}

/// Functions of Python itself that a rule may call.
const BUILT_IN: [&str; 20] = [
  "abs",
  "all",
  "any",
  "bool",
  "enumerate",
  "float",
  "int",
  "len",
  "list",
  "max",
  "min",
  "print",
  "range",
  "reversed",
  "round",
  "sorted",
  "str",
  "sum",
  "tuple",
  "zip",
];
const BUDGET: usize = 300_000;
const NO_FORM: &str = "make this list with a loop and `append`, so that it is clear what it holds";
/// A module may have 50,000 for each function.
const MOST_LOCALS: usize = 40_000;

/// Compile `judge` of the first file, and everything that it calls.
///
/// # Errors
/// Returns the first [`Problem`]: a type that does not fit, a variable that may
/// have no value, or something that Python has and a compiled rule has not.
pub fn check(world: &World, limit: Type, numbers: &[crate::declare::Number]) -> Done<Code> {
  compile(world, limit, numbers, world.form != crate::plain::Form::Legacy, false)
}

fn compile(
  world: &World,
  limit: Type,
  numbers: &[crate::declare::Number],
  checked_units: bool,
  fills: bool,
) -> Done<Code> {
  let mut shared = Shared {
    world,
    checked_units,
    newer_units: false,
    limit,
    numbers,
    fills,
    signatures: HashMap::new(),
    wanted: Vec::new(),
    calls: HashMap::new(),
    texts: Vec::new(),
    labels: Vec::new(),
    used: Used::default(),
    measures: Vec::new(),
    left: BUDGET,
  };
  let of = |kind: &Type| matches!(kind, Type::Quantity(one) if crate::units::is_new(one.number));
  if of(&shared.limit) || numbers.iter().any(|one| of(&one.kind)) {
    shared.new_units();
  }
  let judge = world.rule()?;
  let signature = shared.signature(judge)?;
  let (at, name) = (
    world.functions[judge].function.at,
    &world.functions[judge].function.name,
  );
  let things = signature.takes.iter().all(|one| matches!(one, Type::Thing(_)));
  if !things || !(1..=2).contains(&signature.takes.len()) {
    return Err(Problem::new(
      at,
      format!("`{name}` takes a thing, or both ends of a link"),
    ));
  }
  if signature.gives != Type::Measured {
    return Err(Problem::new(at, format!("`{name}` returns `Measured`")));
  }
  let mut functions = Vec::new();
  while let Some(&number) = shared.wanted.get(functions.len()) {
    let function = &world.functions[number].function;
    for default in function.parameters.iter().filter_map(|one| one.default.as_ref()) {
      constant(world, world.functions[number].file, default, "as a default")?;
    }
    functions.push(whole(&mut shared, number, function)?);
  }
  no_circle(world, &shared.calls)?;
  // An old import can be used in a new way, even in the last helper.
  // Re-emit earlier operations with guards too. A genuine legacy rule
  // keeps its original instructions and digest.
  // The same goes for loops before the first write to a dict.
  if (checked_units, fills) != (shared.checked_units, shared.fills) {
    return compile(world, shared.limit, numbers, shared.checked_units, shared.fills);
  }
  Ok(Code {
    functions,
    checked_units: shared.checked_units,
    newer_units: shared.newer_units,
    order_subject: shared.checked_units && world.orders,
    judges: signature.takes,
    texts: shared.texts,
    labels: shared.labels,
    limit: shared.limit,
    used: shared.used,
    measures: shared.measures,
  })
}

/// A function that calls itself could use up the stack.
fn no_circle(world: &World, calls: &HashMap<usize, BTreeSet<usize>>) -> Done {
  let mut left: BTreeSet<usize> = calls.keys().copied().collect();
  // Take away what calls nothing that is left, until nothing changes.
  loop {
    let free: Vec<usize> = left
      .iter()
      .copied()
      .filter(|one| calls[one].is_disjoint(&left))
      .collect();
    if free.is_empty() {
      break;
    }
    free.iter().for_each(|one| {
      left.remove(one);
    });
  }
  let Some(&first) = left.first() else { return Ok(()) };
  // Each one that is left calls another one that is left, so this comes to a
  // circle.
  let mut at = first;
  for _ in 0..left.len() {
    at = calls[&at]
      .iter()
      .copied()
      .find(|next| left.contains(next))
      .unwrap_or(at);
  }
  let word = &world.functions[at];
  let text = format!("`{}` calls itself. A compiled rule needs a loop here", word.shown());
  Err(Problem::new(word.function.at, text))
}

/// Outside of functions there are only values that nothing can change.
fn constant(world: &World, file: usize, value: &Expr, place: &str) -> Done {
  let mut wrong = None;
  value.walk(&mut |part| {
    // `mm(300)`, `Weight(1, "kg")` or `round(2.5)`. Any other function could
    // give a list, and Python would remember what comes into it.
    let unit = |name: &Expr| match &name.kind {
      Kind::Name(name) => match world.item(file, name) {
        Some(Item::Quantity(_) | Item::Unit(..)) => true,
        Some(Item::Known(name)) => ["sqrt", "ceil", "floor", "bearing", "Bearing"].contains(name),
        None => ["abs", "bool", "float", "int", "max", "min", "round"].contains(&name.as_str()),
        _ => false,
      },
      Kind::Attribute(class, word) if word == "zero" => {
        matches!(&class.kind, Kind::Name(q) if matches!(world.item(file, q), Some(Item::Quantity(_))))
      }
      _ => false,
    };
    if matches!(part.kind, Kind::DictEach(..)) && wrong.is_none() {
      wrong = Some((part.at, "write each table entry out in full"));
    }
    if fails(part) && wrong.is_none() {
      wrong = Some((part.at, "write the value itself here"));
    }
    let remembers = match &part.kind {
      Kind::Call(function, ..) => !unit(function),
      Kind::List(_) | Kind::Dict(_) | Kind::Each(_) => true,
      _ => false,
    };
    if remembers && wrong.is_none() {
      let text = "keep nothing from one thing to the next: the result would depend on their order";
      wrong = Some((part.at, text));
    }
  });
  wrong.map_or(Ok(()), |(at, text)| {
    let text = format!("{text}. So {place} write a number, a text or a tuple of them");
    Err(Problem::new(at, text))
  })
}

/// Whether this could fail: Python would then not even load the file.
fn fails(value: &Expr) -> bool {
  let Kind::Math("/" | "//" | "%", _, by) = &value.kind else {
    return false;
  };
  !matches!(by.kind, Kind::Int(by) if by != 0) && !matches!(by.kind, Kind::Float(by) if by != 0.0)
}

/// Compile a function. What `None` and `[]` hold shows only in later lines, so
/// it is read again until that is known.
fn whole(shared: &mut Shared<'_>, number: usize, function: &Function) -> Done<Compiled> {
  let mut hints = HashMap::new();
  let first = Body::function(shared, number, function, &mut hints, false);
  if hints.is_empty() {
    return first;
  }
  let mut before = hints.clone();
  for _ in 0..20 {
    before.clone_from(&hints);
    // Mistakes can come from what is not known yet.
    let _ = Body::function(shared, number, function, &mut hints, true);
    if hints == before {
      break;
    }
  }
  let made = Body::function(shared, number, function, &mut hints, false)?;
  if hints != before {
    let text = "the compiler cannot find out what each variable holds here. Does a list hold itself?";
    return Err(Problem::new(function.at, text));
  }
  Ok(made)
}

#[derive(Debug, Clone)]
struct Variable {
  kind: Type,
  slots: Vec<u32>,
  line: u32,
}

struct Body<'s, 'a> {
  shared: &'s mut Shared<'a>,
  number: usize,
  gives: Type,
  locals: Vec<ValType>,
  names: HashMap<String, Variable>,
  readings: HashMap<String, Option<targets::Expression>>,
  /// Names that get a value somewhere in the function. In Python they hide the
  /// names of the file in all its lines.
  own: HashSet<String>,
  /// Initialise each file-level table once per call, before any loop.
  tables: HashMap<usize, (Type, u32)>,
  initialise: Vec<Op>,
  /// `None` where no way leads.
  known: Option<Facts>,
  /// Types of variables that began as `None` or `[]`.
  hints: HashMap<String, Type>,
  /// Pass over mistakes, to learn types from the lines after them.
  lenient: bool,
  depth: u32,
  /// Depth of the blocks that `break` and `continue` leave.
  loops: Vec<(u32, u32)>,
  /// The file that the names of this line belong to.
  file: usize,
  /// Constants above this line can be used: all of them in a function.
  above: u32,
  /// How many constants are being worked out now, one for the other.
  constants: usize,
  /// Whether it is the default of a parameter.
  default: bool,
  /// What the next instructions are written for.
  at: Span,
}

/// Constants that can build on each other: each takes some of the stack.
const DEEPEST: usize = 20;

fn float(value: f64) -> Op {
  Op::W(W::F64Const(Ieee64::from(value)))
}

const fn get(local: u32) -> Op {
  Op::W(W::LocalGet(local))
}

const fn set(local: u32) -> Op {
  Op::W(W::LocalSet(local))
}

const fn tee(local: u32) -> Op {
  Op::W(W::LocalTee(local))
}

fn store(slots: &[u32], out: &mut Vec<Op>) {
  out.extend(slots.iter().rev().map(|&slot| set(slot)));
}

fn gets(slots: &[u32], out: &mut Vec<Op>) {
  out.extend(slots.iter().map(|&slot| get(slot)));
}

fn text_problem(at: Span) -> Problem {
  Problem::new(
    at,
    "compare two texts with `part in text`, `text.startswith(part)` or `text.endswith(part)`. Give one text without offsets",
  )
}

fn code(fault: Fault, at: Span) -> i32 {
  ((fault as i32) << 24) | ((at.file as i32 & 0xff) << 16) | (at.line as i32 & 0xffff)
}

/// Where the code of a function or of one round of a loop takes its steps.
struct Bill {
  asked: usize,
  taken: usize,
}

impl Bill {
  /// Now that the code is written: a step for each 16 instructions, and three
  /// for each word. So the steps bound the time of a call, whatever it does.
  fn settle(self, out: &mut [Op]) {
    let weight = |op: &Op| match op {
      Op::Word(_) | Op::Measure(_) => 48,
      Op::Help(_) => 16,
      // Each link pays for itself later.
      Op::Own(_) => 96,
      Op::At(_) | Op::Literal(..) => 0,
      _ => 1,
    };
    let all: i64 = out[self.taken..].iter().map(weight).sum();
    for at in [self.asked, self.taken] {
      out[at] = Op::W(W::I64Const(1 + all / 16));
    }
  }
}

/// We unpack tuples from the top of the stack, in reverse order. If a name
/// occurs twice, the first value would win where Python keeps the last.
fn distinct_names(all: &[Expr], at: Span) -> Done {
  let mut seen = HashSet::new();
  let mut found = None;
  all.iter().for_each(|target| {
    target.walk(&mut |part| {
      if let Kind::Name(name) = &part.kind
        && !seen.insert(name.clone())
      {
        found = Some(name.clone());
      }
    });
  });
  if let Some(name) = found {
    let text = format!("`{name}` is there twice. Give each value a different name");
    return Err(Problem::new(at, text));
  }
  Ok(())
}

impl<'s, 'a> Body<'s, 'a> {
  fn new(shared: &'s mut Shared<'a>, number: usize, gives: Type) -> Self {
    let Word { file, function, .. } = &shared.world.functions[number];
    let (file, at) = (*file, function.at);
    Self {
      shared,
      number,
      gives,
      locals: Vec::new(),
      names: HashMap::new(),
      readings: HashMap::new(),
      own: HashSet::new(),
      tables: HashMap::new(),
      initialise: Vec::new(),
      known: Some(Facts::new()),
      hints: HashMap::new(),
      lenient: false,
      depth: 0,
      loops: Vec::new(),
      file,
      above: u32::MAX,
      constants: 0,
      default: false,
      at,
    }
  }

  fn function(
    shared: &'s mut Shared<'a>,
    number: usize,
    function: &Function,
    hints: &mut HashMap<String, Type>,
    lenient: bool,
  ) -> Done<Compiled> {
    let Signature { takes, gives } = shared.signature(number)?;
    let mut body = Self::new(shared, number, gives.clone());
    body.hints.clone_from(hints);
    body.lenient = lenient;
    for (parameter, kind) in function.parameters.iter().zip(takes) {
      body.declare(&parameter.name, &kind, parameter.at.line);
      body.learn(parameter.name.clone());
    }
    let parameters = body.locals.len();
    // A drawing can follow a name only if it has a single plain definition
    // throughout the function. Comprehensions can also shadow such a name.
    let mut shadowed = HashSet::new();
    for statement in &function.body {
      statement.walk(
        &mut |expr| match &expr.kind {
          Kind::Each(each) | Kind::DictEach(_, each) => targets(&each.target, &mut shadowed),
          Kind::Fold(fold) => {
            targets(&fold.target, &mut shadowed);
            shadowed.insert(fold.so_far.clone());
          }
          Kind::Lambda(args, _) => shadowed.extend(args.iter().map(|(name, _)| name.clone())),
          _ => (),
        },
        &mut |target, _| {
          if let Kind::Name(name) = &target.kind
            && !body.hides(name)
          {
            body.readings.insert(name.clone(), None);
          } else {
            target.walk(&mut |part| {
              if let Kind::Name(name) = &part.kind {
                body.readings.remove(name);
              }
            });
          }
          targets(target, &mut body.own);
        },
      );
    }
    body.readings.retain(|name, _| !shadowed.contains(name));
    let mut ops = vec![Op::At(function.at)];
    let bill = body.pay(function.at, &mut ops);
    let start = ops.len();
    let done = body.block(&function.body, &mut ops);
    if !body.initialise.is_empty() {
      ops.splice(start..start, body.initialise.drain(..));
    }
    bill.settle(&mut ops);
    hints.clone_from(&body.hints);
    // A mistake can come from a list of which nobody knows what it holds.
    let unclear = |wrong: &Problem| wrong.text.contains(&Type::Unknown.shown()) || wrong.text == NO_FORM;
    if !lenient && done.as_ref().err().is_none_or(unclear) {
      body.all_known(function.at)?;
    }
    done?;
    if body.locals.len() > MOST_LOCALS {
      return Err(Problem::new(
        function.at,
        format!("`{}` is too long to be compiled", function.name),
      ));
    }
    if body.known.is_none() {
      ops.push(Op::W(W::Unreachable));
    } else if gives != Type::Nothing {
      return Err(Problem::new(
        function.at,
        format!("`{}` can come to its end without `return`", function.name),
      ));
    }
    Ok(Compiled {
      number,
      body: Made {
        takes: body.locals[..parameters].to_vec(),
        gives: gives.slots(),
        locals: body.locals[parameters..].to_vec(),
        ops,
      },
    })
  }

  /// A list of which nobody knows what it holds takes no room for its values.
  /// Under another name it could still have got some, so it may not stay so.
  fn all_known(&self, at: Span) -> Done {
    let open = self.hints.iter().filter(|(_, kind)| kind.has_unknown());
    let line = |name: &String| self.names.get(name).map_or(at.line, |variable| variable.line);
    let Some((name, _)) = open.min_by_key(|(name, _)| (line(name), *name)) else {
      return Ok(());
    };
    let at = Span {
      line: line(name),
      column: 1,
      length: 1,
      file: at.file,
    };
    let text = format!("say what the list `{name}` holds, such as `{name}: list[Length] = []`");
    Err(Problem::new(at, text))
  }

  // Variables and what is known.

  fn local(&mut self, kind: ValType) -> u32 {
    self.locals.push(kind);
    self.locals.len() as u32 - 1
  }

  fn slots(&mut self, kind: &Type) -> Vec<u32> {
    kind.slots().into_iter().map(|slot| self.local(slot)).collect()
  }

  /// Take a value from the stack into new locals.
  fn keep(&mut self, kind: &Type, out: &mut Vec<Op>) -> Vec<u32> {
    let slots = self.slots(kind);
    store(&slots, out);
    slots
  }

  fn declare(&mut self, name: &str, kind: &Type, line: u32) -> Variable {
    let kind = match self.hints.get(name) {
      Some(hint) if kind.fits(hint) => hint.clone(),
      _ => kind.clone(),
    };
    if kind.is_open() {
      // Read the function again once a later line has told the type.
      self.hints.entry(name.to_owned()).or_insert_with(|| kind.clone());
    }
    let slots = self.slots(&kind);
    let variable = Variable { kind, slots, line };
    self.names.insert(name.to_owned(), variable.clone());
    variable
  }

  /// Whether a name belongs to this function, with or without a value yet.
  fn hides(&self, name: &str) -> bool {
    self.names.contains_key(name) || self.own.contains(name)
  }

  /// Work out a value and keep it under a name that nobody can write. Returns
  /// what had this name before, for [`Self::release`].
  fn hold(&mut self, name: &str, value: &Expr, out: &mut Vec<Op>) -> Done<Option<Variable>> {
    let kind = self.value(value, out)?;
    let slots = self.keep(&kind, out);
    let line = value.at.line;
    self.learn(name.to_owned());
    Ok(self.names.insert(name.to_owned(), Variable { kind, slots, line }))
  }

  fn release(&mut self, name: &str, before: Option<Variable>) {
    match before {
      Some(variable) => self.names.insert(name.to_owned(), variable),
      None => self.names.remove(name),
    };
  }

  fn learn(&mut self, fact: String) {
    if let Some(known) = &mut self.known {
      known.insert(fact);
    }
  }

  fn learn_all(&mut self, facts: Facts) {
    if let Some(known) = &mut self.known {
      known.extend(facts);
    }
  }

  fn knows(&self, fact: &str) -> bool {
    self.known.as_ref().is_none_or(|known| known.contains(fact))
  }

  /// A variable gets another value: forget that it is not `None`.
  fn forget(&mut self, name: &str) {
    if let Some(known) = &mut self.known {
      known.retain(|fact| {
        let of = fact.strip_suffix('?').map(|path| path.split('.').next());
        of != Some(Some(name))
      });
    }
  }

  /// A loop can come back with any of its writes. A present value stays
  /// present if every write proves it. Its properties can still change.
  fn forget_stored(&mut self, body: &[Statement], target: Option<&Expr>) {
    let mut stored = HashSet::new();
    let mut nullable = HashSet::new();
    let mut record = |target: &Expr, present: bool| {
      targets(target, &mut stored);
      if !present {
        targets(target, &mut nullable);
      }
    };
    for statement in body {
      statement.walk(&mut |_| {}, &mut record);
    }
    if let Some(target) = target {
      record(target, false);
    }
    for name in stored {
      let fact = format!("{name}?");
      let stays = !nullable.contains(&name) && self.knows(&fact);
      self.forget(&name);
      if stays {
        self.learn(fact);
      }
    }
  }

  /// The name under which it is known that something is not `None`.
  fn path(&self, value: &Expr) -> Option<String> {
    // Nothing on the map changes during a call, so what a property said once
    // stays.
    fn name(body: &Body<'_, '_>, value: &Expr) -> Option<String> {
      match &value.kind {
        Kind::Name(name) if body.names.contains_key(name) => Some(name.clone()),
        Kind::Attribute(owner, word) => Some(format!("{}.{word}", name(body, owner)?)),
        _ => None,
      }
    }
    Some(format!("{}?", name(self, value)?))
  }

  // Ends of a call.

  /// End the call if the number on the stack is not 0.
  fn fail_if(&self, code: i32, out: &mut Vec<Op>) {
    out.push(Op::W(W::If(BlockType::Empty)));
    self.fail(code, out);
    out.push(Op::W(W::End));
  }

  fn fail(&self, code: i32, out: &mut Vec<Op>) {
    out.extend([Op::W(W::I32Const(code)), Op::W(W::GlobalSet(FAILED))]);
    self.leave(out);
  }

  /// End this function too if the one that it called has failed.
  fn pass_on(&self, out: &mut Vec<Op>) {
    out.extend([Op::W(W::GlobalGet(FAILED)), Op::W(W::If(BlockType::Empty))]);
    self.leave(out);
    out.push(Op::W(W::End));
  }

  /// Return without a value that means anything.
  fn leave(&self, out: &mut Vec<Op>) {
    zeros(&self.gives, out);
    out.push(Op::W(W::Return));
  }

  /// Take steps from the budget, as many as [`Bill::settle`] says later.
  fn pay(&self, at: Span, out: &mut Vec<Op>) -> Bill {
    let from = out.len();
    out.extend([Op::W(W::GlobalGet(STEPS_LEFT)), Op::W(W::I64Const(1)), Op::W(W::I64LtS)]);
    self.fail_if(code(Fault::Steps, at), out);
    let taken = out.len() + 1;
    out.extend([
      Op::W(W::GlobalGet(STEPS_LEFT)),
      Op::W(W::I64Const(1)),
      Op::W(W::I64Sub),
      Op::W(W::GlobalSet(STEPS_LEFT)),
    ]);
    Bill { asked: from + 1, taken }
  }

  /// Take as many steps as the 64-bit local says.
  fn pay_all(&self, steps: u32, at: Span, out: &mut Vec<Op>) {
    out.extend([get(steps), Op::W(W::GlobalGet(STEPS_LEFT)), Op::W(W::I64GtU)]);
    self.fail_if(code(Fault::Steps, at), out);
    out.extend([
      Op::W(W::GlobalGet(STEPS_LEFT)),
      get(steps),
      Op::W(W::I64Sub),
      Op::W(W::GlobalSet(STEPS_LEFT)),
    ]);
  }

  /// Prepay the maximum scan, including in a page without host fuel.
  fn text_test(&mut self, word: &str, at: Span, out: &mut Vec<Op>) {
    let cost = self.local(ValType::I64);
    out.extend([Op::W(W::I64Const(8192)), set(cost)]);
    self.pay_all(cost, at, out);
    out.push(Op::W(W::I32Const(-1)));
    Self::word(word, out);
  }

  /// Call a word of the core.
  fn word(name: &str, out: &mut Vec<Op>) {
    out.push(Op::Word(number(name)));
  }

  /// End the call because something is missing. `about` and `subject` say what.
  fn miss(&self, why: &str, about: i32, subject: Op, property: Op, at: Span, out: &mut Vec<Op>) {
    out.extend([
      Op::W(W::I32Const(code(Fault::Missing, at))),
      Op::W(W::I32Const(reason(why))),
      Op::W(W::I32Const(about)),
      subject,
      property,
      Op::Own(Own::Miss),
    ]);
    self.leave(out);
  }

  fn text(&mut self, text: &str) -> Op {
    let known = self.shared.texts.iter().position(|known| known == text);
    Op::Text(known.unwrap_or_else(|| {
      self.shared.texts.push(text.to_owned());
      self.shared.texts.len() - 1
    }))
  }

  /// Number of the name of a shown place.
  fn label(&mut self, name: &str) -> Op {
    let all = &mut self.shared.labels;
    let known = all.iter().position(|known| known == name);
    let number = known.unwrap_or_else(|| {
      all.push(name.to_owned());
      all.len() - 1
    });
    Op::W(W::I32Const(number as i32))
  }

  /// Place of a property in the module.
  fn used(&mut self, property: usize) -> usize {
    let all = &mut self.shared.used.properties;
    let known = all.iter().position(|known| *known == property);
    known.unwrap_or_else(|| {
      all.push(property);
      all.len() - 1
    })
  }

  /// The tables that a kind covers.
  fn covers(&mut self, kind: usize) -> Op {
    let all = &mut self.shared.used.kinds;
    let known = all.iter().position(|known| *known == kind);
    Op::Covers(known.unwrap_or_else(|| {
      all.push(kind);
      all.len() - 1
    }))
  }

  /// What a unit counts in the base unit. The module remembers it, to see
  /// whether the schema still says so.
  fn factor(&mut self, quantity: usize, unit: &Expr) -> Done<f64> {
    let known = &self.shared.world.quantities[quantity];
    let names = || known.units.iter().map(|one| one.0.as_str());
    let name = match &unit.kind {
      Kind::Text(name) => name.as_str(),
      Kind::Name(word) if let Some(Item::Unit(q, symbol, _)) = self.item(word) => {
        if *q != quantity {
          let of = &self.shared.world.quantities[*q].name;
          let message = if *of == known.name {
            format!("the schema's {of} and the built-in {of} cannot mix")
          } else {
            format!("{word} measures {of}, not {}", known.name)
          };
          return Err(Problem::new(unit.at, message));
        }
        let symbol = *symbol;
        self.shared.new_units();
        symbol
      }
      _ => {
        return Err(Problem::new(
          unit.at,
          "write the unit in quotes or use an imported unit",
        ));
      }
    };
    if crate::units::is_new(quantity) {
      self.shared.new_units();
    }
    let Some((name, factor)) = known.units.iter().find(|one| one.0 == *name) else {
      let known = names().collect::<Vec<_>>().join(", ");
      let text = format!(
        "{} has no unit {name:?}. It has: {known}",
        self.shared.world.quantities[quantity].name
      );
      return Err(Problem::new(unit.at, text));
    };
    let one = (quantity, name.clone(), *factor);
    if !self.shared.used.units.contains(&one) {
      self.shared.used.units.push(one);
    }
    Ok(*factor)
  }

  /// Call a helper that gives an address, or 0 if there is no memory left.
  fn help(&mut self, helper: Helper, at: Span, out: &mut Vec<Op>) -> u32 {
    let address = self.local(ValType::I32);
    out.extend([Op::Help(helper), tee(address), Op::W(W::I32Eqz)]);
    self.fail_if(code(Fault::Memory, at), out);
    address
  }

  /// Load a value that lies some bytes behind an address.
  fn load(address: u32, from: i32, kind: &Type, out: &mut Vec<Op>) {
    for (part, slot) in kind.slots().into_iter().enumerate() {
      let at = from as u64 + 8 * part as u64;
      out.push(get(address));
      out.push(Op::W(match slot {
        ValType::I64 => W::I64Load(offset(at, 3)),
        ValType::F64 => W::F64Load(offset(at, 3)),
        _ => W::I32Load(offset(at, 2)),
      }));
    }
  }

  /// Store a value from locals some bytes behind an address.
  fn save(address: u32, from: i32, kind: &Type, slots: &[u32], out: &mut Vec<Op>) {
    for (part, (kind, &slot)) in kind.slots().into_iter().zip(slots).enumerate() {
      let at = from as u64 + 8 * part as u64;
      out.extend([get(address), get(slot)]);
      out.push(Op::W(match kind {
        ValType::I64 => W::I64Store(offset(at, 3)),
        ValType::F64 => W::F64Store(offset(at, 3)),
        _ => W::I32Store(offset(at, 2)),
      }));
    }
  }

  // Statements.

  fn block(&mut self, body: &[Statement], out: &mut Vec<Op>) -> Done {
    for statement in body {
      // Python never comes to the lines after this one.
      if self.known.is_none() {
        break;
      }
      let (depth, loops) = (self.depth, self.loops.len());
      let around = std::mem::replace(&mut self.at, statement.at);
      out.push(Op::At(statement.at));
      let done = self.statement(statement, out);
      // The end of a loop belongs to its head, and not to the last line in it.
      self.at = around;
      out.push(Op::At(around));
      if self.lenient && done.is_err() {
        self.depth = depth;
        self.loops.truncate(loops);
      } else {
        done?;
      }
    }
    Ok(())
  }

  /// The condition of `if` or `while`. With a mistake in it, the lines below
  /// can still tell types.
  fn asks(&mut self, condition: &Expr, out: &mut Vec<Op>) -> Done<(Facts, Facts)> {
    let depth = self.depth;
    // What is known is copied for each branch.
    let copies = self.known.as_ref().map_or(0, HashSet::len) / 16;
    self.shared.left = self.shared.left.saturating_sub(copies);
    let done = self.truth(condition, false, out);
    if self.lenient && done.is_err() {
      self.depth = depth;
      return Ok(Default::default());
    }
    done
  }

  fn statement(&mut self, statement: &Statement, out: &mut Vec<Op>) -> Done {
    let at = statement.at;
    match &statement.kind {
      // A text that says what a function does.
      Do::Pass
      | Do::Expr(Expr {
        kind: Kind::Text(_), ..
      }) => {}
      Do::Expr(Expr {
        kind: Kind::Star(_) | Kind::Lambda(..),
        at,
      }) => return Err(Problem::new(*at, "this line does nothing with its value")),
      Do::Assign(target, kind, value) => {
        self.assign(target, kind.as_ref(), value, out)?;
        if self.depth == 0
          && let Kind::Name(name) = &target.kind
          && self.readings.contains_key(name)
        {
          self.readings.insert(name.clone(), self.expression(value));
        }
      }
      Do::SetPresent(target, value) => {
        let got = self.value(value, out)?;
        if matches!(got, Type::Maybe(_) | Type::Nothing) {
          return Err(Problem::new(
            value.at,
            "this value can be absent. Check it with `if (value == null) …` before assigning it",
          ));
        }
        self.unpack(target, &got, out)?;
      }
      Do::Change(target, sign, value) => self.change(target, sign, value, out)?,
      Do::Expr(value) => {
        let Kind::Call(function, ..) = &value.kind else {
          return Err(Problem::new(value.at, "this line does nothing with its value"));
        };
        if matches!(&function.kind, Kind::Name(name) if name == "Measured") {
          return Err(Problem::new(value.at, "this value is lost. Write `return` before it"));
        }
        let kind = self.value(value, out)?;
        kind.slots().iter().for_each(|_| out.push(Op::W(W::Drop)));
      }
      Do::Return(value) => {
        let gives = self.gives.clone();
        match value {
          Some(value) => self.fitting(value, &gives, "this function returns", out)?,
          None if gives == Type::Nothing => {}
          None if matches!(gives, Type::Maybe(_)) => zeros(&gives, out),
          None => return Err(Problem::new(at, format!("return a value: {}", gives.shown()))),
        }
        if gives == Type::Measured && self.shared.world.rule().ok() == Some(self.number) {
          let address = self.local(ValType::I32);
          out.push(tee(address));
          self.send_bound(address, at, out);
        }
        out.push(Op::W(W::Return));
        self.known = None;
      }
      Do::Raise(what) => self.raise(what, out)?,
      Do::If(cases, other) => self.choose(cases, other.as_deref(), out)?,
      Do::While(condition, body) => self.repeat(condition, body, at, out)?,
      Do::For(target, list, body) => self.go_through(target, list, body, out)?,
      Do::Break | Do::Continue => {
        let Some(&(end, next)) = self.loops.last() else {
          return Err(Problem::new(at, "this stands in no loop"));
        };
        let to = if matches!(statement.kind, Do::Break) { end } else { next };
        out.push(Op::W(W::Br(self.depth - to - 1)));
        self.known = None;
      }
    }
    Ok(())
  }

  fn choose(&mut self, cases: &[(Expr, Vec<Statement>)], other: Option<&[Statement]>, out: &mut Vec<Op>) -> Done {
    let Some(((condition, body), rest)) = cases.split_first() else {
      return other.map_or(Ok(()), |body| self.block(body, out));
    };
    let (yes, no) = self.asks(condition, out)?;
    // An `elif` has a line of its own.
    out.push(Op::At(condition.at));
    out.push(Op::W(W::If(BlockType::Empty)));
    self.depth += 1;
    let before = self.known.clone();
    self.learn_all(yes);
    self.block(body, out)?;
    let after = std::mem::replace(&mut self.known, before);
    self.learn_all(no);
    if !rest.is_empty() || other.is_some() {
      out.push(Op::W(W::Else));
      self.choose(rest, other, out)?;
    }
    self.known = match (after, self.known.take()) {
      (Some(one), Some(two)) => Some(one.intersection(&two).cloned().collect()),
      (one, two) => one.or(two),
    };
    self.depth -= 1;
    out.push(Op::W(W::End));
    if self.known.is_none() {
      out.push(Op::W(W::Unreachable));
    }
    Ok(())
  }

  fn raise(&mut self, what: &Expr, out: &mut Vec<Op>) -> Done {
    let usage = "a rule raises only `NoVerdict(\"missing_link\", \"ladder\")`";
    let wrong = || Err(Problem::new(what.at, usage));
    let Kind::Call(function, values, named) = &what.kind else {
      return wrong();
    };
    let Kind::Name(name) = &function.kind else {
      return wrong();
    };
    let ([reason, about], []) = (values.as_slice(), named.as_slice()) else {
      return wrong();
    };
    if !matches!(self.item(name), Some(Item::Known("NoVerdict"))) {
      return wrong();
    }
    let said = if let Kind::Text(word) = &reason.kind {
      word.as_str()
    } else {
      ""
    };
    if !REASONS.contains(&said) {
      let near = hint(said, REASONS);
      let known = REASONS.join(", ");
      return Err(Problem::new(
        reason.at,
        format!("NoVerdict needs one of these reasons: {known}{near}"),
      ));
    }
    let kind = self.value(about, out)?;
    let subject = match kind {
      Type::Text | Type::Choice(_) | Type::Thing(_) => self.keep(&kind, out)[0],
      _ => return Err(Problem::new(about.at, "name what is missing with a text or a thing")),
    };
    let what_kind = if kind.is_text() { ABOUT_TEXT } else { ABOUT_THING };
    self.miss(said, what_kind, get(subject), Op::W(W::I32Const(0)), what.at, out);
    self.known = None;
    Ok(())
  }

  /// Whether a name is a function of Python here.
  fn is_built_in(&self, name: &str) -> bool {
    BUILT_IN.contains(&name) && !self.hides(name) && self.shared.world.item(self.file, name).is_none()
  }

  /// What a name of the file means, unless a variable hides it.
  fn item(&self, name: &str) -> Option<&Item> {
    if self.hides(name) {
      return None;
    }
    self.shared.world.item(self.file, name)
  }

  /// `SIZES |= …` makes `SIZES` a name of this function, and so Python stops
  /// there. Whoever writes it means the table at the top of the file.
  fn merges_into_the_file(&mut self, target: &Expr) -> Option<Problem> {
    let Kind::Name(name) = &target.kind else { return None };
    if self.names.contains_key(name) || !self.own.remove(name) {
      return None;
    }
    let kind = self.value(target, &mut Vec::new());
    self.own.insert(name.clone());
    matches!(kind, Ok(Type::Table(_))).then(|| Problem::new(target.at, tables::FIXED))
  }

  /// `count += 1` and `list[i] += 1`.
  fn change(&mut self, target: &Expr, sign: &'static str, value: &Expr, out: &mut Vec<Op>) -> Done {
    if sign == "|"
      && let Some(problem) = self.merges_into_the_file(target)
    {
      return Err(problem);
    }
    // Only looks at what kind of value it is.
    let kind = self.value(target, &mut Vec::new())?;
    if sign == "|" {
      return Err(Problem::new(target.at, tables::merged(&kind)));
    }
    if let Type::List(_) = kind {
      let text =
        format!("`{sign}=` changes a list wherever it is known. Write `append`, or `… = … {sign} …` for a new list");
      return Err(Problem::new(target.at, text));
    }
    let changed = |target: &Expr| Expr {
      at: target.at.to(value.at),
      kind: Kind::Math(sign, Box::new(target.clone()), Box::new(value.clone())),
    };
    let Kind::Index(list, index) = &target.kind else {
      return self.assign(target, None, &changed(target), out);
    };
    // Python works out the list and the position once.
    let called = |name: &str, of: &Expr| {
      Box::new(Expr {
        at: of.at,
        kind: Kind::Name(name.into()),
      })
    };
    let lists = self.hold(" list", list, out)?;
    let places = match self.names[" list"].kind.clone() {
      Type::Table(table) => {
        tables::writable(&table, list.at)?;
        let (kind, line) = (table.key.clone(), index.at.line);
        let slots = self.key(index, &table, out)?;
        self.learn(" place".to_owned());
        self.names.insert(" place".to_owned(), Variable { kind, slots, line })
      }
      _ => self.hold(" place", index, out)?,
    };
    let place = Expr {
      at: target.at,
      kind: Kind::Index(called(" list", list), called(" place", index)),
    };
    self.assign(&place, None, &changed(&place), out)?;
    self.release(" place", places);
    self.release(" list", lists);
    Ok(())
  }

  fn assign(&mut self, target: &Expr, kind: Option<&Expr>, value: &Expr, out: &mut Vec<Op>) -> Done {
    if let Kind::Index(list, index) = &target.kind {
      // `sizes[1] = {}` needs the type that the outer one says.
      let inner = match &value.kind {
        Kind::Dict(_) | Kind::DictEach(..) | Kind::List(_) => match self.value(list, &mut Vec::new()) {
          Ok(Type::Table(table)) => Some(table.value),
          Ok(Type::List(of)) => Some(*of),
          _ => None,
        },
        _ => None,
      };
      let got = self.declared_value(value, inner.as_ref(), out)?;
      let slots = self.keep(&got, out);
      let kind = self.value(list, out)?;
      if let Type::Table(table) = &kind {
        tables::writable(table, list.at)?;
        let address = self.keep(&kind, out)[0];
        let key = self.key(index, table, out)?;
        gets(&slots, out);
        self.hint(value, &got, &table.value);
        self.convert(&got, &table.value, "this dict holds", value.at, out)?;
        let slots = self.keep(&table.value, out);
        self.shared.fills = true;
        return self.put_entry(address, table, &key, &slots, target.at, out);
      }
      let Type::List(of) = &kind else {
        return Err(Problem::new(list.at, format!("{} cannot be changed", kind.shown())));
      };
      self.holds(list, &kind, &got);
      let address = self.address(of, index, out)?;
      gets(&slots, out);
      self.convert(&got, of, "this list holds", value.at, out)?;
      let slots = self.keep(of, out);
      Self::save(address, 0, of, &slots, out);
      return Ok(());
    }
    if let (Kind::Name(name), Some(kind)) = (&target.kind, kind) {
      let wanted = self.shared.world.type_of(self.file, kind)?;
      if self.names.get(name).is_some_and(|known| known.kind != wanted) {
        return Err(Problem::new(target.at, format!("`{name}` has another type already")));
      }
      let got = self.declared_value(value, Some(&wanted), out)?;
      self.convert(&got, &wanted, &format!("`{name}` is"), value.at, out)?;
      self.put(name, target.at, &wanted, out)?;
      if matches!(wanted, Type::Maybe(_)) && !matches!(got, Type::Maybe(_) | Type::Nothing) {
        self.learn(format!("{name}?"));
      }
      return Ok(());
    }
    // `counts = {}` begins again with what `counts` holds already.
    let known = match &target.kind {
      Kind::Name(name) => self.names.get(name).map(|one| one.kind.clone()),
      _ => None,
    };
    let got = self.declared_value(value, known.as_ref(), out)?;
    self.unpack(target, &got, out)
  }

  /// Store what lies on the stack in one name, or in several.
  fn unpack(&mut self, target: &Expr, kind: &Type, out: &mut Vec<Op>) -> Done {
    match (&target.kind, kind) {
      (Kind::Name(name), _) => self.put(name, target.at, kind, out),
      (Kind::Tuple(targets), Type::Tuple(kinds)) => {
        if kinds.len() != targets.len() {
          return Err(Problem::new(
            target.at,
            format!(
              "here are {} values and {} of them named: give each a name",
              kinds.len(),
              targets.len()
            ),
          ));
        }
        distinct_names(targets, target.at)?;
        for (target, kind) in targets.iter().zip(kinds).rev() {
          self.unpack(target, kind, out)?;
        }
        Ok(())
      }
      (Kind::Tuple(targets), Type::List(of) | Type::Links(of)) => self.spread(targets, of, target.at, out),
      (Kind::Tuple(_), _) => Err(Problem::new(
        target.at,
        format!("there are several names for one value, {}", kind.shown()),
      )),
      (Kind::Attribute(..), _) => Err(Problem::new(
        target.at,
        "a rule changes nothing on the map. Give the value a name of its own",
      )),
      _ => Err(Problem::new(target.at, "only names can stand here")),
    }
  }

  /// `first, *rest, last = links`: a list with at least so many values. Python
  /// makes a new list of the rest.
  fn spread(&mut self, targets: &[Expr], of: &Type, at: Span, out: &mut Vec<Op>) -> Done {
    distinct_names(targets, at)?;
    let stars: Vec<usize> = (0..targets.len())
      .filter(|&at| matches!(targets[at].kind, Kind::Star(_)))
      .collect();
    let (star, count) = match stars.as_slice() {
      [] => (None, targets.len()),
      [star] => (Some(*star), targets.len() - 1),
      _ => return Err(Problem::new(at, "only one name can have a `*`")),
    };
    let list = self.keep(&Type::Place, out)[0];
    let there = self.local(ValType::I32);
    out.extend([
      get(list),
      Op::W(W::I32Load(offset(crate::code::COUNT, 2))),
      tee(there),
      Op::W(W::I32Const(count as i32)),
      Op::W(if star.is_some() { W::I32LtU } else { W::I32Ne }),
    ]);
    self.fail_if(code(Fault::Count, at), out);
    let whole = |value: i32| Op::W(W::I32Const(value));
    for (number, target) in targets.iter().enumerate() {
      let behind = star.is_some_and(|star| number > star);
      if let Kind::Star(rest) = &target.kind {
        out.extend([
          get(list),
          Op::W(W::I64Const(number as i64)),
          get(there),
          whole((targets.len() - 1 - number) as i32),
          Op::W(W::I32Sub),
          Op::W(W::I64ExtendI32U),
          whole(of.stride()),
        ]);
        let made = self.help(Helper::Part, at, out);
        out.push(get(made));
        self.unpack(rest, &Type::List(Box::new(of.clone())), out)?;
        continue;
      }
      let address = self.local(ValType::I32);
      out.extend([get(list), Op::W(W::I32Load(offset(crate::code::VALUES, 2)))]);
      if behind {
        out.extend([get(there), whole((targets.len() - number) as i32), Op::W(W::I32Sub)]);
      } else {
        out.push(whole(number as i32));
      }
      out.extend([whole(of.stride()), Op::W(W::I32Mul), Op::W(W::I32Add), set(address)]);
      Self::load(address, 0, of, out);
      self.unpack(target, of, out)?;
    }
    Ok(())
  }

  /// Store what lies on the stack in a variable.
  fn put(&mut self, name: &str, at: Span, kind: &Type, out: &mut Vec<Op>) -> Done {
    let variable = match self.names.get(name) {
      Some(variable) => variable.clone(),
      None => self.declare(name, kind, at.line),
    };
    let variable = match variable.kind.join(kind) {
      Some(joined) if joined == variable.kind => variable,
      Some(joined) if variable.kind.is_open() => {
        self.hints.insert(name.to_owned(), joined.clone());
        self.declare(name, &joined, variable.line)
      }
      _ => {
        let (first, line) = (&variable.kind, variable.line);
        let more = match (first, kind) {
          (Type::Int, Type::Float) => format!(". Start it as a float, such as `{name} = 0.0`"),
          (_, Type::Nothing) => format!(". Start it with `{name}: {} | None = …`", first.shown()),
          (Type::Table(one), Type::Table(_)) if one.view == View::Table && first.fits(kind) => {
            format!(". Start it with `{name}: {} = …` if you only read it", kind.shown())
          }
          _ => String::new(),
        };
        return Err(Problem::new(
          at,
          format!(
            "`{name}` is {} since line {line}, and this is {}{more}",
            first.shown(),
            kind.shown()
          ),
        ));
      }
    };
    self.convert(kind, &variable.kind, &format!("`{name}` is"), at, out)?;
    store(&variable.slots, out);
    self.forget(name);
    self.learn(name.to_owned());
    let there = matches!(variable.kind, Type::Maybe(_)) && !matches!(kind, Type::Maybe(_) | Type::Nothing);
    if there {
      self.learn(format!("{name}?"));
    }
    Ok(())
  }

  /// A list that began empty gets a value: remember what it holds.
  fn holds(&mut self, list: &Expr, kind: &Type, one: &Type) {
    if let (Kind::Name(name), Type::List(of)) = (&list.kind, kind)
      && of.is_open()
      && let Some(joined) = of.join(one)
      && joined != **of
    {
      self.hints.insert(name.clone(), Type::List(Box::new(joined)));
    }
  }

  // Types.

  /// A value of exactly this type.
  fn fitting(&mut self, value: &Expr, wanted: &Type, what: &str, out: &mut Vec<Op>) -> Done {
    let got = self.declared_value(value, Some(wanted), out)?;
    self.hint(value, &got, wanted);
    self.convert(&got, wanted, what, value.at, out)
  }

  /// A name that began empty stands where the type is known.
  fn hint(&mut self, value: &Expr, got: &Type, wanted: &Type) {
    if let (Kind::Name(name), true) = (&value.kind, got.is_open() && got.fits(wanted)) {
      self.hints.insert(name.clone(), wanted.clone());
    }
  }

  /// Make another type of the value on the stack: any value can stand for one
  /// that can be `None`. A whole number stays one in Python, also under a name
  /// that says `float`, so it does not stand for a float.
  fn convert(&mut self, got: &Type, wanted: &Type, what: &str, at: Span, out: &mut Vec<Op>) -> Done {
    if got == wanted {
      return Ok(());
    }
    if !got.fits(wanted) {
      if let Some(repair) = crate::units::repair(got, wanted) {
        return Err(Problem::new(at, repair));
      }
      let inside;
      let (bare, none) = match wanted {
        Type::Maybe(of) if !matches!(got, Type::Maybe(_)) => (&**of, " | None"),
        _ => (wanted, ""),
      };
      let more = match (got, bare) {
        (Type::Quantity(a), Type::Quantity(b)) if a.name == b.name => {
          return Err(Problem::new(
            at,
            format!("the schema's {} and the built-in {} cannot mix", a.name, b.name),
          ));
        }
        (Type::Ground, Type::Place) => ". Get Place from the thing itself, as in `slide.nearest(post.place())`",
        (Type::Int | Type::Float, Type::Quantity(_)) => ". Give the number a unit, such as mm(300)",
        (Type::Int | Type::Bool, Type::Float) => ". In Python it stays a whole number: write `2.0` or `float(…)`",
        (Type::Table(got), Type::Table(wanted)) if got.fixed && !wanted.fixed && got.view == wanted.view => {
          ". Take it as `Mapping[…]` from `collections.abc` if you only read it, or fill a dict of this function"
        }
        (Type::Float, Type::Int) => ". `round(…)`, `floor(…)` and `int(…)` give a whole number",
        (Type::Maybe(of), wanted) if of.fits(wanted) => ". Test it first with `if … is not None`",
        (got, wanted) if got.read_only() == wanted.read_only() => {
          inside = format!(
            ". Write `{}{none}` as the type there: what a list or a dict holds has to be of exactly the same type",
            got.shown()
          );
          &inside
        }
        _ => "",
      };
      return Err(Problem::new(
        at,
        format!("{what} {}, and this is {}{more}", wanted.shown(), got.shown()),
      ));
    }
    match (got, wanted) {
      // To calculate with it, or to add it up, comes to the same in Python.
      (Type::Bool, Type::Int) if !["this is", "the sum is"].contains(&what) => {
        let text = format!("{what} int, and this stays True or False in Python: write `int(…)`");
        return Err(Problem::new(at, text));
      }
      (Type::Bool, Type::Int) => out.push(Op::W(W::I64ExtendI32U)),
      (Type::Nothing, _) => zeros(wanted, out),
      (Type::Maybe(one), Type::Maybe(two)) => {
        let slots = self.keep(got, out);
        gets(&slots, out);
        self.convert(one, two, what, at, out)?;
      }
      (one, Type::Maybe(two)) => {
        self.convert(one, two, what, at, out)?;
        let slots = self.keep(two, out);
        out.push(Op::W(W::I32Const(1)));
        gets(&slots, out);
      }
      (Type::Tuple(ones), Type::Tuple(twos)) => {
        let slots = self.keep(got, out);
        let mut rest = slots.as_slice();
        for (one, two) in ones.iter().zip(twos) {
          let (own, after) = rest.split_at(one.slots().len());
          rest = after;
          gets(own, out);
          self.convert(one, two, what, at, out)?;
        }
      }
      // The same dict, and nobody writes to it under the new type. Inside a
      // list the types have to be equal: both names of the list could add one.
      (Type::Table(_), Type::Table(_)) => {}
      // What lies in memory cannot get another form.
      _ if !same_form(got, wanted) => {
        return Err(Problem::new(at, NO_FORM));
      }
      _ => {}
    }
    Ok(())
  }

  /// A number for arithmetic and comparisons with a float, as Python does it.
  fn number_as_float(&mut self, kind: &Type, at: Span, out: &mut Vec<Op>) {
    match kind {
      Type::Bool => out.push(Op::W(W::F64ConvertI32U)),
      Type::Int => self.as_float(at, out),
      _ => {}
    }
  }

  /// A whole number as a float. Above 2^53 Python compares and divides more
  /// exactly than two floats, so that ends the call.
  fn as_float(&mut self, at: Span, out: &mut Vec<Op>) {
    const EXACT: i64 = 1 << 53;
    if let Some(Op::W(W::I64Const(value))) = crate::code::last(out).map(|at| &out[at])
      && (-EXACT..=EXACT).contains(value)
    {
      out.push(Op::W(W::F64ConvertI64S));
      return;
    }
    let whole = self.local(ValType::I64);
    out.extend([
      tee(whole),
      Op::W(W::I64Const(EXACT)),
      Op::W(W::I64Add),
      Op::W(W::I64Const(2 * EXACT)),
      Op::W(W::I64GtU),
    ]);
    self.fail_if(code(Fault::Whole, at), out);
    out.extend([get(whole), Op::W(W::F64ConvertI64S)]);
  }
}

/// Whether values of both types lie in memory in the same way. An empty list is
/// like any other.
fn same_form(one: &Type, two: &Type) -> bool {
  match (one, two) {
    (Type::List(one), Type::List(two)) => **one == Type::Unknown || same_form(one, two),
    (Type::Links(one), Type::Links(two)) => same_form(one, two),
    (Type::Thing(_), Type::Thing(_))
    | (Type::Geometry("GeoLineZ" | "GeoLineMaybeZ"), Type::Geometry("GeoLine"))
    | (Type::Place | Type::Surveyed | Type::MaybeSurveyed, Type::Ground) => true,
    (one, two) if one.is_text() && two.is_text() => true,
    (Type::Tuple(ones), Type::Tuple(twos)) => ones.iter().zip(twos).all(|(one, two)| same_form(one, two)),
    _ => one == two,
  }
}

/// Zeros in place of a value that is not there.
fn zeros(kind: &Type, out: &mut Vec<Op>) {
  out.extend(kind.slots().into_iter().map(|slot| match slot {
    ValType::I64 => Op::W(W::I64Const(0)),
    ValType::F64 => float(0.0),
    _ => Op::W(W::I32Const(0)),
  }));
}

/// Names that a target gives a value.
fn targets(target: &Expr, own: &mut HashSet<String>) {
  match &target.kind {
    Kind::Name(name) => {
      own.insert(name.clone());
    }
    Kind::Star(inner) => targets(inner, own),
    Kind::Tuple(all) => all.iter().for_each(|target| targets(target, own)),
    _ => {}
  }
}
