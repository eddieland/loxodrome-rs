//! Prints a layout as TypeScript: a class for each kind, which rules import.

use std::fmt::Write;

use crate::layout::{Callable, Held, Kind, Layout, Property, SHAPES, built_in, camel};

/// The file `kinds.ts`. What begins with `_` in it is not for rules: no
/// property can be called that.
pub fn print(layout: &Layout) -> String {
  let mut out = format!(
    "// {}\n\nimport * as lox from \"loxodrome/rules\";\n\n\
     /** Stands for the schema: a rule holds for this one only. */\nexport const LAYOUT = {:?};\n\
     /** Stands for what its measurements take and give. */\nexport const DECLARED = {:?};\n",
    layout.head(),
    layout.digest(),
    layout.declared()
  );
  for (name, units) in &layout.quantities {
    if built_in(name).is_none() {
      let names: Vec<_> = units.keys().map(|unit| format!("{unit:?}")).collect();
      let units: Vec<_> = units.iter().map(|(unit, count)| format!("{unit:?}: {count}")).collect();
      let _ = write!(
        out,
        "\n/** A quantity of this schema. */\nexport class {name} extends lox.Quantity<{name:?}, {}> {{\n  \
         static readonly units = {{ {} }};\n}}\n",
        names.join(" | "),
        units.join(", ")
      );
    }
  }
  // A class has to stand below the one that it extends.
  let mut kinds: Vec<_> = layout.kinds.iter().collect();
  kinds.sort_by_key(|(_, kind)| kind.is.len());
  for (table, kind) in kinds {
    one_kind(&mut out, layout, table, kind);
  }
  for one in layout.callable() {
    measure(&mut out, layout, &one);
  }
  if layout.angles() {
    out.push_str(crate::angles::TYPESCRIPT);
  }
  out
}

/// A function that asks a measurement. `read.mjs` knows it by its line.
fn measure(out: &mut String, layout: &Layout, Callable { from, name, one }: &Callable) {
  let types = |held: &Held| if layout.is_wide(held) { "d" } else { "i" };
  let (mut takes, mut given) = (Vec::new(), Vec::new());
  for (own, held) in &one.takes {
    let own = low(own);
    takes.push(format!(
      "{own}: {}{}",
      if held.list { "readonly " } else { "" },
      held_as(held)
    ));
    given.push(match (held.what.as_str(), held.list) {
      ("whole number", true) => format!("{own}.map(lox._whole)"),
      ("whole number", false) => format!("lox._whole({own})"),
      _ => own,
    });
  }
  let make = match held_one(&one.gives.what).as_str() {
    _ if one.gives.what == "whole number" => "lox._whole".to_owned(),
    "number" => "Number".to_owned(),
    "boolean" => "lox._yes".to_owned(),
    class if layout.kinds.values().any(|kind| kind.class == class) => format!("lox._kind({class})"),
    class @ ("lox.Line" | "lox.Thing") => format!("lox._any({class})"),
    class => format!("(raw) => new {class}(raw)"),
  };
  let is_wide = layout.is_wide(&Held {
    what: one.gives.what.clone(),
    list: false,
  });
  let _ = write!(
    out,
    "\n/** {} */\nexport const {} = ({}): {}{} => lox._measured{}(\"{from}.{name}\", \"{}-{}\", [{}], {});\n",
    comment(&one.about),
    low(name),
    takes.join(", "),
    held_as(&one.gives),
    if one.optional { " | null" } else { "" },
    if one.optional { "OrNone" } else { "" },
    one.takes.values().map(types).collect::<String>(),
    types(&one.gives),
    given.join(", "),
    if one.gives.list {
      format!("lox._all({make}, {is_wide})")
    } else {
      make
    },
  );
}

fn held_as(held: &Held) -> String {
  held_one(&held.what) + if held.list { "[]" } else { "" }
}

/// The type of one, without the list.
fn held_one(what: &str) -> String {
  match what {
    "number" | "whole number" => "number".to_owned(),
    "yes or no" => "boolean".to_owned(),
    _ if what == "Place" || SHAPES.contains(&what) || built_in(what).is_some() => format!("lox.{what}"),
    class => class.to_owned(),
  }
}

fn one_kind(out: &mut String, layout: &Layout, table: &str, kind: &Kind) {
  let class = &kind.class;
  let base = kind.is.first().map_or_else(
    || match kind.spatial_base() {
      "none" => "lox.Thing".to_owned(),
      shape => format!("lox.{}", camel(shape)),
    },
    |base| layout.kinds[base].class.clone(),
  );
  let drawing = kind
    .properties
    .iter()
    .find(|(_, p)| p.geometry().is_some())
    .map_or_else(
      || "null".to_owned(),
      |(name, p)| format!("[{:?}, {:?}]", low(name), p.holds),
    );
  let names = kind.properties.keys().map(|name| format!("{}: {name:?}", low(name)));
  let _ = write!(
    out,
    "\n/** {} */\nexport class {class} extends {base} {{\n  \
     static override readonly _table: string = {table:?};\n  static override readonly _drawing: readonly [string,string] | null = {drawing};\n  \
     static override readonly _kinds: readonly number[] = {:?};\n  \
     static override readonly _names: Readonly<Record<string, string>> = {{ {} }};\n  \
     declare static readonly _values: {{\n",
    comment(&kind.about),
    layout.covers(table),
    names.collect::<Vec<_>>().join(", ")
  );
  for (name, one) in kind.properties.iter().filter(|(_, one)| one.reverse_of.is_none()) {
    let said = match one.link.as_str() {
      "" if one.geometry().is_some() => "unknown".into(),
      "" => holds(one),
      "one" => "string".to_owned(),
      _ => "readonly string[]".to_owned(),
    };
    let _ = writeln!(out, "    readonly {}?: {said}{};", low(name), or_null(one));
  }
  out.push_str("  };\n");
  if kind
    .properties
    .values()
    .any(|p| p.required && p.geometry().is_some() && p.holds.ends_with("_z"))
  {
    out.push_str("  declare readonly _survey: true;\n");
  }
  let own = || kind.properties.iter().filter(|(_, one)| one.of == table);
  for (name, one) in own().filter(|(_, one)| !one.link.is_empty()) {
    let to = &layout.kinds[&one.holds].class;
    let (number, _) = layout.number(name, one);
    let minimum = if one.link == "several" && one.reverse_of.is_none() {
      format!(", minimum: {}", one.minimum())
    } else {
      String::new()
    };
    let _ = writeln!(
      out,
      "  /** {} */\n  static readonly {}: lox.Link<{class}, {to}> = {{ name: {name:?}, number: {number}, from: {class}, to: () => {to}{minimum} }};",
      comment(&one.comment()),
      low(name)
    );
  }
  for (name, one) in own() {
    // A text that can be anything has no number that a module could know.
    if one.holds != "str" || one.choices.is_some() {
      let (gives, read) = read(layout, name, one);
      let _ = write!(
        out,
        "\n  /** {} */\n  get {}(): {gives} {{\n    return {read};\n  }}\n",
        comment(&one.comment()),
        low(name)
      );
    }
  }
  out.push_str("}\n");
}

/// `ageGroup` for `age_group`.
fn low(name: &str) -> String {
  let name = camel(name);
  name[..1].to_lowercase() + &name[1..]
}

/// A text that does not end its comment.
fn comment(text: &str) -> String {
  text.replace("*/", "* /")
}

fn or_null(one: &Property) -> &str {
  if one.optional { " | null" } else { "" }
}

/// The type of a value.
fn holds(one: &Property) -> String {
  if let Some(geometry) = one.geometry() {
    return format!("lox.{geometry}");
  }
  if let Some(choices) = &one.choices {
    return choices
      .iter()
      .map(|choice| text(choice))
      .collect::<Vec<_>>()
      .join(" | ");
  }
  match one.holds.as_str() {
    "int" | "float" => "number".to_owned(),
    "bool" => "boolean".to_owned(),
    "str" => "string".to_owned(),
    quantity if built_in(quantity).is_some() => format!("lox.{quantity}"),
    quantity => quantity.to_owned(),
  }
}

/// A text between quotes.
fn text(text: &str) -> String {
  serde_json::Value::from(text).to_string()
}

/// What reading a property gives, and how.
fn read(layout: &Layout, name: &str, one: &Property) -> (String, String) {
  let (number, first) = layout.number(name, one);
  if let Some(geo) = one.geometry() {
    let nullable = if one.required { "" } else { " | null" };
    let demand = if one.required { "!" } else { "" };
    let survey = match geo {
      "GeoLineZ" => 1,
      "GeoLineMaybeZ" => 2,
      "GeoPoint" => 3,
      "GeoPolygon" => 4,
      _ => 0,
    };
    return (
      format!("lox.{geo}{nullable}"),
      format!("lox._geometry(this, {number}, {survey}, lox.{geo}){demand}"),
    );
  }
  let or_none = or_null(one);
  let known = |read: String, reason: &str| {
    if one.optional {
      read
    } else {
      format!("lox._there({read}, \"{reason}\", this, {number})")
    }
  };
  if !one.link.is_empty() {
    let kind = &layout.kinds[&one.holds].class;
    if one.link == "several" {
      let read = format!("lox._several(this, {number}, {kind}, {})", one.minimum());
      if one.required {
        // _several checks the minimum before returning. Keep array
        // semantics (including possibly missing later indices).
        let list = format!("{kind}[] & {{ readonly 0: {kind} }}");
        return (format!("readonly {list}"), format!("{read} as {list}"));
      }
      return (format!("readonly {kind}[]"), read);
    }
    let read = format!("lox._one(this, {number}, {kind})");
    return (format!("{kind}{or_none}"), known(read, "missing_link"));
  }
  let gives = holds(one);
  let read = if let Some(choices) = &one.choices {
    let all: Vec<_> = choices.iter().map(|choice| text(choice)).collect();
    format!("lox._text(this, {number}, {first}, [{}])", all.join(", "))
  } else {
    let make = match one.holds.as_str() {
      "int" | "float" => "Number",
      "bool" => "Boolean",
      _ => &format!("(count) => new {gives}(count)"),
    };
    format!("lox._number(this, {number}, {make})")
  };
  (format!("{gives}{or_none}"), known(read, "missing_value"))
}
