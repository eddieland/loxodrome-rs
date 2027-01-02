//! Prints a layout as Python: a class for each kind, which rules import.

use std::collections::BTreeSet;
use std::fmt::Write;

use sha2::{Digest, Sha256};

use crate::layout::{Callable, Held, Layout, Property, SHAPES, built_in};

/// The file `kinds.py`.
pub fn print(layout: &Layout) -> String {
  let text = source(layout, false);
  format!("# loxodrome kinds.py sha256 {}\n{text}", sha256(&text))
}

fn sha256(text: &str) -> String {
  let mut hex = String::with_capacity(64);
  for byte in Sha256::digest(text) {
    let _ = write!(hex, "{byte:02x}");
  }
  hex
}

/// Only for comparing a file from a checkout without the original cache
/// receipt.
pub fn released(layout: &Layout) -> String {
  source(layout, true)
}

fn source(layout: &Layout, legacy: bool) -> String {
  let mut names = BTreeSet::from(["Schema"]);
  let mut body = String::new();
  for (name, units) in &layout.quantities {
    if layout.implicit.contains(name) {
      names.insert(name);
      continue;
    }
    if built_in(name).is_some() {
      if layout
        .kinds
        .values()
        .flat_map(|kind| kind.properties.values())
        .any(|one| one.holds == *name)
      {
        names.insert(name);
      }
      continue;
    }
    names.insert("Quantity");
    let units: Vec<_> = units.iter().map(|(unit, count)| format!("{unit:?}: {count}")).collect();
    let _ = write!(
      body,
      "\n\nclass {name}(Quantity):\n    \"\"\"A quantity of this schema.\"\"\"\n\n    units = {{{}}}\n",
      units.join(", ")
    );
  }
  for (table, kind) in &layout.kinds {
    let base = kind.is.first().map_or_else(
      || {
        let base = match kind.spatial_base() {
          _ if legacy && kind.properties.values().any(|p| p.geometry().is_some() && !p.required) => "Thing",
          "none" => "Thing",
          "point" => "Point",
          "line" => "Line",
          _ => "Area",
        };
        names.insert(base);
        base
      },
      |base| layout.kinds[base].class.as_str(),
    );
    let _ = write!(
      body,
      "\n\nclass {}({base}):\n    \"\"\"{}\"\"\"\n",
      kind.class,
      escaped(&kind.about)
    );
    for (name, one) in kind.properties.iter().filter(|(_, one)| one.of == *table) {
      let (holds, made) = if let Some(geometry) = one.geometry() {
        names.insert(geometry);
        (
          if one.required {
            geometry.to_owned()
          } else {
            format!("{geometry} | None")
          },
          "value()".to_owned(),
        )
      } else {
        said(layout, one)
      };
      names.extend((one.link == "several").then_some("Links"));
      names.insert(match (one.link.as_str(), &one.reverse_of) {
        ("", _) => "value",
        (_, None) => "link",
        (_, Some(_)) => "reverse",
      });
      // Keep the author's property text intact for schema introspection.
      let note = match if legacy { "" } else { one.link_comment() } {
        "" => String::new(),
        text => format!("    # {text}\n"),
      };
      let _ = write!(
        body,
        "\n{note}    {name}: {holds} = {made}\n    \"{}\"\n",
        escaped(&one.about)
      );
    }
  }
  let words = if legacy {
    layout.callable_from(include_str!("engine-0.1.0.toml"))
  } else {
    layout.callable()
  };
  for one in words {
    measure(&mut body, &mut names, &one);
  }
  if !legacy && layout.angles() {
    names.extend(["Line", "Place"]);
    body.push_str(crate::angles::PYTHON);
  }
  let abc = if body.contains(": Iterable[") {
    "from collections.abc import Iterable\n"
  } else {
    ""
  };
  let typing = if body.contains(": Literal[") {
    "from typing import Literal\n"
  } else {
    ""
  };
  let blank = if abc.is_empty() && typing.is_empty() { "" } else { "\n" };
  let by: Vec<_> = layout.limits_by.iter().map(|name| format!("{name:?},")).collect();
  format!(
    "\"\"\"{}\"\"\"\n\nfrom __future__ import annotations\n\n{abc}{typing}{blank}from loxodrome.rules import {}\n\nSCHEMA = Schema(\"{}\", version={}, limits_by=({}))\n{body}",
    escaped(&layout.head()),
    names.into_iter().collect::<Vec<_>>().join(", "),
    escaped(&layout.name),
    layout.version,
    by.join(" ")
  )
}

/// A function without a body: `@measurement` reads its types, and asks the
/// module. `@engine_word` does the same with the engine.
fn measure(body: &mut String, names: &mut BTreeSet<&str>, Callable { from, name, one }: &Callable) {
  let above = if *from == "core" { "engine_word" } else { "measurement" };
  names.insert(above);
  let mut held = |held: &Held, list: &str| {
    let what = match held.what.as_str() {
      "number" => "float",
      "whole number" => "int",
      "yes or no" => "bool",
      what => what,
    };
    let from_lox = SHAPES.iter().chain(&["Place"]).find(|own| **own == what);
    names.extend(from_lox.copied().or_else(|| built_in(what).map(|_| "Length")));
    if held.list {
      format!("{list}[{what}]")
    } else {
      what.to_owned()
    }
  };
  let takes: Vec<_> = one
    .takes
    .iter()
    .map(|(name, one)| format!("{name}: {}", held(one, "Iterable")))
    .collect();
  let gives = held(&one.gives, "list");
  let _ = write!(
    body,
    "\n\n@{above}\ndef {name}({}) -> {gives}{}:\n    \"\"\"{}\"\"\"\n    raise NotImplementedError\n",
    takes.join(", "),
    if one.optional { " | None" } else { "" },
    escaped(&one.about)
  );
}

/// The type of a property, and what makes it.
fn said(layout: &Layout, one: &Property) -> (String, String) {
  let or_none = |holds: String| if one.optional { holds + " | None" } else { holds };
  if one.link.is_empty() {
    let holds = one.choices.as_ref().map_or_else(
      || one.holds.clone(),
      |choices| {
        let choices: Vec<_> = choices.iter().map(|one| format!("\"{}\"", escaped(one))).collect();
        format!("Literal[{}]", choices.join(", "))
      },
    );
    let made = one
      .unit
      .as_ref()
      .map_or("value()".to_owned(), |unit| format!("value(unit={unit:?})"));
    return (or_none(holds), made);
  }
  let kind = &layout.kinds[&one.holds].class;
  let made = match &one.reverse_of {
    Some(turned) => format!("reverse(lambda: {kind}.{turned})"),
    None if one.minimum() > 0 => format!("link(at_least={})", one.minimum()),
    None => "link()".to_owned(),
  };
  let holds = if one.link == "several" {
    format!("Links[{kind}]")
  } else {
    kind.clone()
  };
  (or_none(holds), made)
}

/// A text between quotes in Python, whatever is in it.
fn escaped(text: &str) -> String {
  let mut out = String::new();
  for letter in text.chars() {
    match letter {
      '\\' | '"' => out.extend(['\\', letter]),
      _ if letter.is_control() || ['\u{2028}', '\u{2029}'].contains(&letter) => {
        let _ = write!(out, "\\u{:04x}", u32::from(letter));
      }
      _ => out.push(letter),
    }
  }
  out
}

#[cfg(test)]
mod tests {
  use super::print;
  use crate::read;

  #[test]
  fn kinds_digest() {
    assert_eq!(
      super::sha256("abc"),
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
  }

  #[test]
  fn implicit_and_explicit_quantities() {
    let header = "name='park'\nversion=1\ncrs='OGC:CRS84'\n";
    let plain = read("park", header).unwrap();
    assert_eq!(plain.quantities.len(), 1);
    let chute = "[kind.Chute]\nabout='A slide.'\n[kind.Chute.grade]\nabout='Slope.'\nholds='Slope'\nunit='pct'";
    let measure = "[measure.steepness]\nabout='How steep.'\ntakes={line='Line'}\ngives='Slope'\n";
    let implicit = read("park", &format!("{header}{measure}")).unwrap();
    assert_eq!(implicit.quantities["Slope"]["pct"], 10.);
    assert!(print(&implicit).contains("Schema, Slope, Thing"));
    assert!(!print(&implicit).contains("class Slope"));
    let own = read("park", &format!("{header}[quantity.Slope]\nunits={{pct=1}}\n{chute}")).unwrap();
    assert_eq!(own.quantities["Slope"]["pct"], 1.);
    assert!(print(&own).contains("class Slope(Quantity)"));
  }

  /// A map rounds a column to whole base units, so 5.04 pct would pass 5.
  #[test]
  fn no_column_holds_a_later_quantity() {
    let read_with = |own: &str, holds: &str, unit: &str| {
      read(
        "park",
        &format!(
          "name='park'\nversion=1\ncrs='OGC:CRS84'\n{own}[kind.Chute]\nabout='A slide.'\n\
           [kind.Chute.grade]\nabout='Its survey.'\nholds='{holds}'\nunit='{unit}'\n"
        ),
      )
    };
    let measure = "[measure.some]\nabout='Some.'\ntakes={line='Line'}\ngives=";
    for (name, scales) in loxodrome_digest::units::QUANTITIES {
      for (unit, _) in scales {
        if name == "Length" {
          assert!(read_with("", name, unit).is_ok());
          continue;
        }
        let word = unit.replace('/', "_per_");
        let says = format!(
          "Chute.grade holds {name}, which a column cannot do yet. \
           Record holds = \"number\" and write {word}(chute.grade) in the rule"
        );
        // Also when a measurement brings the table of this kind.
        for own in [String::new(), format!("{measure}'{name}'\n")] {
          let refused = read_with(&own, name, unit).unwrap_err();
          assert!(refused.contains(&says), "{refused}");
        }
        let own = format!("[quantity.{name}]\nunits={{small=1, '{unit}'=7}}\n");
        let park = read_with(&own, name, unit).unwrap();
        assert_eq!(park.quantities[name][*unit], 7.);
        // The engine refuses a layout from elsewhere that leaves the table out.
        let mut layout: serde_json::Value = serde_json::from_str(&park.json()).unwrap();
        layout["quantities"].as_object_mut().unwrap().remove(name);
        layout["digest"] = loxodrome_digest::of_layout(&layout).into();
        let says = says.replace("Chute.", "chute.");
        assert_eq!(
          loxodrome_engine::schema::Schema::read(&layout.to_string()).err(),
          Some(says)
        );
      }
    }
    assert!(read_with("[quantity.Angle]\n", "Angle", "deg").is_ok());
  }
}
