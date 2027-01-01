//! What a value can be, and where it lies.

use std::rc::Rc;

use wasm_encoder::ValType;

/// A quantity by its number in the [`World`](crate::world::World).
#[derive(Debug, Clone)]
pub struct Named {
  pub number: usize,
  pub name: Rc<str>,
}

impl PartialEq for Named {
  fn eq(&self, other: &Self) -> bool {
    self.number == other.number
  }
}

/// A kind of thing: itself, then what it is too, up to `Thing`.
#[derive(Debug, Clone)]
pub struct Kinds(pub Rc<[Named]>);

impl PartialEq for Kinds {
  fn eq(&self, other: &Self) -> bool {
    self.0[0] == other.0[0]
  }
}

impl Kinds {
  pub fn number(&self) -> usize {
    self.0[0].number
  }
  /// Whether it is this kind, or a part of it.
  pub fn is(&self, number: usize) -> bool {
    self.0.iter().any(|one| one.number == number)
  }
}

/// Numbers of the kinds that every schema has.
pub const THING: usize = 0;
pub const POINT: usize = 1;
pub const LINE: usize = 2;
pub const AREA: usize = 3;
pub const BASES: [&str; 4] = ["Thing", "Point", "Line", "Area"];
/// Number of the first quantity.
pub const LENGTH: usize = 0;

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum View {
  Table,
  Keys,
  Values,
  Items,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Table {
  pub key: Type,
  pub value: Type,
  pub view: View,
  /// It stands at the top of a file, or somebody gets it only to read it.
  pub fixed: bool,
}

impl Table {
  pub fn row(&self) -> Type {
    Type::Tuple(vec![self.key.clone(), self.value.clone()])
  }
}

#[derive(Debug, Clone, PartialEq)]
pub enum Type {
  Int,
  Float,
  Bool,
  /// A direction in millidegrees. Only a turn has an ordering.
  Bearing,
  /// A level above the datum, in micrometres.
  Height,
  /// A number of base units.
  Quantity(Named),
  /// Number of a text on the map, or below 0 for one that is only in the rule.
  Text,
  /// A text that is one of these.
  Choice(Rc<[String]>),
  Thing(Kinds),
  Geometry(&'static str),
  Ground,
  Surveyed,
  MaybeSurveyed,
  Place,
  Profile,
  Reading,
  /// An address, because `at` and `show` change the value itself.
  Measured,
  List(Box<Self>),
  Table(Box<Table>),
  /// A tuple of any length: `Links[Swing]`. Nothing changes it.
  Links(Box<Self>),
  Tuple(Vec<Self>),
  /// 1 and the value, or 0 for `None`.
  Maybe(Box<Self>),
  /// `None` alone.
  Nothing,
  /// The values of `[]`.
  Unknown,
}

impl Type {
  /// The one that every rule has.
  pub fn length() -> Self {
    Self::Quantity(Named {
      number: LENGTH,
      name: "Length".into(),
    })
  }

  pub fn maybe(self) -> Self {
    Self::Maybe(Box::new(self))
  }

  /// As the author would write it.
  pub fn shown(&self) -> String {
    match self {
      Self::Int => "int".into(),
      Self::Float => "float".into(),
      Self::Bool => "bool".into(),
      Self::Text => "str".into(),
      Self::Choice(all) => format!(
        "Literal[{}]",
        all.iter().map(|one| format!("{one:?}")).collect::<Vec<_>>().join(", ")
      ),
      Self::Quantity(one) => one.name.to_string(),
      Self::Thing(kinds) => kinds.0[0].name.to_string(),
      Self::Geometry(name) => name.to_string(),
      Self::Table(table) => {
        let name = if table.fixed { "Mapping" } else { "dict" };
        let of = match table.view {
          View::Table => "",
          View::Keys => "the keys of ",
          View::Values => "the values of ",
          View::Items => "the items of ",
        };
        format!("{of}{name}[{}, {}]", table.key.shown(), table.value.shown())
      }
      Self::List(of) if **of == Self::Unknown => "an empty list".into(),
      Self::List(of) => format!("list[{}]", of.shown()),
      Self::Links(of) => format!("Links[{}]", of.shown()),
      Self::Tuple(all) => format!("tuple[{}]", all.iter().map(Self::shown).collect::<Vec<_>>().join(", ")),
      Self::Maybe(of) => format!("{} | None", of.shown()),
      Self::Nothing => "None".into(),
      Self::Unknown => "a value of an unknown type".into(),
      other => format!("{other:?}"),
    }
  }

  /// The locals that hold a value.
  pub fn slots(&self) -> Vec<ValType> {
    match self {
      Self::Int => vec![ValType::I64],
      Self::Float | Self::Bearing | Self::Height | Self::Quantity(_) => vec![ValType::F64],
      Self::Tuple(all) => all.iter().flat_map(Self::slots).collect(),
      Self::Maybe(of) => [vec![ValType::I32], of.slots()].concat(),
      Self::Nothing | Self::Unknown => vec![],
      _ => vec![ValType::I32],
    }
  }

  /// Bytes from one value to the next in a list.
  pub fn stride(&self) -> i32 {
    8 * self.slots().len() as i32
  }

  /// What it holds, if it is one value after the other.
  pub const fn holds(&self) -> Option<&Self> {
    match self {
      Self::List(of) | Self::Links(of) => Some(of),
      _ => None,
    }
  }

  const fn inside(&self) -> Option<&Self> {
    match self {
      Self::List(of) | Self::Links(of) | Self::Maybe(of) => Some(of),
      _ => None,
    }
  }

  /// Whether a part of it is known only from a later line.
  pub fn is_open(&self) -> bool {
    match self {
      Self::Nothing | Self::Unknown => true,
      Self::Table(table) => table.value.has_unknown(),
      Self::Tuple(all) => all.iter().any(Self::is_open),
      other => other.inside().is_some_and(Self::is_open),
    }
  }

  /// Whether it has a list in it of which nobody knows what it holds.
  pub fn has_unknown(&self) -> bool {
    match self {
      Self::Unknown => true,
      Self::Table(table) => table.value.has_unknown(),
      Self::Tuple(all) => all.iter().any(Self::has_unknown),
      other => other.inside().is_some_and(Self::has_unknown),
    }
  }

  /// How many types it is made of.
  pub fn size(&self) -> usize {
    1 + match self {
      Self::Table(table) => table.key.size() + table.value.size(),
      Self::Tuple(all) => all.iter().map(Self::size).sum(),
      other => other.inside().map_or(0, Self::size),
    }
  }

  pub const fn is_number(&self) -> bool {
    matches!(self, Self::Int | Self::Float | Self::Bool)
  }

  pub const fn is_text(&self) -> bool {
    matches!(self, Self::Text | Self::Choice(_))
  }

  /// Whether one value of it can come before another.
  pub const fn has_order(&self) -> bool {
    matches!(self, Self::Int | Self::Float | Self::Height | Self::Quantity(_))
  }

  /// The type that holds values of both, if there is one.
  pub fn join(&self, other: &Self) -> Option<Self> {
    if self == other {
      return Some(self.clone());
    }
    let boxed = |one: &Self, two: &Self| Some(Box::new(one.join(two)?));
    Some(match (self, other) {
      (Self::Unknown, one) | (one, Self::Unknown) => one.clone(),
      (Self::Nothing, Self::Maybe(of)) | (Self::Maybe(of), Self::Nothing) => Self::Maybe(of.clone()),
      (Self::Nothing, one) | (one, Self::Nothing) => one.clone().maybe(),
      (Self::Maybe(one), Self::Maybe(two)) => Self::Maybe(boxed(one, two)?),
      (Self::Maybe(one), two) | (two, Self::Maybe(one)) => Self::Maybe(boxed(one, two)?),
      (Self::Place | Self::Surveyed | Self::MaybeSurveyed, Self::Ground)
      | (Self::Ground, Self::Place | Self::Surveyed | Self::MaybeSurveyed) => Self::Ground,
      (Self::Geometry("GeoLineZ"), Self::Geometry("GeoLine"))
      | (Self::Geometry("GeoLine"), Self::Geometry("GeoLineZ")) => Self::Geometry("GeoLine"),
      (Self::Geometry("GeoLineMaybeZ"), Self::Geometry("GeoLine"))
      | (Self::Geometry("GeoLine"), Self::Geometry("GeoLineMaybeZ")) => Self::Geometry("GeoLine"),
      (Self::Int, Self::Bool) | (Self::Bool, Self::Int) => Self::Int,
      (one, two) if one.is_text() && two.is_text() => Self::Text,
      (Self::Thing(one), Self::Thing(two)) => {
        let both = one.0.iter().position(|kind| two.is(kind.number))?;
        Self::Thing(Kinds(one.0[both..].into()))
      }
      // Any dict can be read as a fixed one, and never the other way round.
      (Self::Table(one), Self::Table(two)) if (&one.key, &one.value, one.view) == (&two.key, &two.value, two.view) => {
        Self::Table(Box::new(Table {
          fixed: one.fixed || two.fixed,
          ..(**one).clone()
        }))
      }
      // What lies in memory already keeps its form.
      (Self::List(one), Self::List(two)) if one.is_open() || two.is_open() => Self::List(boxed(one, two)?),
      // Things and texts all look the same there, and nobody can put another
      // kind into a tuple.
      (Self::Links(one), Self::Links(two)) => {
        let joined = boxed(one, two)?;
        (one.slots() == two.slots() && joined.slots() == one.slots()).then_some(Self::Links(joined))?
      }
      (Self::Tuple(one), Self::Tuple(two)) if one.len() == two.len() => {
        Self::Tuple(one.iter().zip(two).map(|(a, b)| a.join(b)).collect::<Option<_>>()?)
      }
      _ => return None,
    })
  }

  /// The same type, in which nobody can write to a dict.
  pub fn read_only(&self) -> Self {
    match self {
      Self::Table(table) => Self::Table(Box::new(Table {
        key: table.key.clone(),
        value: table.value.read_only(),
        view: table.view,
        fixed: true,
      })),
      Self::List(of) => Self::List(Box::new(of.read_only())),
      Self::Links(of) => Self::Links(Box::new(of.read_only())),
      Self::Maybe(of) => of.read_only().maybe(),
      Self::Tuple(all) => Self::Tuple(all.iter().map(Self::read_only).collect()),
      other => other.clone(),
    }
  }

  /// Whether a value of this type can stand where the other one is wanted.
  pub fn fits(&self, wanted: &Self) -> bool {
    self.join(wanted).as_ref() == Some(wanted)
  }
}
