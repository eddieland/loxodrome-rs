//! Draft 2020-12 for the JSON input accepted by the engine.

#[cfg(test)]
mod tests;

use loxodrome_digest::LARGEST;
use loxodrome_engine::grid::{MAX_EXTENT_M, NDEG};
use serde_json::{Map, Value, json};

use crate::{Kind, Layout, Property};

const DRAFT: &str = "https://json-schema.org/draft/2020-12/schema";
const CHECKS: &str = "The loader checks for repeated ids. Where coverage permits, it checks that links \
  point to existing rows of the right kind. \
  It checks geometry extent (20 km from the first position), distinct line positions \
  and quantities after conversion to base units.";

impl Layout {
  /// Draft 2020-12 for a JSON map snapshot. Each entry of `$defs` also
  /// validates a row without the surrounding map. Loading the map and
  /// inspecting validation findings remains necessary for cross-row and
  /// geometric checks.
  pub fn json_schema(&self) -> Value {
    let mut fields = json!({
      "crs": {"const": self.crs},
      "covers": self.coverage(),
      "removed": {"type": "array", "items": {"type": "string"}, "uniqueItems": true}
    });
    let mut rows = Map::new();
    let mut units = json!({});
    let mut checks = Vec::new();
    for (name, kind) in self.tables() {
      rows.insert(name.clone(), self.row_schema(kind));
      fields[name] = json!({"type": "array", "items": {"$ref": format!("#/$defs/{name}")}});
      let mut columns = json!({});
      for (key, p) in &kind.properties {
        if p.geometry().is_some() || !p.link.is_empty() || p.required || p.holds == "str" {
          continue;
        }
        // The loader looks up the unit only at a non-null value. Even an
        // unused, unknown unit on a missing table is harmless.
        columns[key] = json!(true);
        if let Some(scales) = self.quantities.get(&p.holds) {
          checks.push(unit_check(name, key, scales.keys().collect()));
        }
      }
      units[name] = json!({"type": "object", "properties": columns, "additionalProperties": false});
    }
    fields["units"] = json!({"type": "object", "properties": units, "additionalProperties": false});
    let mut schema = json!({
      "$schema": DRAFT, "title": format!("{} map (version {})", self.name, self.version),
      "description": format!("Supply [] for a known empty table. Omit an unknown table. {CHECKS}"),
      "type": "object", "properties": fields, "required": ["crs"], "additionalProperties": false,
      "$defs": rows
    });
    if !checks.is_empty() {
      schema["allOf"] = checks.into();
    }
    schema
  }

  fn coverage(&self) -> Value {
    let mut incoming = json!({});
    for (_, _, p) in self.all_properties() {
      if let Some(name) = &p.reverse_of
        && let Some(forward) = self.kinds.get(&p.holds).and_then(|k| k.properties.get(name))
      {
        incoming[format!("{}.{name}", forward.of)] = json!({"type": "number", "minimum": 0, "maximum": MAX_EXTENT_M});
      }
    }
    let names: Vec<_> = self.tables().map(|(name, _)| name).collect();
    let keys = if names.is_empty() {
      json!(false)
    } else {
      json!({"enum": names})
    };
    json!({
      "type": ["object", "null"],
      "description": "The loader checks that coverage outlines are simple and within 600 km of their first corner.",
      "properties": {
        "shell": shell(),
        "kinds": {
          "type": "object", "propertyNames": keys,
          "additionalProperties": {"anyOf": [{"const": "world"}, polygon()]}
        },
        "incoming_m": {"type": "object", "properties": incoming, "additionalProperties": false}
      },
      "required": ["shell"], "additionalProperties": false
    })
  }
}

fn unit_check(table: &str, name: &str, units: Vec<&String>) -> Value {
  json!({
    "if": {
      "required": [table],
      "properties": {(table): {"contains": {
        "required": [name], "properties": {(name): {"type": "number"}}
      }}}
    },
    "then": {
      "required": ["units"],
      "properties": {"units": {
        "required": [table], "properties": {(table): {
          "required": [name], "properties": {(name): {"enum": units}}
        }}
      }}
    }
  })
}

impl Layout {
  /// Standalone JSON Schemas for the rows of concrete tables, keyed by
  /// their names in a map. Each includes inherited fields. Check a whole
  /// map with the engine for units, link targets and other rows.
  pub fn row_schemas(&self) -> Map<String, Value> {
    self
      .tables()
      .map(|(name, kind)| {
        let mut row = self.row_schema(kind);
        row["$schema"] = DRAFT.into();
        (name.clone(), row)
      })
      .collect()
  }

  fn row_schema(&self, kind: &Kind) -> Value {
    let mut fields = json!({
      "id": {
        "type": "string", "minLength": 1, "maxLength": 64, "not": {"pattern": "[^!-~]"},
        "description": "Unique across all tables. Use printable ASCII without spaces."
      }
    });
    let mut required = vec!["id"];
    for (name, p) in &kind.properties {
      if p.reverse_of.is_some() {
        continue;
      }
      fields[name] = self.field(p);
      if p.required {
        required.push(name);
      }
    }
    json!({
      "title": kind.class, "description": format!("{} {CHECKS}", kind.about),
      "type": "object", "properties": fields, "required": required, "additionalProperties": false
    })
  }

  fn field(&self, p: &Property) -> Value {
    let mut description = p.comment();
    let mut field = if !p.link.is_empty() {
      let target = self.kinds.get(&p.holds).map_or(&p.holds, |k| &k.class);
      description.push_str(&format!(" Each id names a {target}."));
      if p.at_least > 0 {
        description.push_str(&format!(" Reading this list needs at least {} entries.", p.at_least));
      }
      links(p)
    } else if p.geometry().is_some() {
      description.push_str(" Longitude then latitude in integer nanodegrees. Use zero longitude at a pole.");
      if let (Some(unit), Some(datum)) = (&p.unit, &p.datum) {
        description.push_str(&format!(" Height in {unit} relative to {datum}."));
      }
      drawing(p)
    } else if let Some(choices) = &p.choices {
      json!({"type": "string", "enum": choices})
    } else {
      match p.holds.as_str() {
        "str" => json!({"type": "string"}),
        "bool" => json!({"type": "boolean"}),
        _ => {
          if let Some(unit) = &p.unit {
            description.push_str(&format!(
              " {} is displayed in {unit}. Specify the input unit under units.",
              p.holds
            ));
          }
          // Every unit factor is at least one. The actual, possibly tighter
          // bound applies after scaling and rounding the map value.
          let number = if p.holds == "int" { "integer" } else { "number" };
          json!({"type": number, "exclusiveMinimum": -LARGEST, "exclusiveMaximum": LARGEST})
        }
      }
    };
    // Even without may_be_none, null can mean unknown. Required fields
    // cannot be null. A null list supplies zero entries.
    if !p.required {
      field = json!({"anyOf": [field, {"type": "null"}]});
      if p.optional {
        description.push_str(" Null means none. Omit an unknown value.");
      }
    }
    field["description"] = description.into();
    field
  }
}

fn links(p: &Property) -> Value {
  // Both forms accept a bare id. The reader checks target identity later,
  // so an unresolved string need not itself pass the row id check.
  let mut list = json!({"type": "array", "items": {"type": "string"}});
  if p.link == "one" {
    list["maxItems"] = 1.into();
  }
  if p.required {
    list["minItems"] = 1.into();
  }
  json!({"anyOf": [{"type": "string"}, list]})
}

fn drawing(p: &Property) -> Value {
  match p.holds.as_str() {
    "point" => position(None),
    "polygon" => polygon(),
    _ => {
      let height = p.unit.as_deref().map(|unit| {
        let scale: i64 = match unit {
          "m" => 1_000_000,
          "mm" => 1000,
          _ => 1,
        };
        let mut z = json!({
          "type": "integer",
          "minimum": i64::from(i32::MIN) * 1000 / scale,
          "maximum": i64::from(i32::MAX) * 1000 / scale
        });
        if p.holds == "line_maybe_z" {
          z["type"] = json!(["integer", "null"]);
        }
        z
      });
      json!({"type": "array", "minItems": 2, "items": position(height)})
    }
  }
}

fn polygon() -> Value {
  json!({
    "type": "object", "properties": {"shell": shell()}, "required": ["shell"], "additionalProperties": false
  })
}

fn shell() -> Value {
  json!({"type": "array", "minItems": 3, "items": position(None)})
}

fn position(height: Option<Value>) -> Value {
  let mut axes = vec![
    json!({"type": "integer", "minimum": -180 * NDEG, "exclusiveMaximum": 180 * NDEG}),
    json!({"type": "integer", "minimum": -90 * NDEG, "maximum": 90 * NDEG}),
  ];
  axes.extend(height);
  json!({
    "type": "array", "minItems": axes.len(), "prefixItems": axes, "items": false,
    "if": {"prefixItems": [true, {"enum": [-90 * NDEG, 90 * NDEG]}]},
    "then": {"prefixItems": [{"const": 0}]}
  })
}
