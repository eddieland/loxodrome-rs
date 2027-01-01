//! The files of a rule, and what their names mean: kinds, properties,
//! quantities and words of a schema.
//!
//! It reads what `loxodrome/src/loxodrome/rules/schema.py` reads by running the
//! file. A schema that does not load there is not looked at here, so this tells
//! only what the compiler itself has to know.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::rc::Rc;

use loxodrome_digest::units::QUANTITIES;

use crate::ast::{Block, Class, Constant, Expr, File, Function, Kind, Span};
use crate::types::{AREA, BASES, Kinds, LINE, Named, POINT, Table, Type, View};
use crate::{Problem, hint};

type Done<T = ()> = Result<T, Problem>;

/// What a name at the top of a file means.
#[derive(Debug, Clone)]
pub enum Item {
  Function(usize),
  Constant(usize),
  Kind(usize),
  Quantity(usize),
  /// Kind, symbol and whether calling it is new since 0.1.1 (m and meters share
  /// a symbol).
  Unit(usize, &'static str, bool),
  /// A name of `loxodrome.rules`, `math` or `typing`.
  Known(&'static str),
  /// A compiled rule has no use for it, and says so where it is used.
  Strange(Problem),
}

/// A function of a file, or a word of a kind.
#[derive(Debug)]
pub struct Word {
  pub file: usize,
  pub owner: Option<Type>,
  pub function: Function,
}

impl Word {
  /// `draw_swing`, or `Swing.room`.
  pub fn shown(&self) -> String {
    match &self.owner {
      Some(owner) => format!("{}.{}", owner.shown(), self.function.name),
      None => self.function.name.clone(),
    }
  }
}

#[derive(Debug)]
pub struct KindOf {
  pub name: String,
  /// Its name in the data.
  pub table: String,
  pub kinds: Kinds,
  /// Names of the words that it has itself.
  pub words: HashMap<String, usize>,
  pub strange: Vec<(String, Problem)>,
}

#[derive(Debug)]
pub struct QuantityOf {
  pub name: String,
  pub units: Vec<(String, f64)>,
  pub words: HashMap<String, usize>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum Holds {
  /// It has a number, but no rule can use it: whoever tries is told why.
  Unclear,
  Value(Type),
  /// The kind, and whether there can be several.
  Links(usize, bool),
}

/// Number of a function or of a property.
enum Own {
  Word(usize),
  Property(usize),
}

#[derive(Debug)]
pub struct Property {
  pub owner: usize,
  pub name: String,
  pub holds: Holds,
  pub optional: bool,
  pub at_least: i32,
  /// Number of the property that it turns around.
  pub reverse_of: Option<usize>,
}

/// Methods that can take a property as an argument. A value has no link,
/// a single link has `Some(false)` and a list has `Some(true)`.
pub const fn property_words(several: Option<bool>, reverse: bool) -> &'static [&'static str] {
  match several {
    None => &["knows"],
    Some(false) => &["knows", "links_to"],
    Some(true) if reverse => &["links_to"],
    Some(true) => &["knows", "links_to", "written"],
  }
}

impl Property {
  pub fn words(&self) -> &'static [&'static str] {
    let several = match self.holds {
      Holds::Links(_, many) => Some(many),
      Holds::Value(_) => None,
      Holds::Unclear => return &[],
    };
    property_words(several, self.reverse_of.is_some())
  }
}

/// Map the location and value of a use to the literal's definition.
type InlinedNumbers = HashMap<(u32, u32, u32, u64), (String, u32, u32)>;

/// Everything that the files of a rule say.
#[derive(Debug, Default)]
pub struct World {
  pub form: crate::plain::Form,
  /// Of each file whether its rule returns `Result`.
  pub new_files: Vec<bool>,
  /// A helper called from an ordering key may have to name its subject.
  pub orders: bool,
  is_script: bool,
  pub names: Vec<String>,
  /// A TypeScript constant is expanded at the use before checking.
  pub inlined: InlinedNumbers,
  scopes: Vec<HashMap<String, Item>>,
  pub functions: Vec<Word>,
  pub constants: Vec<(usize, Constant)>,
  pub kinds: Vec<KindOf>,
  pub quantities: Vec<QuantityOf>,
  pub properties: Vec<Property>,
  /// Numbers of the kinds as the schema counts them.
  order: Vec<usize>,
  /// Names that a file has twice.
  blocked: HashSet<(usize, String)>,
  /// The file with the schema.
  pub schema: Option<usize>,
  /// Only the build can identify the generated file for the catalogue.
  pub generated: Option<usize>,
  unclear: Vec<Problem>,
  /// Names of the functions with `@rule(…)` in the first file.
  pub rules: Vec<String>,
}

/// Words that kinds and quantities have from `loxodrome.rules`. A class with
/// one of its own changes what the others do.
const MEASURES: [&str; 8] = [
  "start",
  "end",
  "places",
  "length",
  "nearest",
  "distance_to",
  "holds",
  "square_meters",
];
const TAKEN: [&str; 24] = [
  "id",
  "knows",
  "links_to",
  "written",
  "precedes",
  "name_in_finding",
  "place",
  "start",
  "end",
  "places",
  "length",
  "nearest",
  "distance_to",
  "holds",
  "square_meters",
  "schema",
  "table",
  "shape",
  "of_base",
  "factor",
  "count",
  "rounded",
  "part_of",
  "_n",
];

const LOX: &[&str] = &[
  "Bearing",
  "Height",
  "area",
  "bearing",
  "slope",
  "distance",
  "height_at",
  "knows_height",
  " point",
  " decision",
  " gap",
  "is_drawn",
  "GeoLine",
  "GeoLineZ",
  "GeoLineMaybeZ",
  "GeoPolygon",
  "GeoPoint",
  "Ground",
  "Surveyed",
  "MaybeSurveyed",
  "Input",
  "setting",
  "also",
  "nearest_gap",
  "line_through",
  "paired_gap",
  "height_above",
  "heights",
  "Profile",
  "Reading",
  "Area",
  "AtLeast",
  "AtMost",
  "Band",
  "Above",
  "Below",
  "Drawn",
  "Example",
  "Line",
  "Links",
  "Measured",
  "NoVerdict",
  "Place",
  "Point",
  "Quantity",
  "Rule",
  "Schema",
  "SchemaError",
  "Thing",
  "draw",
  "emit",
  "logarithm",
  "square_root",
  "fails",
  "link",
  "near",
  "near_drawn",
  "near_if_covered",
  "in_order",
  "reachable",
  "incoming",
  "no_verdict",
  "position",
  "reverse",
  "rule",
  "value",
  "Literal",
  "Mapping",
  "Iterable",
  "measurement",
  "engine_word",
  "annotations",
  "ceil",
  "floor",
  "sqrt",
];
/// The file with the schema, as every rule imports it.
pub const KINDS: &str = "kinds";
/// Words for a rule in TypeScript: `check/script.rs`. No file in Python can
/// name this module.
pub const SCRIPT: &str = "$typescript";
const SCRIPT_WORDS: [&str; 7] = ["$at", "$first", "$found", "$maybe_at", "$maybe_at_end", "$or", "$round"];
const MATH: [&str; 3] = ["ceil", "floor", "sqrt"];
impl Property {
  fn unclear(owner: usize, name: &str) -> Self {
    Self {
      owner,
      name: name.to_owned(),
      holds: Holds::Unclear,
      optional: true,
      at_least: 0,
      reverse_of: None,
    }
  }
}

/// The first word of a class with a name that is not free, also if nobody could
/// read it.
fn taken(class: &Class, is_taken: impl Fn(&str) -> bool) -> Option<Problem> {
  let inside = &class.inside;
  let functions = inside.functions.iter().map(|one| (&one.name, one.at));
  let values = inside.constants.iter().map(|one| (&one.name, one.at));
  let strange = inside.strange.iter().map(|one| (&one.0, one.1.at));
  let mut own = functions.chain(values).chain(strange);
  // How a thing is shown changes no verdict.
  let (name, at) =
    own.find(|own| is_taken(own.0) && !["__repr__", "__str__", "__slots__"].contains(&own.0.as_str()))?;
  let text = format!("a compiled rule knows no class that changes what `{name}` means");
  Some(Problem::new(at, text))
}

/// Name of a kind in the data: `rope_net` for `RopeNet`.
fn table(name: &str) -> String {
  let mut out = String::new();
  let mut before = ' ';
  for letter in name.chars() {
    if letter.is_ascii_uppercase() && (before.is_ascii_lowercase() || before.is_ascii_digit()) {
      out.push('_');
    }
    out.push(letter.to_ascii_lowercase());
    before = letter;
  }
  out
}

fn known(name: &str) -> Option<&'static str> {
  LOX.iter().find(|one| **one == name).copied()
}

fn name_of(value: &Expr) -> &str {
  match &value.kind {
    Kind::Name(name) => name,
    _ => "",
  }
}

/// A number that stands in a file as it is.
fn number_of(value: &Expr) -> Option<f64> {
  match value.kind {
    Kind::Int(number) if number.unsigned_abs() < 1 << 53 => Some(number as f64),
    Kind::Float(number) => Some(number),
    _ => None,
  }
}

impl World {
  /// Read the files, by the names that they are imported by. In a script
  /// TypeScript has checked already which texts a text can be.
  ///
  /// # Errors
  /// Returns the first [`Problem`] of a file that cannot be read at all.
  pub fn read(files: &[(String, File)], is_script: bool, generated: Option<usize>) -> Done<Self> {
    let mut world = Self {
      is_script,
      generated,
      ..Self::default()
    };
    for (number, name) in BASES.iter().enumerate() {
      let own = Named {
        number,
        name: (*name).into(),
      };
      let mut kinds = vec![own];
      if number > 0 {
        kinds.push(Named {
          number: 0,
          name: BASES[0].into(),
        });
      }
      world.kinds.push(KindOf {
        name: (*name).into(),
        table: String::new(),
        kinds: Kinds(kinds.into()),
        words: HashMap::new(),
        strange: Vec::new(),
      });
    }
    for (name, units) in QUANTITIES {
      world.quantities.push(QuantityOf {
        name: name.into(),
        units: units.iter().map(|(unit, factor)| ((*unit).into(), *factor)).collect(),
        words: HashMap::new(),
      });
    }
    for (number, (name, file)) in files.iter().enumerate() {
      world.names.push(crate::path(name));
      world.scopes.push(HashMap::new());
      let classes = file.classes.iter().map(|class| &class.inside);
      let mut runs = std::iter::once(&file.inside).chain(classes).flat_map(|one| &one.runs);
      if let Some(problem) = runs.next() {
        return Err(problem.clone());
      }
      world.top(number, &file.inside);
    }
    world.imports(files);
    world.classes(files);
    let mut inside: Vec<(usize, usize)> = Vec::new();
    for (number, (_, file)) in files.iter().enumerate() {
      for (at, class) in file.classes.iter().enumerate() {
        world.words(number, class);
        inside.push((number, at));
      }
    }
    // Older callers supply only source texts. Keep their numbering and
    // measurement checks, but SCHEMA alone cannot identify generated code.
    let schema = generated.or_else(|| {
      files
        .iter()
        .position(|(_, file)| file.inside.constants.iter().any(|one| one.name == "SCHEMA"))
    });
    world.schema = schema;
    if let Some(schema) = schema {
      world.number(schema, files)?;
    }
    Ok(world)
  }

  /// Functions and constants at the top of a file.
  fn top(&mut self, file: usize, inside: &Block) {
    for constant in &inside.constants {
      let at = self.constants.len();
      self.constants.push((file, constant.clone()));
      self.define(file, &constant.name, constant.at, Item::Constant(at));
    }
    for function in &inside.functions {
      let at = self.functions.len();
      self.functions.push(Word {
        file,
        owner: None,
        function: function.clone(),
      });
      self.define(file, &function.name, function.at, Item::Function(at));
    }
    for (name, problem) in &inside.strange {
      self.scopes[file].insert(name.clone(), Item::Strange(problem.clone()));
    }
  }

  fn define(&mut self, file: usize, name: &str, at: Span, item: Item) {
    let scope = &mut self.scopes[file];
    let item = match scope.get(name) {
      Some(Item::Strange(problem)) => Item::Strange(problem.clone()),
      Some(_) => Item::Strange(Problem::new(at, format!("`{name}` is there already"))),
      None => item,
    };
    scope.insert(name.to_owned(), item);
  }

  /// Names from `loxodrome.rules`, and then from the other files of the user.
  fn imports(&mut self, files: &[(String, File)]) {
    let mut open = Vec::new();
    for (number, (_, file)) in files.iter().enumerate() {
      for (from, name, at, here) in &file.imports {
        self.orders |= from == "loxodrome.rules" && name == "in_order";
        let item = match from.as_str() {
          "loxodrome.rules" if let Some((q, symbol)) = crate::units::unit(name) => {
            Item::Unit(q, symbol, !matches!(name.as_str(), "mm" | "meters"))
          }
          "loxodrome.rules" if let Some(q) = crate::units::quantity(name) => Item::Quantity(q),
          "typing" | "math" | "__future__" | "loxodrome.rules" | "collections.abc" => known(name)
            .filter(|name| (from == "math") == MATH.contains(name))
            .filter(|name| *name == "Mapping" || (from == "collections.abc") == (*name == "Iterable"))
            .map_or_else(
              || {
                Item::Strange(Problem::new(
                  *at,
                  format!("a compiled rule cannot use `{name}` of `{from}`"),
                ))
              },
              |name| match name {
                "Thing" | "Point" | "Line" | "Area" => {
                  Item::Kind(BASES.iter().position(|one| *one == name).unwrap_or_default())
                }
                _ => Item::Known(name),
              },
            ),
          SCRIPT => {
            let word = SCRIPT_WORDS.iter().find(|one| *one == name);
            word.map_or_else(
              || Item::Strange(Problem::new(*at, format!("there is no word `{name}`"))),
              |word| Item::Known(word),
            )
          }
          _ => {
            open.push((number, from, name, *at, here));
            continue;
          }
        };
        self.define(number, here, *at, item);
      }
      for class in &file.classes {
        // Its number comes later.
        self.define(number, &class.name, class.at, Item::Known("class"));
      }
    }
    for &(number, _, _, at, here) in &open {
      let twice = files[number].1.imports.iter().filter(|one| one.3 == *here).count() > 1;
      if twice || self.scopes[number].contains_key(here) {
        let text = format!("`{here}` is there already");
        self.scopes[number].insert(here.clone(), Item::Strange(Problem::new(at, text)));
        self.blocked.insert((number, here.clone()));
      }
    }
    self.connect(files);
    for (number, from, name, at, here) in open {
      if !self.scopes[number].contains_key(here) {
        let there = files.iter().position(|(file, _)| file == from);
        let text = match there {
          None => format!("the compiler was not given the file `{from}`"),
          Some(_) => format!("`{from}` has no `{name}`"),
        };
        self.define(number, here, at, Item::Strange(Problem::new(at, text)));
      }
    }
  }

  /// Names that one file takes from another.
  fn connect(&mut self, files: &[(String, File)]) {
    for _ in files {
      for (number, (_, file)) in files.iter().enumerate() {
        for (from, name, _, here) in &file.imports {
          let there = files.iter().position(|(file, _)| file == from);
          if self.blocked.contains(&(number, here.clone())) {
            continue;
          }
          if let Some(item) = there.and_then(|there| self.scopes[there].get(name)).cloned() {
            self.scopes[number].insert(here.clone(), item);
          }
        }
      }
    }
  }

  /// Which class is a kind, and which a quantity. A base can stand in another
  /// file.
  fn classes(&mut self, files: &[(String, File)]) {
    let mut open: Vec<(usize, &Class)> = files
      .iter()
      .enumerate()
      .flat_map(|(number, (_, file))| file.classes.iter().map(move |class| (number, class)))
      .collect();
    let mut before = usize::MAX;
    while open.len() < before {
      before = open.len();
      open.retain(|&(file, class)| {
        // A later line changes it, or it is there twice.
        if let Some(Item::Strange(_)) = self.scopes[file].get(&class.name) {
          return false;
        }
        let [base] = class.bases.as_slice() else { return true };
        // `__eq__`, `id` and the like can change anything. A `length` of its
        // own is told to who uses a word of `loxodrome.rules` on this kind.
        let of = match self.scopes[file].get(name_of(base)) {
          Some(Item::Kind(of)) => Some(*of),
          _ => None,
        };
        let changes = |name: &str| {
          name.starts_with("__")
            || match of {
              Some(of) => self.is_taken(of, name) && !MEASURES.contains(&name),
              None => TAKEN.contains(&name),
            }
        };
        if let Some(problem) = taken(class, changes) {
          self.scopes[file].insert(class.name.clone(), Item::Strange(problem));
          return false;
        }
        let item = match self.scopes[file].get(name_of(base)) {
          Some(Item::Known("Quantity")) => self.quantity(class),
          Some(Item::Kind(base)) => Item::Kind(self.kind(*base, class)),
          _ => return true,
        };
        self.scopes[file].insert(class.name.clone(), item);
        false
      });
      self.connect(files);
    }
    for (file, class) in open {
      let text = "a compiled rule knows classes with one base: a kind of thing, or `Quantity`";
      let item = Item::Strange(Problem::new(class.at, text));
      self.scopes[file].insert(class.name.clone(), item);
    }
    self.connect(files);
  }

  fn quantity(&mut self, class: &Class) -> Item {
    let is_word = |name: &str| name == "units" || class.inside.functions.iter().any(|one| one.name == name);
    if let Some((_, problem)) = class.inside.strange.iter().find(|one| is_word(&one.0)) {
      return Item::Strange(problem.clone());
    }
    let units = class.inside.constants.iter().find(|one| one.name == "units");
    let Some(Kind::Dict(all)) = units.map(|units| &units.value.kind) else {
      return Item::Strange(Problem::new(class.at, "a quantity needs `units = {\"m\": 1}`"));
    };
    let mut units: Vec<(String, f64)> = Vec::new();
    for (name, factor) in all {
      let (Kind::Text(name), Some(factor)) = (&name.kind, number_of(factor).filter(|factor| *factor > 0.0)) else {
        let text = "a compiled rule needs each unit as a text and a plain number";
        return Item::Strange(Problem::new(name.at, text));
      };
      if units.iter().any(|one| one.0 == *name) {
        return Item::Strange(Problem::new(all[0].0.at, format!("the unit {name:?} is there twice")));
      }
      units.push((name.clone(), factor));
    }
    self.quantities.push(QuantityOf {
      name: class.name.clone(),
      units,
      words: HashMap::new(),
    });
    Item::Quantity(self.quantities.len() - 1)
  }

  /// Whether `loxodrome.rules` has a word of this name for a kind with this
  /// base. A line may have a property `count` or `place`.
  fn is_taken(&self, base: usize, name: &str) -> bool {
    let is = |shape: usize| self.kinds[base].kinds.is(shape);
    match name {
      "of_base" | "factor" | "count" | "rounded" | "part_of" => false,
      "place" => is(POINT),
      "places" => is(LINE) || is(AREA),
      "start" | "end" | "length" | "nearest" => is(LINE),
      "distance_to" => is(POINT) || is(LINE) || is(AREA),
      "holds" | "square_meters" => is(AREA),
      _ => TAKEN.contains(&name),
    }
  }

  fn kind(&mut self, base: usize, class: &Class) -> usize {
    let number = self.kinds.len();
    let own = Named {
      number,
      name: class.name.as_str().into(),
    };
    let above = self.kinds[base].kinds.0.iter().cloned();
    let mut strange = class.inside.strange.clone();
    if let Some(problem) = taken(class, |name| self.is_taken(base, name)) {
      // `length` of `loxodrome.rules` could call another word of this class.
      let all = TAKEN.iter().filter(|name| self.is_taken(base, name));
      strange.extend(all.map(|name| ((*name).to_owned(), problem.clone())));
    }
    self.kinds.push(KindOf {
      name: class.name.clone(),
      table: table(&class.name),
      kinds: Kinds(std::iter::once(own).chain(above).collect()),
      words: HashMap::new(),
      strange,
    });
    number
  }

  /// The methods of a class.
  fn words(&mut self, file: usize, class: &Class) {
    let owner = match self.scopes[file].get(&class.name) {
      Some(Item::Kind(number)) => Type::Thing(self.kinds[*number].kinds.clone()),
      Some(Item::Quantity(number)) => self.quantity_type(*number),
      _ => return,
    };
    for function in &class.inside.functions {
      let at = self.functions.len();
      self.functions.push(Word {
        file,
        owner: Some(owner.clone()),
        function: function.clone(),
      });
      let words = match &owner {
        Type::Thing(kinds) => &mut self.kinds[kinds.number()].words,
        Type::Quantity(one) => &mut self.quantities[one.number].words,
        _ => return,
      };
      words.insert(function.name.clone(), at);
    }
  }

  /// Number the properties as `loxodrome/src/loxodrome/rules/schema.py` does:
  /// by the order of the names of the module, and of each class.
  fn number(&mut self, schema: usize, files: &[(String, File)]) -> Done {
    let file = &files[schema].1;
    let mut names: Vec<(Span, &str)> = file.imports.iter().map(|one| (one.2, one.3.as_str())).collect();
    names.extend(file.classes.iter().map(|class| (class.at, class.name.as_str())));
    names.sort_by_key(|(at, _)| (at.line, at.column));
    let found: Vec<usize> = names
      .iter()
      .filter_map(|(_, name)| match self.scopes[schema].get(*name) {
        Some(Item::Kind(number)) if *number > AREA => Some(*number),
        _ => None,
      })
      .collect();
    let above = found.iter().flat_map(|&number| self.kinds[number].kinds.0.iter().rev());
    let above = above.map(|one| one.number).filter(|&number| number > AREA);
    let mut order: Vec<usize> = Vec::new();
    for number in found.iter().copied().chain(above.collect::<Vec<_>>()) {
      if !order.contains(&number) {
        order.push(number);
      }
    }
    self.order.clone_from(&order);
    let mut turned = Vec::new();
    for number in order {
      let class = files.iter().enumerate().find_map(|(file, (_, tree))| {
        let own =
          |class: &&Class| matches!(self.scopes[file].get(&class.name), Some(Item::Kind(one)) if *one == number);
        Some((file, tree.classes.iter().find(own)?))
      });
      let Some((file, class)) = class else { continue };
      self.unclear.extend(class.inside.unread.iter().cloned());
      for one in &class.inside.constants {
        match self.property(file, number, one) {
          Ok(Some(of)) => turned.push((self.properties.len() - 1, file, number, of)),
          Ok(None) => {}
          Err(problem) => {
            // What a call gives can be a property, and then `loxodrome.rules`
            // numbers it.
            if matches!(one.value.kind, Kind::Call(..)) {
              self.properties.push(Property::unclear(number, &one.name));
            }
            if !matches!(one.value.kind, Kind::Text(_) | Kind::Int(_) | Kind::Float(_)) {
              self.unclear.push(problem.clone());
            }
            self.kinds[number].strange.push((one.name.clone(), problem));
          }
        }
      }
    }
    for class in &file.classes {
      if let Some(Item::Strange(problem)) = self.scopes[schema].get(&class.name) {
        self.unclear.push(problem.clone());
      }
    }
    for (number, file, owner, of) in turned {
      let found = match &of.kind {
        Kind::Name(name) => self.property_of(owner, name),
        Kind::Attribute(kind, name) => match self.scopes[file].get(name_of(kind)) {
          Some(Item::Kind(kind)) => self.property_of(*kind, name),
          _ => None,
        },
        _ => None,
      };
      self.properties[number].reverse_of =
        Some(found.ok_or_else(|| Problem::new(of.at, "this is no property that could be turned around"))?);
    }
    Ok(())
  }

  /// Take one property. Returns what it turns around, if it does.
  fn property(&mut self, file: usize, owner: usize, one: &Constant) -> Done<Option<Expr>> {
    let Kind::Call(made, values, named) = &one.value.kind else {
      return Err(Problem::new(
        one.at,
        "a compiled rule knows properties and words of a kind, and no other values",
      ));
    };
    let made = match self.scopes[file].get(name_of(made)) {
      Some(Item::Known(name)) => *name,
      _ => "",
    };
    let Some(kind) = &one.kind else {
      return Err(Problem::new(one.at, "this property has no type"));
    };
    let (kind, optional) = match self.type_of(file, kind)? {
      Type::Maybe(of) => (*of, true),
      other => (other, false),
    };
    let mut at_least = 0;
    if let Some((_, value)) = named.iter().find(|one| one.0 == "at_least") {
      let Kind::Int(count @ 0..=1_000) = value.kind else {
        return Err(Problem::new(value.at, "a compiled rule needs a plain number here"));
      };
      at_least = count as i32;
    }
    let holds = match (made, kind) {
      ("value", kind @ Type::Geometry(_)) => Holds::Value(kind),
      ("value", kind) if kind.is_number() || kind.is_text() || matches!(kind, Type::Quantity(_)) => Holds::Value(kind),
      ("link" | "reverse", Type::Thing(kinds)) => Holds::Links(kinds.number(), false),
      ("link" | "reverse", Type::Links(of)) if matches!(*of, Type::Thing(_)) => match *of {
        Type::Thing(kinds) => Holds::Links(kinds.number(), true),
        _ => return Ok(None),
      },
      _ => {
        let text = "a property is `value(…)`, `link(…)` or `reverse(…)` with a type that fits";
        return Err(Problem::new(one.at, text));
      }
    };
    self.properties.push(Property {
      owner,
      name: one.name.clone(),
      holds,
      optional,
      at_least,
      reverse_of: None,
    });
    if made != "reverse" {
      return Ok(None);
    }
    let of = values
      .first()
      .ok_or_else(|| Problem::new(one.at, "say what it turns around"))?;
    Ok(Some(match &of.kind {
      Kind::Lambda(_, inner) => (**inner).clone(),
      _ => of.clone(),
    }))
  }

  /// What a name after a dot is in one class itself.
  fn own(&self, kind: usize, name: &str) -> Option<Own> {
    let word = self.kinds[kind].words.get(name).copied().map(Own::Word);
    let known = |one: &Property| one.owner == kind && one.name == name;
    word.or_else(|| self.properties.iter().position(known).map(Own::Property))
  }

  /// What a name after a dot is for a kind: as in Python, the nearest class
  /// that has it counts.
  fn found(&self, kind: usize, name: &str) -> Option<Own> {
    let kinds = &self.kinds[kind].kinds;
    kinds.0.iter().find_map(|one| self.own(one.number, name))
  }

  /// A property of a kind or of what it is.
  pub fn property_of(&self, kind: usize, name: &str) -> Option<usize> {
    match self.found(kind, name) {
      Some(Own::Property(number)) => Some(number),
      _ => None,
    }
  }

  /// A word of a kind or of what it is.
  pub fn word_of(&self, kind: usize, name: &str) -> Option<usize> {
    match self.found(kind, name) {
      Some(Own::Word(number)) => Some(number),
      _ => None,
    }
  }

  /// Whether a part of this kind has another word or property of this name.
  pub fn is_changed_below(&self, kind: usize, name: &str) -> bool {
    let own = |one: &KindOf| {
      one.kinds.number() != kind
        && one.kinds.is(kind)
        && (self.own(one.kinds.number(), name).is_some() || one.strange.iter().any(|strange| strange.0 == name))
    };
    self.kinds.iter().any(own)
  }

  pub fn quantity_type(&self, number: usize) -> Type {
    Type::Quantity(Named {
      number,
      name: self.quantities[number].name.as_str().into(),
    })
  }

  pub fn item(&self, file: usize, name: &str) -> Option<&Item> {
    self.scopes.get(file)?.get(name)
  }

  /// Number of the one function with `@rule(…)` in the first file.
  ///
  /// # Errors
  /// Returns a [`Problem`] if there is none or a second one, or if nobody can
  /// read it.
  pub fn rule(&self) -> Done<usize> {
    match self.rules.as_slice() {
      [] => Err(Problem::new(
        Span::TOP,
        "a rule file needs a function with `@rule(…)` above it",
      )),
      [name] => match self.item(0, name) {
        Some(Item::Function(number)) => Ok(*number),
        Some(Item::Strange(problem)) => Err(problem.clone()),
        _ => Err(Problem::new(Span::TOP, format!("`{name}` is no function here"))),
      },
      [_, second, ..] => Err(Problem::new(
        Span::TOP,
        format!("write one rule in each file: `{second}` is the second one"),
      )),
    }
  }

  /// Everything that has a name in a file, for a hint.
  pub fn names_in(&self, file: usize) -> impl Iterator<Item = &str> {
    self.scopes[file].keys().map(String::as_str)
  }

  /// Read `Length | None`, `Links[Swing]` and so on.
  ///
  /// # Errors
  /// Returns a [`Problem`] if it is no type of a rule.
  pub fn type_of(&self, file: usize, name: &Expr) -> Done<Type> {
    let wrong = || Problem::new(name.at, "this is no type");
    let word = match &name.kind {
      Kind::Nothing => return Ok(Type::Nothing),
      Kind::Math("|", one, two) => {
        return match (self.type_of(file, one)?, self.type_of(file, two)?) {
          (Type::Nothing, of) | (of, Type::Nothing) if !of.is_open() => Ok(of.maybe()),
          _ => Err(Problem::new(name.at, "a compiled rule has only `… | None`")),
        };
      }
      Kind::Index(what, of) => return self.type_with(file, name_of(what), of).unwrap_or_else(|| Err(wrong())),
      Kind::Name(word) => word.as_str(),
      _ => return Err(wrong()),
    };
    Ok(match (word, self.item(file, word)) {
      ("int", None) => Type::Int,
      ("float", None) => Type::Float,
      ("bool", None) => Type::Bool,
      ("str", None) => Type::Text,
      ("list" | "tuple", None) => {
        return Err(Problem::new(
          name.at,
          format!("say what it holds, such as `{word}[Place]`"),
        ));
      }
      (_, Some(Item::Kind(number))) => Type::Thing(self.kinds[*number].kinds.clone()),
      (_, Some(Item::Quantity(number))) => self.quantity_type(*number),
      (_, Some(Item::Known("Bearing"))) => Type::Bearing,
      (_, Some(Item::Known("Height"))) => Type::Height,
      (_, Some(Item::Known("Place"))) => Type::Place,
      (_, Some(Item::Known(name @ ("GeoLine" | "GeoLineZ" | "GeoLineMaybeZ" | "GeoPoint" | "GeoPolygon")))) => {
        Type::Geometry(name)
      }
      (_, Some(Item::Known("Ground"))) => Type::Ground,
      (_, Some(Item::Known("Surveyed"))) => Type::Surveyed,
      (_, Some(Item::Known("MaybeSurveyed"))) => Type::MaybeSurveyed,
      (_, Some(Item::Known("Profile"))) => Type::Profile,
      (_, Some(Item::Known("Reading"))) => Type::Reading,
      (_, Some(Item::Known("Measured"))) => Type::Measured,
      (_, Some(Item::Strange(problem))) => return Err(problem.clone()),
      _ => {
        let near = self.names_in(file).chain(["int", "float", "bool", "str"]);
        return Err(Problem::new(
          name.at,
          format!("`{word}` is no type{}", hint(word, near)),
        ));
      }
    })
  }

  fn type_with(&self, file: usize, what: &str, of: &Expr) -> Option<Done<Type>> {
    let several = |of: &Expr| Some(self.type_of(file, of).map(|of| Type::Links(Box::new(of))));
    match (what, self.item(file, what), &of.kind) {
      ("dict", None, Kind::Tuple(pair)) | (_, Some(Item::Known("Mapping")), Kind::Tuple(pair)) => {
        let [key, value] = pair.as_slice() else {
          return None;
        };
        Some(self.type_of(file, key).and_then(|key| {
          Ok(Type::Table(Box::new(Table {
            key,
            value: self.type_of(file, value)?,
            view: View::Table,
            fixed: self.is_script || what != "dict",
          })))
        }))
      }
      ("list", None, _) => Some(self.type_of(file, of).map(|of| Type::List(Box::new(of)))),
      (_, Some(Item::Known("Links")), _) => several(of),
      ("tuple", None, Kind::Tuple(all)) => {
        if let [one, dots] = all.as_slice()
          && matches!(&dots.kind, Kind::Name(dots) if dots == "...")
        {
          return several(one);
        }
        let all = all.iter().map(|one| self.type_of(file, one));
        Some(all.collect::<Done<_>>().map(Type::Tuple))
      }
      (_, Some(Item::Known("Literal")), _) if self.is_script => Some(Ok(Type::Text)),
      (_, Some(Item::Known("Literal")), Kind::Text(one)) => Some(Ok(Type::Choice([one.clone()].into()))),
      (_, Some(Item::Known("Literal")), Kind::Tuple(all)) => {
        let texts = all.iter().map(|one| match &one.kind {
          Kind::Text(text) => Some(text.clone()),
          _ => None,
        });
        Some(Ok(Type::Choice(texts.collect::<Option<Rc<[String]>>>()?)))
      }
      (_, Some(Item::Known("Iterable")), _) => {
        let text = "only a measurement of the schema takes this. Write `list[…]`";
        Some(Err(Problem::new(of.at, text)))
      }
      _ => None,
    }
  }

  /// Whether any function could give a dict a new key. A list with the same
  /// signs counts too.
  pub fn fills(&self) -> bool {
    use std::cell::Cell;
    let found = Cell::new(false);
    for statement in self.functions.iter().flat_map(|word| &word.function.body) {
      statement.walk(
        &mut |part| {
          if matches!(&part.kind, Kind::Attribute(_, word) if word == "setdefault") {
            found.set(true);
          }
        },
        &mut |target, _| {
          if matches!(target.kind, Kind::Index(..)) {
            found.set(true);
          }
        },
      );
    }
    found.get() && !self.is_script
  }

  /// Nothing in a TypeScript rule fills a table.
  pub const fn is_script(&self) -> bool {
    self.is_script
  }

  /// Kind and name of each property that a rule uses.
  pub fn properties_of(&self, used: &Used) -> Vec<(&str, &str)> {
    let used = used.properties.iter().map(|&number| &self.properties[number]);
    used
      .map(|one| (self.kinds[one.owner].table.as_str(), one.name.as_str()))
      .collect()
  }

  /// Name in the data of each kind that a rule tells apart from others.
  pub fn tables_of(&self, used: &Used) -> Vec<&str> {
    used
      .kinds
      .iter()
      .map(|&number| self.kinds[number].table.as_str())
      .collect()
  }
}

/// What a rule uses of its schema, in the order in which a module imports it.
#[derive(Debug, Default)]
pub struct Used {
  pub properties: Vec<usize>,
  pub kinds: Vec<usize>,
  /// Quantity, unit and what it counts.
  pub units: Vec<(usize, String, f64)>,
  /// Functions of other files than the rule.
  pub words: Vec<usize>,
  pub constants: Vec<usize>,
  /// The defining constant, the file that reads it and the name bound there.
  pub table_reads: BTreeSet<(usize, usize, String)>,
  /// A rule can branch on missing evidence, even when the emitted word
  /// is the same property read as for a mandatory measurement.
  pub asks_known: bool,
  /// Indices into the module's properties passed to Thing.knows.
  pub known_properties: BTreeSet<usize>,
  /// Keep the type of each additional subject before lowering to an integer
  /// handle.
  pub reports: BTreeSet<(&'static str, usize)>,
  /// Resolved library calls before several spellings become one operation.
  pub calls: BTreeSet<String>,
}
