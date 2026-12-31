//! Prints a layout as Rust: a type for each kind, which rules use. `build.rs`
//! of a crate with rules writes it into its output folder.

use std::fmt::Write;

use indexmap::IndexMap;

use crate::layout::{Callable, Held, Kind, Layout, Measure, Property, SHAPES, built_in, camel};

/// The file `kinds.rs`.
pub fn print(layout: &Layout) -> String {
  let words: Vec<_> = layout.words.iter().filter(|(file, _)| file.ends_with(".rs")).collect();
  let mut out = format!(
    "// {}\n\nuse loxodrome_rules::printed;\n\n\
     /// Stands for the schema: a rule holds for this one only.\npub const LAYOUT: &str = {:?};\n\
     /// Stands for what its measurements take and give.\npub const DECLARED: &str = {:?};\n\
     /// Stands for each file with words.\npub const WORDS: &[(&str, &str)] = &{words:?};\n",
    layout.head(),
    layout.digest(),
    layout.declared()
  );
  for (name, units) in &layout.quantities {
    if built_in(name).is_none() {
      let units: Vec<_> = units
        .iter()
        .map(|(unit, count)| format!("({unit:?}, {count:?})"))
        .collect();
      let _ = write!(
        out,
        "\nloxodrome_rules::quantity!(\n  /// A quantity of this schema.\n  {name},\n  &[{}]\n);\n",
        units.join(", ")
      );
    }
  }
  for (table, kind) in &layout.kinds {
    for (name, one) in &kind.properties {
      if let (Some(choices), true) = (&one.choices, one.of == *table) {
        let (_, first) = layout.number(name, one);
        choice(
          &mut out,
          &format!("{}{}", kind.class, camel(name)),
          choices,
          &one.about,
          first,
        );
      }
    }
    one_kind(&mut out, layout, table, kind);
  }
  measures(&mut out, layout);
  if layout.angles() {
    out.push_str(crate::angles::RUST);
  }
  out
}

/// A function for each measurement, for rules, and `make!` for the crate that
/// has them.
fn measures(out: &mut String, layout: &Layout) {
  let raw = |held: &Held| if layout.is_wide(held) { "f64" } else { "i32" };
  let (mut types, mut made) = (String::new(), String::new());
  let mut imports = IndexMap::<_, String>::new();
  for Callable { from, name, one } in &layout.callable() {
    let takes = |each: &dyn Fn(&str, &Held) -> String| {
      let all = one.takes.iter().map(|(own, held)| each(own, held));
      all.collect::<Vec<_>>().join(", ")
    };
    let raws = takes(&|own, held| format!("{own}: {}", raw(held)));
    let _ = write!(
      out,
      "\n/// {}\n///\n/// # Errors\n/// A missing reading or an unusable drawing can leave a gap. Propagate its reason with `?`.\npub fn {name}({}) -> loxodrome_rules::Known<{}> {{\n  \
       printed::measured(|| measure::{name}({}))\n}}\n",
      one.about,
      takes(&|own, held| format!("{own}: {}", held_as(held, true))),
      gives(one),
      takes(&|own, _| format!("printed::Passed::out({own})")),
    );
    let from_there = imports.entry(*from).or_default();
    let _ = writeln!(from_there, "      {name}({raws}) -> {};", raw(&one.gives));
    if *from == "core" {
      continue;
    }
    let _ = writeln!(
      types,
      "  pub type {name} = fn({}) -> loxodrome_rules::Known<{}>;",
      takes(&|_, held| held_as(held, false)),
      gives(one)
    );
    let _ = write!(
      made,
      "  (@ {name}) => {{\n    #[allow(dead_code)]\n    const _: () = {{\n      const MADE: $crate::kinds::makes::{name} = $crate::{name};\n      \
       #[cfg_attr(target_arch = \"wasm32\", unsafe(export_name = \"measure.{name}\"))]\n      \
       pub extern \"C\" fn made({raws}) -> {} {{\n        loxodrome_rules::printed::made(|| MADE({}))\n      }}\n    }};\n  }};\n",
      raw(&one.gives),
      takes(&|own, _| format!("loxodrome_rules::printed::taken({own})")),
    );
  }
  let imports = imports
    .iter()
    .map(|(from, all)| format!("    {from:?} {{\n{all}    }}\n"));
  let _ = write!(
    out,
    "\nmod measure {{\n  loxodrome_rules::imports! {{\n{}  }}\n}}\n",
    imports.collect::<String>()
  );
  if layout.measures.is_empty() {
    return;
  }
  let _ = write!(
    out,
    "\n/// What a function has to be that makes each of them.\n#[allow(non_camel_case_types)]\n\
     pub mod makes {{\n  #[allow(unused_imports)]\n  use super::*;\n{types}}}\n\n\
     /// The crate that has measurements says which: `kinds::make!(sag);` at its top.\n\
     #[allow(unused_macros)]\nmacro_rules! make {{\n{made}  ($($name:ident),+ $(,)?) => {{\n    \
     $($crate::kinds::make!(@ $name);)+\n    #[cfg(target_arch = \"wasm32\")]\n    #[used]\n    \
     #[unsafe(link_section = \"stamp\")]\n    \
     static STAMP: [u8; 8] = loxodrome_rules::printed::of_schema([$crate::kinds::LAYOUT, $crate::kinds::DECLARED]).to_le_bytes();\n  }};\n}}\n\
     #[allow(unused_imports)]\npub(crate) use make;\n"
  );
}

fn gives(one: &Measure) -> String {
  let holds = held_as(&one.gives, false);
  if one.optional {
    format!("Option<{holds}>")
  } else {
    holds
  }
}

/// Its type. `any`: a shape stands for each thing that has it.
fn held_as(held: &Held, any: bool) -> String {
  let what = held.what.as_str();
  let is_shape = SHAPES.contains(&what);
  let one = match what {
    "Place" => "loxodrome_rules::Place".to_owned(),
    "number" => "f64".to_owned(),
    "whole number" => "i64".to_owned(),
    "yes or no" => "bool".to_owned(),
    _ if is_shape && any && !held.list => format!("impl loxodrome_rules::{what}"),
    _ if is_shape => format!("loxodrome_rules::Any{what}"),
    _ if built_in(what).is_some() => format!("loxodrome_rules::{what}"),
    _ => what.to_owned(),
  };
  match (held.list, any) {
    (false, _) => one,
    (true, true) => format!("&[{one}]"),
    (true, false) => format!("Vec<{one}>"),
  }
}

fn choice(out: &mut String, class: &str, choices: &[String], about: &str, first: usize) {
  let names: Vec<_> = choices.iter().map(|choice| variant(choice)).collect();
  let _ = write!(
    out,
    "\n/// {about}\n#[derive(Debug, Clone, Copy, PartialEq, Eq)]\npub enum {class} {{\n  {},\n}}\n\n\
     impl printed::Said for {class} {{\n  fn said(self) -> loxodrome_rules::Json {{\n    {choices:?}[self as usize].into()\n  }}\n}}\n",
    names.join(",\n  "),
  );
  // Use the same text numbers as the accessor, on either side of a test.
  let _ = writeln!(
    out,
    "impl From<{class}> for loxodrome_rules::TextPattern<'_> {{\n  fn from(value: {class}) -> Self {{\n    Self::Field(printed::choice_text({first}, value as i32))\n  }}\n}}\nimpl {class} {{"
  );
  for method in ["contains", "starts_with", "ends_with"] {
    let _ = writeln!(
      out,
      "  pub fn {method}<'a>(self, part: impl Into<loxodrome_rules::TextPattern<'a>>) -> bool {{\n    printed::choice_text({first}, self as i32).{method}(part)\n  }}"
    );
  }
  out.push_str("}\n");
}

/// `RopeNet` for `rope-net`.
pub(crate) fn variant(choice: &str) -> String {
  let parts = choice.split(|letter: char| !letter.is_ascii_alphanumeric());
  let name: String = parts.filter(|part| !part.is_empty()).map(camel).collect();
  // `Self` is a word of the language, and no name begins with a digit.
  if name == "Self" || name.starts_with(|first: char| first.is_ascii_digit()) {
    return format!("Is{name}");
  }
  name
}

fn one_kind(out: &mut String, layout: &Layout, table: &str, kind: &Kind) {
  let class = &kind.class;
  let drawing = kind
    .properties
    .iter()
    .find(|(_, p)| p.geometry().is_some())
    .map(|(name, p)| (name, &p.holds));
  let _ = write!(
    out,
    "\n/// {}\n#[derive(Debug, Clone, Copy, PartialEq, Eq)]\npub struct {class}(i32);\n\n\
     impl loxodrome_rules::Thing for {class} {{\n  const TABLE: &'static str = {table:?};\n  const DRAWING: Option<(&'static str,&'static str)> = {drawing:?};\n  const KINDS: &'static [i32] = &{:?};\n  \
     fn at(number: i32) -> Self {{\n    Self(number)\n  }}\n  fn number(self) -> i32 {{\n    self.0\n  }}\n}}\n",
    kind.about,
    layout.covers(table),
  );
  if kind.spatial_base() == "line"
    && kind
      .properties
      .values()
      .any(|p| p.geometry().is_some() && p.holds.ends_with("_z"))
  {
    let _ = writeln!(out, "\nimpl loxodrome_rules::WithSurvey for {class} {{}}");
  }
  if kind.spatial_base() != "none" {
    let _ = writeln!(out, "\nimpl loxodrome_rules::{} for {class} {{}}", camel(&kind.shape));
  }
  for base in &kind.is {
    let base = &layout.kinds[base].class;
    let _ = write!(
      out,
      "\nimpl ::std::convert::From<{class}> for {base} {{\n  fn from(one: {class}) -> Self {{\n    Self(one.0)\n  }}\n}}\n"
    );
  }
  let _ = write!(
    out,
    "\nimpl {class} {{\n  /// One in an example, with its positions in meters east and north.\n  \
     pub fn draw(id: &str, at: &[(f64, f64)]) -> loxodrome_rules::Drawn {{\n    loxodrome_rules::Drawn::new::<Self>(id, at)\n  }}\n"
  );
  for (name, one) in &kind.properties {
    let holds = holds(layout, name, one);
    let said = if one.link == "one" {
      "printed::To"
    } else {
      "printed::Several"
    };
    let drawn = if one.geometry().is_some() {
      "loxodrome_rules::Json".into()
    } else {
      match (one.link.as_str(), one.optional) {
        ("", false) => holds.clone(),
        ("", true) => format!("Option<{holds}>"),
        (_, false) => format!("{said}<{holds}>"),
        (_, true) => format!("Option<{said}<{holds}>>"),
      }
    };
    let upper = name.to_uppercase();
    let (number, _) = layout.number(name, one);
    let _ = write!(
      out,
      "\n  /// {}\n  pub const {upper}: printed::Property<{drawn}> = printed::Property::new({name:?}, {number});\n",
      one.comment()
    );
    if one.geometry().is_some() {
      let number = layout.number(name, one).0;
      let read = format!("{holds}::read(self.0, {number})");
      let (gives, read) = if one.required {
        (holds.clone(), format!("printed::drawn({read})"))
      } else {
        (format!("Option<{holds}>"), read)
      };
      let _ = writeln!(
        out,
        "\n  /// {}\n  pub fn {name}(self) -> {gives} {{\n    {read}\n  }}",
        one.comment()
      );
      continue;
    }
    let (gives, read) = read(layout, name, one, &holds);
    if one.required && one.link.is_empty() {
      let number = layout.number(name, one).0;
      let _ = write!(
        out,
        "\n  /// {}\n  pub fn {name}(self) -> {gives} {{\n    printed::required(self.0, {number})\n  }}\n",
        one.comment()
      );
      continue;
    }
    let _ = write!(
      out,
      "\n  /// {}\n  ///\n  /// # Errors\n  /// An omitted value, incomplete link or missing target leaves a gap. Propagate it with `?`.\n  pub fn {name}(self) -> loxodrome_rules::Known<{gives}> {{\n    {read}\n  }}\n",
      one.comment()
    );
  }
  out.push_str("}\n");
}

/// The type of a property, or of the things that it leads to.
fn holds(layout: &Layout, name: &str, one: &Property) -> String {
  if let Some(geometry) = one.geometry() {
    return format!("loxodrome_rules::{geometry}");
  }
  if !one.link.is_empty() {
    return layout.kinds[&one.holds].class.clone();
  }
  if one.choices.is_some() {
    let of = &layout.kinds[&one.of];
    return format!("{}{}", of.class, camel(name));
  }
  match one.holds.as_str() {
    "int" => "i64",
    "float" => "f64",
    "bool" => "bool",
    "str" => "String",
    quantity if built_in(quantity).is_some() => return format!("loxodrome_rules::{quantity}"),
    quantity => quantity,
  }
  .to_owned()
}

/// What reading a property gives, and how.
fn read(layout: &Layout, name: &str, one: &Property, holds: &str) -> (String, String) {
  let (number, first) = layout.number(name, one);
  let at = format!("self.0, {number}");
  if one.link == "several" {
    return (
      format!("Vec<{holds}>"),
      format!("printed::several({at}, {})", one.minimum()),
    );
  }
  // Examples supply a String. A rule reads a handle to the map's text.
  if one.holds == "str" && one.choices.is_none() {
    return if one.optional {
      (
        "Option<loxodrome_rules::Text>".into(),
        format!("printed::maybe_text({at})"),
      )
    } else {
      ("loxodrome_rules::Text".into(), format!("printed::text({at})"))
    };
  }
  let gives = if one.optional {
    format!("Option<{holds}>")
  } else {
    holds.to_owned()
  };
  let choices = one.choices.iter().flatten();
  let all: Vec<_> = choices.map(|choice| format!("{holds}::{}", variant(choice))).collect();
  let all = all.join(", ");
  let read = match (one.link.is_empty(), one.choices.is_some(), one.optional) {
    (false, _, false) => format!("printed::linked({at})"),
    (false, _, true) => format!("printed::maybe_linked({at})"),
    (true, false, false) => format!("printed::known({at})"),
    (true, false, true) => format!("printed::maybe({at})"),
    (true, true, false) => format!("printed::one_of({at}, {first}, &[{all}])"),
    (true, true, true) => format!("printed::maybe_one_of({at}, {first}, &[{all}])"),
  };
  (gives, read)
}
