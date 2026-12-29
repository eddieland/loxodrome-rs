//! Local spelling and value hints. The reader still checks what names refer to.

use serde_json::{Value, json};

/// Print a draft 7 JSON Schema for editors that read TOML. This describes the
/// source file, independent of any particular park or its neighbouring modules.
/// Run the normal reader to check links, names, units and inherited properties.
pub fn editor() -> String {
  format!("{:#}\n", hints())
}

fn hints() -> Value {
  let text = json!({"type": "string"});
  let texts = json!({"type": "array", "items": text});
  let level = json!({"enum": ["info", "warning", "error"]});
  let optional = json!({"type":"boolean", "description":"Allow an explicit null. Omission still means unknown."});
  // An empty choice alongside holds is ignored by the reader. Count only
  // nonempty choices. Repeating the array shape in oneOf duplicates Taplo
  // hints.
  let field = json!({
    "type": "object", "additionalProperties": false, "required": ["about"],
    "properties": {
      "about": text,
      "holds": {"type":"string", "description":"A scalar, quantity or drawing, e.g. whole number, Length or line_z."},
      "choice": texts,
      "link": {"type":"string", "description":"One id. Give the kind it names."},
      "links": {"type":"string", "description":"Several ids. Give their kind."},
      "reverse": {"type":"string", "description":"With links, name the forward property on the other kind."},
      "at_least": {"type":"integer", "minimum":0, "maximum":2147483647},
      "unit": {"type":"string", "description":"Display unit of a quantity, or input height unit on a surveyed line."},
      "datum": {"type":"string", "description":"Vertical reference shared by all surveyed lines."},
      "required": {"type":"boolean", "description":"Report a missing drawing or whole number."},
      "may_be_none": optional,
      "severity": level, "height_severity": level
    },
    "oneOf": [
      {"required":["holds"]}, {"required":["link"]}, {"required":["links"]},
      {"required":["choice"], "not":{"properties":{"choice":{"maxItems":0}}}}
    ],
    "dependencies": {"reverse":["links"]}
  });
  let kind = json!({
    "type":"object", "required":["about"],
    "properties":{
      "about":text,
      "is":{"type":"string", "description":"An earlier parent kind. The parent has no table of its own."}
    },
    "additionalProperties": field
  });
  let named = |item: Value| json!({"type":"object","additionalProperties":item});
  let quantity = json!({
    "type":"object", "required":["units"], "additionalProperties":false,
    "properties":{"about":{}, "units":named(json!({"type":"number","minimum":1}))}
  });
  let measure = json!({
    "type":"object", "required":["about","takes","gives"], "additionalProperties":false,
    "properties":{"about":text, "takes":{"type":"object"}, "gives":{}, "may_be_none":optional}
  });
  json!({
    "$schema":"http://json-schema.org/draft-07/schema#",
    "title":"Loxodrome map declarations",
    "type":"object", "required":["name","version","crs"], "additionalProperties":false,
    "properties":{
      "name":text, "version":{"type":"integer","minimum":0,"maximum":4294967295_u64},
      "crs":{"enum":["OGC:CRS84"]}, "limits_by":texts,
      "kind":named(kind), "quantity":named(quantity), "measure":named(measure), "shared":{"type":"object"}
    }
  })
}

#[cfg(test)]
mod tests {
  use std::collections::BTreeSet;

  use serde_json::{Value, json};

  use super::editor;
  use crate::tables::{OF_KIND, OF_PROPERTY, TOP};

  #[test]
  fn follow_the_readers_keys() {
    let root: Value = serde_json::from_str(&editor()).unwrap();
    let kind = &root["properties"]["kind"]["additionalProperties"];
    let field = &kind["additionalProperties"];
    for (schema, keys) in [(&root, TOP.as_slice()), (kind, &OF_KIND), (field, &OF_PROPERTY)] {
      let given: BTreeSet<_> = schema["properties"]
        .as_object()
        .unwrap()
        .keys()
        .map(String::as_str)
        .collect();
      assert_eq!(given, keys.iter().copied().collect());
    }
    assert_eq!(field["additionalProperties"], false);
    assert_eq!(field["dependencies"]["reverse"], json!(["links"]));
    assert_eq!(field["oneOf"].as_array().unwrap().len(), 4);
  }
}
