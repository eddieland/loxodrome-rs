//! The sketch's two recoverable defects and unreadable geometry. Validation
//! runs on input. Profiles change the presentation, never the available data.

use std::collections::BTreeMap;

use serde_json::{Value, json};
use toml::de::DeTable;

use crate::judge::result_key;
use crate::map::{Cells, Map, Thing};
use crate::rule::Severity;
use crate::schema::{Property, SKETCH};

pub const CHECKS: [&str; 4] = ["schema.height", "schema.required", "schema.geometry", "schema.id"];

#[derive(Debug)]
pub(crate) struct Failure {
  pub need: String,
  pub finding: Value,
}

impl Property {
  pub(crate) fn need(&self) -> String {
    if matches!(self.holds.as_str(), "point_z" | "line_z" | "line_maybe_z") {
      format!("{}.z", self.name)
    } else {
      self.name.clone()
    }
  }

  pub(crate) fn check(&self, id: &str, row: usize, column: Option<&Cells<'_>>) -> Option<Failure> {
    let mut at = Value::Null;
    let (rule, found, expected, detail) = match column {
      Some(Cells::Geometry(values)) => match &values[row] {
        Err(e) => ("schema.geometry", 0, 1, e.clone()),
        Ok(drawing) => {
          let z = &drawing.heights_um;
          let partial = self.holds == "line_maybe_z";
          let index = if partial {
            drawing.bad_height?
          } else {
            z.iter().position(Option::is_none)?
          };
          let p = drawing.positions[index];
          at = json!({"lat_ndeg":p.lat_ndeg,"lon_ndeg":p.lon_ndeg});
          (
            "schema.height",
            if partial {
              z.len() - drawing.invalid_heights
            } else {
              z.iter().flatten().count()
            },
            z.len(),
            format!(
              "vertex {index} needs a whole height in range in {}",
              self.unit.as_deref().unwrap_or_default()
            ),
          )
        }
      },
      _ if self.geometry() => ("schema.geometry", 0, 1, format!("a {} is required", self.holds)),
      Some(Cells::Numbers(values)) if values[row].is_finite() && values[row].fract() == 0.0 => return None,
      Some(Cells::Numbers(values)) if !values[row].is_nan() => (
        "schema.required",
        0,
        1,
        "invalid whole number or outside the exact range".to_owned(),
      ),
      _ => ("schema.required", 0, 1, "required whole number is absent".to_owned()),
    };
    let key = result_key(rule, [id], [self.name.as_str()]);
    Some(Failure {
      need: self.need(),
      finding: json!({"key":key, "rule":rule,"version":1,"subjects":[id],"kind":self.of,"property":self.name,
        "found":found,"expected":expected,
        "measured":found,"unit":if rule=="schema.height" {"vertices"} else {"values"},
        "limit":{"name":"required","value":expected,"where":{}},
        "at":at,"severity":self.severity.as_deref().unwrap_or("error"),"shown":{},"detail":detail}),
    })
  }
}

impl Map {
  /// Like judge/bad-rows, include rejected subjects in the work list only.
  /// A rule never receives an unreadable object from this list.
  pub fn subjects(&self, kinds: &[u8]) -> Vec<Thing> {
    let mut subjects: Vec<_> = kinds.iter().flat_map(|&kind| self.things(kind)).collect();
    if self.schema.format == SKETCH {
      let live = subjects.len();
      subjects.extend(
        self
          .refused
          .iter()
          .filter_map(|(&t, &k)| (kinds.contains(&k) && self.failures.contains_key(&t)).then_some(t)),
      );
      subjects[live..].sort_unstable();
    }
    subjects
  }

  pub(crate) fn cause(&self, thing: Thing, needs: Option<&[String]>) -> Option<String> {
    let failures = self.failures.get(&thing)?;
    let failure = failures
      .iter()
      .find(|f| needs.is_none_or(|list| list.contains(&f.need)))?;
    Some(failure.finding["key"].as_str()?.to_string())
  }

  /// Findings for this map. Each override carries its review reason.
  ///
  /// # Errors
  /// Refuses a profile without reasons, or an unknown severity.
  pub fn validation(&self, profile: &str) -> Result<Vec<Value>, String> {
    if self.schema.format != SKETCH {
      return Ok(Vec::new());
    }
    let mut overrides = BTreeMap::new();
    let parsed = DeTable::parse(profile).map_err(|e| e.to_string())?;
    for name in CHECKS {
      let Some(table) = parsed.get_ref().get(name) else {
        continue;
      };
      let table = table.get_ref().as_table().ok_or("expected a validation profile")?;
      let mut add = |table: &DeTable<'_>, id: String| -> Result<(), String> {
        let text = |key: &str| {
          table
            .get(key)
            .and_then(|v| v.get_ref().as_str())
            .filter(|s| !s.trim().is_empty())
            .ok_or_else(|| format!("{name} needs {key}"))
        };
        let severity = Severity::read(text("severity")?)?;
        let why = text("why")?.to_string();
        if overrides.insert((name, id), (severity, why)).is_some() {
          return Err(format!("{name} repeats an exception"));
        }
        Ok(())
      };
      add(table, String::new())?;
      if let Some(exceptions) = table.get("except") {
        for e in exceptions.get_ref().as_array().ok_or("expected exceptions")? {
          let t = e.get_ref().as_table().ok_or("expected an exception")?;
          let id = t
            .get("id")
            .and_then(|v| v.get_ref().as_str())
            .ok_or("exception needs id")?;
          add(t, id.to_string())?;
        }
      }
    }
    let mut findings = Vec::new();
    for (table, row) in &self.unidentified {
      let mut entry = json!({"key":result_key("schema.id",[table.as_str(),&(row+1).to_string()],["id"]),"rule":"schema.id",
        "version":1,"subjects":[],"kind":table,"row":row+1,"found":0,"expected":1,"property":"id","measured":0,"unit":"values","limit":{"name":"required","value":1,"where":{}},
        "at":null,"severity":"error","shown":{},"detail":format!("{table} row {} needs an id of 1 to 64 printable ASCII characters without spaces",row+1)});
      if let Some((severity, why)) = overrides.get(&("schema.id", String::new())) {
        entry["original_severity"] = "error".into();
        entry["severity"] = severity.name().into();
        entry["why"] = why.clone().into();
      }
      findings.push(entry);
    }
    for (&thing, failures) in &self.failures {
      for defect in failures {
        let mut one = defect.finding.clone();
        if one["at"].is_null() {
          let primary = self.primary(thing);
          if !self.ecef(primary).is_empty() {
            one["at"] = json!(self.position(primary, 0));
          }
        }
        let name = defect.finding["rule"].as_str().unwrap_or_default();
        let id = one["subjects"][0].as_str().unwrap_or_default().to_string();
        if let Some((severity, why)) = overrides
          .get(&(name, id))
          .or_else(|| overrides.get(&(name, String::new())))
        {
          one["original_severity"] = one["severity"].clone();
          one["severity"] = severity.name().into();
          one["why"] = why.clone().into();
        }
        findings.push(one);
      }
    }
    findings.sort_by_cached_key(|one| one["key"].to_string());
    Ok(findings)
  }
}
