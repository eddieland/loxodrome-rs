//! Follow the judge's exception index back to the actual TOML token.
//! Never search for a number in the text (two overrides can be equal).
use serde_json::{Value, json};
use toml::de::DeTable;

use super::Rule;

#[derive(Default)]
pub(super) struct Sources {
  defaults: Value,
  exceptions: Vec<Value>,
}

impl Sources {
  pub(super) fn new(rule: &Rule, files: &Value) -> Result<Self, String> {
    let mut out = Self::default();
    let id = &rule.section.rule.id;
    let primary = rule.section.rule.primary();
    let mut shared = json!({});
    let mut references: Vec<(String, String)> = Vec::new();
    for layer in ["schema", "rule", "profile"] {
      let file = &files[layer];
      let Some(text) = file["text"].as_str() else { continue };
      let doc = DeTable::parse(text).map_err(|e| e.to_string())?;
      let root = doc.get_ref();
      let locate = |block: &DeTable<'_>| {
        let why = block.get("why").and_then(|v| v.get_ref().as_str());
        let mut fields = json!({});
        for (key, item) in block {
          let name = &**key.get_ref();
          let line = text[..item.span().start].bytes().filter(|&b| b == b'\n').count() + 1;
          fields[name] = json!({"file":file["file"], "line":line, "layer":layer,"why":why});
        }
        fields
      };
      if layer != "rule"
        && let Some(group) = root.get("shared").and_then(|v| v.get_ref().as_table())
      {
        let overrides = locate(group);
        for (key, item) in group {
          let name = &**key.get_ref();
          let mut place = if let Some(entry) = item.get_ref().as_table() {
            locate(entry)["value"].take()
          } else {
            overrides[name].clone()
          };
          place["shared"] = name.into();
          shared[name] = place;
        }
      }
      if layer == "schema" {
        continue;
      }
      let block = if layer == "profile" {
        for (name, key) in &references {
          out.defaults[name] = shared[key].clone();
        }
        let Some(t) = root.get(id.as_str()).and_then(|v| v.get_ref().as_table()) else {
          continue;
        };
        t
      } else {
        root
      };
      let fields = locate(block);
      let numbers = block.get("numbers").and_then(|v| v.get_ref().as_table());
      let names = rule
        .section
        .rule
        .limit
        .iter()
        .map(|l| &l.name)
        .chain(rule.settings.numbers.iter().map(|n| &n.name));
      for name in names {
        let group = if layer == "rule" && name != primary {
          numbers
        } else {
          Some(block)
        };
        let Some(entry) = group.and_then(|t| t.get(name.as_str())) else {
          continue;
        };
        let item = entry.get_ref();
        if let Some(key) = item.as_str() {
          references.push((name.clone(), key.to_owned()));
          out.defaults[name] = shared[key].clone();
        } else if let Some(n) = item.as_table() {
          out.defaults[name] = locate(n)["value"].take();
        } else {
          out.defaults[name] = fields[name].clone();
        }
      }
      if let Some(items) = block.get("except").and_then(|v| v.get_ref().as_array()) {
        for item in items {
          let Some(entry) = item.get_ref().as_table() else {
            continue;
          };
          let width = entry
            .get("any")
            .and_then(|v| v.get_ref().as_array())
            .map_or(1, |a| a.len());
          let mut places = locate(entry);
          if layer == "profile" {
            for source in places.as_object_mut().into_iter().flat_map(|m| m.values_mut()) {
              if source["why"].is_null() {
                source["why"] = fields["why"]["why"].clone();
              }
            }
          }
          out.exceptions.extend(std::iter::repeat_n(places, width));
        }
      }
    }
    Ok(out)
  }

  pub(super) fn at(&self, name: &str, by: Option<usize>) -> Value {
    match by {
      None => self.defaults[name].clone(),
      Some(i) => self.exceptions.get(i).map(|row| row[name].clone()).unwrap_or_default(),
    }
  }
}
