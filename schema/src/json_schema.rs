//! Draft 2020-12 for the JSON input accepted by the engine.

use loxodrome_digest::LARGEST;
use loxodrome_engine::grid::{MAX_EXTENT_M, NDEG};
use serde_json::{Map, Value, json};

use crate::layout::{Kind, Layout, Property, Units};
use crate::refuse_flat;

impl Layout {
  /// Draft 2020-12 for a JSON map snapshot. Each entry of `$defs` also
  /// validates a row without the surrounding map. It never refuses a map
  /// that loads without schema findings. What it cannot check stands in its
  /// description.
  ///
  /// # Errors
  /// As [`refuse_flat`], in the name of `lox json-schema`.
  pub fn json_schema(&self) -> Result<Value, String> {
    refuse_flat(&self.name, &self.crs, "lox json-schema")?;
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
        checks.push(unit_check(name, key, self.quantities.get(&p.holds)));
      }
      units[name] = json!({"type": "object", "properties": columns, "additionalProperties": false});
    }
    fields["units"] = json!({"type": "object", "properties": units, "additionalProperties": false});
    let mut schema = json!({
      "$schema": "https://json-schema.org/draft/2020-12/schema",
      "title": format!("{} map (version {})", self.name, self.version),
      "description": "Supply [] for a known empty table. Omit an unknown table. \
        The loader also checks for repeated ids, links to rows that are missing or of the wrong kind, \
        the extent of geometry and coverage, lines without two distinct positions, coverage outlines \
        that cross themselves and quantities after conversion to base units.",
      "type": "object", "properties": fields, "required": ["crs"], "additionalProperties": false,
      "$defs": rows
    });
    if !checks.is_empty() {
      schema["allOf"] = checks.into();
    }
    Ok(schema)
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
      "title": kind.class, "description": kind.about,
      "type": "object", "properties": fields, "required": required, "additionalProperties": false
    })
  }

  fn field(&self, p: &Property) -> Value {
    let mut description = p.comment();
    let mut field = if !p.link.is_empty() {
      let target = self.kinds.get(&p.holds).map_or(&p.holds, |k| &k.class);
      description.push_str(&format!(" Each id names a {target}."));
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
          let mut number = if p.holds == "int" {
            whole()
          } else {
            json!({"type": "number"})
          };
          number["exclusiveMinimum"] = json!(-LARGEST);
          number["exclusiveMaximum"] = json!(LARGEST);
          number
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

/// With a value in the column, a quantity needs one of its units. Nothing else
/// may have one.
fn unit_check(table: &str, name: &str, scales: Option<&Units>) -> Value {
  let then = if let Some(scales) = scales {
    let unit = json!({"required": [name], "properties": {(name): {"enum": scales.keys().collect::<Vec<_>>()}}});
    json!({"required": ["units"], "properties": {"units": {"required": [table], "properties": {(table): unit}}}})
  } else {
    json!({"properties": {"units": {"properties": {(table): {"properties": {(name): false}}}}}})
  };
  let given = json!({"required": [name], "properties": {(name): {"not": {"type": "null"}}}});
  json!({"if": {"required": [table], "properties": {(table): {"contains": given}}}, "then": then})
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
        let mut z = within(i64::from(i32::MIN) * 1000 / scale, i64::from(i32::MAX) * 1000 / scale);
        if p.holds == "line_maybe_z" {
          z["type"] = json!(["number", "null"]);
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

/// Editors with the language service of VS Code take `2000.0` for no
/// `integer`. Every validator takes it for a multiple of one.
fn whole() -> Value {
  json!({"type": "number", "multipleOf": 1})
}

fn within(least: i64, most: i64) -> Value {
  let mut number = whole();
  number["minimum"] = least.into();
  number["maximum"] = most.into();
  number
}

fn position(height: Option<Value>) -> Value {
  let mut axes = vec![within(-180 * NDEG, 180 * NDEG - 1), within(-90 * NDEG, 90 * NDEG)];
  axes.extend(height);
  json!({
    "type": "array", "minItems": axes.len(), "prefixItems": axes, "items": false,
    "if": {"prefixItems": [true, {"enum": [-90 * NDEG, 90 * NDEG]}]},
    "then": {"prefixItems": [{"const": 0}]}
  })
}
