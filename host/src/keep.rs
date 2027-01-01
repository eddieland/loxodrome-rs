//! A kept run has one JSON manifest line and one zlib stream. The manifest
//! names fixed slots, never paths. The wheel supplies zlib from Python.

mod compare;
#[cfg(test)]
mod contract_tests;
#[cfg(feature = "replay")]
mod native;
use loxodrome_digest::digest;
use loxodrome_engine::map::Map;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::{VERSION, rows, session};
#[cfg(feature = "replay")]
pub use native::{new_file, open_file, replay_command, replay_file, report_in, save_file};
use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::judging::{self, Module};

const MIB: usize = 1 << 20;
const MAX_HEADER: usize = 64 * 1024;
const MAX_BYTES: usize = 512 * MIB;
const MAX_MAP: usize = 256 * MIB;
const FIXED: [(&str, usize); 6] = [
  ("schema", 4 * MIB),
  ("map", MAX_MAP),
  ("profile", MIB),
  ("budgets", MIB),
  ("settings", 4 * MIB),
  ("report", 256 * MIB),
];

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Part {
  name: String,
  bytes: usize,
  digest: String,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
  format: u32,
  engine: String,
  parts: Vec<Part>,
}

impl Manifest {
  fn read(line: &str) -> Result<Self, String> {
    if line.len() > MAX_HEADER {
      return Err("The kept manifest is too large.".into());
    }
    let manifest: Self = serde_json::from_str(line).map_err(|_| "Invalid kept run manifest.")?;
    if manifest.format != 1 {
      return Err(format!(
        "Cannot read kept run format {}. This engine reads format 1.",
        manifest.format
      ));
    }
    if !(FIXED.len()..=FIXED.len() + 512).contains(&manifest.parts.len())
      || manifest.engine.is_empty()
      || manifest.engine.len() > 80
      || !manifest.engine.bytes().all(|b| b.is_ascii_graphic())
    {
      return Err("Invalid kept run manifest.".into());
    }
    for (n, part) in manifest.parts.iter().enumerate() {
      let (name, limit) = slot(n);
      if part.name != name {
        return Err(format!("Expected {name} in the kept run."));
      }
      if part.bytes > limit {
        return Err(format!("The kept {name} is too large."));
      }
    }
    if manifest.length() > MAX_BYTES {
      return Err("The kept run is too large.".into());
    }
    Ok(manifest)
  }

  fn length(&self) -> usize {
    self.parts.iter().map(|p| p.bytes).sum()
  }
}

fn slot(n: usize) -> (String, usize) {
  match FIXED.get(n) {
    Some(&(name, limit)) => (name.into(), limit),
    None => (format!("module-{}", n - FIXED.len()), crate::LONGEST),
  }
}

fn check_map_size(bytes: usize) -> Result<(), String> {
  if bytes > MAX_MAP {
    return Err(format!(
      "The kept map is too large. Format 1 allows {} MiB before compression. Omit --keep to judge it.",
      MAX_MAP / MIB
    ));
  }
  Ok(())
}

/// Limit for inflation, checked before allocating space for any part.
///
/// # Errors
/// An unreadable, oversized or incompatible manifest.
pub fn length(line: &str) -> Result<usize, String> {
  Manifest::read(line).map(|m| m.length())
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Settings {
  record_passes: bool,
  #[serde(default, skip_serializing_if = "std::ops::Not::not")]
  record_skips: bool,
  refused: bool,
  map_digest: String,
  modules: Vec<Module>,
}

/// Diagnostic label, WebAssembly bytes, optional source digest and
/// side-file TOML, in that order. Use an empty string when no file exists.
pub type Build = (String, Vec<u8>, Option<String>, String);

/// Only capture opens a packed file. Replay always uses the stored snapshot.
pub enum Input<'a> {
  /// Original JSON input, saved verbatim on refusal.
  Rows(&'a str),
  /// A global LOXROW1 snapshot.
  Packed(&'a std::path::Path),
  /// The map already selected by the caller.
  Selected,
}

/// The original evidence and answer. No filesystem lookup during replay.
pub struct Run {
  /// Exact layout JSON used for capture, including the digest.
  pub schema: String,
  /// Engine snapshot, or the original JSON text when [`Self::refused`] is true.
  pub map: String,
  /// TOML applied at capture. Empty means no overrides.
  pub profile: String,
  /// Original report including the map digest. Compare with a fresh replay.
  pub report: Value,
  /// Engine version that captured the evidence. Replay uses the running engine.
  pub engine: String,
  budgets: String,
  settings: Settings,
  /// Rules without measurements during capture. Never stored or compared on
  /// replay.
  pub unmeasured: Vec<String>,
}

impl Run {
  /// Judge source rows, or the selected map when rows are absent. Capture
  /// exactly the modules and settings used in the sandbox.
  ///
  /// # Errors
  /// An invalid setup. A refused map still gives a run.
  pub fn capture(
    schema: String,
    data: Option<&str>,
    profile: String,
    budgets: String,
    passes: bool,
    modules: Vec<Build>,
  ) -> Result<Self, String> {
    Self::capture_with(
      schema,
      data.map_or(Input::Selected, Input::Rows),
      profile,
      budgets,
      passes,
      modules,
      1,
    )
  }

  /// As [Self::capture], with an explicit map source and worker count.
  /// Scheduling does not change what travels in the file.
  ///
  /// # Errors
  /// As [Self::capture]. Format 1 cannot store a refused binary input.
  pub fn capture_with(
    schema: String,
    input: Input<'_>,
    profile: String,
    budgets: String,
    recording: impl Into<crate::Recording>,
    modules: Vec<Build>,
    jobs: usize,
  ) -> Result<Self, String> {
    let recording = recording.into();
    let modules = modules
      .into_iter()
      .map(|(name, bytes, source, beside)| Module {
        name,
        bytes,
        source,
        beside,
      })
      .collect();
    let mut unmeasured = Vec::new();
    let mut run = Self {
      unmeasured: Vec::new(),
      schema,
      profile,
      budgets,
      map: String::new(),
      engine: VERSION.into(),
      report: Value::Null,
      settings: Settings {
        record_passes: recording.passes,
        record_skips: recording.skips,
        refused: false,
        map_digest: String::new(),
        modules,
      },
    };
    let layout = Schema::read(&run.schema)?;
    match input {
      Input::Rows(text) => {
        run.settings.map_digest = digest(text.as_bytes());
        match rows::open(layout, text, || || ()) {
          Ok(map) => {
            run.map = map.snapshot()?;
            run.report = run.judge(jobs, Some(&mut unmeasured), || Ok(Some(map)))?;
          }
          Err(error) => {
            run.settings.refused = true;
            run.map = text.to_owned();
            run.report = run.judge(jobs, Some(&mut unmeasured), || {
              Err(rows::refused(&run.schema, text, &error))
            })?;
          }
        }
      }
      Input::Packed(path) => {
        let file = std::fs::File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
        let mut input = loxodrome_digest::Reader::new(std::io::BufReader::new(file));
        let map = rows::packed::open(layout, &mut input, || || ()).map_err(|why| {
          format!("Cannot keep a refused packed map. Format 1 can only save refused JSON input. {why}")
        })?;
        run.settings.map_digest = input.digest();
        run.map = map.snapshot()?;
        // Packed bytes can fit even when the stored snapshot cannot.
        check_map_size(run.map.len())?;
        run.report = run.judge(jobs, Some(&mut unmeasured), || Ok(Some(map)))?;
      }
      Input::Selected => {
        run.map = session::with(|s| {
          let map = s.map().ok_or("No map is open.")?;
          if map.schema.digest != layout.digest {
            return Err("The open map belongs to a different schema.".into());
          }
          map.snapshot()
        })?;
        run.settings.map_digest = digest(run.map.as_bytes());
        run.report = run.judge(jobs, Some(&mut unmeasured), || Ok(None))?;
      }
    }
    run.unmeasured = unmeasured;
    Ok(run)
  }

  fn judge(
    &self,
    jobs: usize,
    unmeasured: Option<&mut Vec<String>>,
    input: impl FnOnce() -> Result<Option<Map>, Value>,
  ) -> Result<Value, String> {
    let asked = (loxodrome_schema::read_budgets(&self.budgets)?, u32::MAX);
    let mut report = judging::judge(
      &self.schema,
      &self.settings.modules,
      judging::Options {
        unmeasured,
        jobs,
        recording: crate::Recording {
          passes: self.settings.record_passes,
          skips: self.settings.record_skips,
        },
        ..Default::default()
      },
      &asked,
      &self.profile,
      input,
    )?;
    report["map_digest"] = self.settings.map_digest.clone().into();
    Ok(report)
  }

  /// Return one JSON line and an **uncompressed** body. Apply zlib once
  /// when writing the file. Keep both parts together and cap inflation
  /// with [`length`]. Format 1 allows a 64 KiB header, 256 MiB map and
  /// 512 MiB total body. See [keeping a run](https://github.com/eddieland/loxodrome-rs/blob/main/docs/keep.md).
  ///
  /// ```
  /// # fn main() -> Result<(), String> {
  /// use loxodrome_host::keep::{Run, length};
  /// # let mut layout = serde_json::json!({"format":3,"crs":"OGC:CRS84","name":"park",
  /// #     "version":1,"limits_by":[],"quantities":{},"kinds":[]});
  /// # layout["digest"] = serde_json::json!(loxodrome_digest::of_layout(&layout));
  /// # let layout = layout.to_string();
  /// let rows = r#"{"crs":"OGC:CRS84"}"#;
  /// let run = Run::capture(
  ///   layout,
  ///   Some(rows),
  ///   String::new(),
  ///   String::new(),
  ///   false,
  ///   vec![],
  /// )?;
  /// let (manifest, body) = run.pack()?;
  /// assert_eq!(length(&manifest)?, body.len());
  /// let saved = Run::open(&manifest, &body)?;
  /// assert!(saved.compare(&saved.replay()?).0);
  /// # Ok(())
  /// # }
  /// ```
  /// The manifest and the bytes to compress in one stream.
  ///
  /// # Errors
  /// A part or the complete run is too large.
  pub fn pack(&self) -> Result<(String, Vec<u8>), String> {
    check_map_size(self.map.len())?;
    let options = serde_json::to_vec(&self.settings).map_err(|e| e.to_string())?;
    let report = self.report.to_string();
    let fixed = [
      self.schema.as_bytes(),
      self.map.as_bytes(),
      self.profile.as_bytes(),
      self.budgets.as_bytes(),
      &options,
      report.as_bytes(),
    ];
    let modules = self.settings.modules.iter().map(|m| m.bytes.as_slice());
    let mut parts = Vec::new();
    let mut body = Vec::new();
    for (i, bytes) in fixed.into_iter().chain(modules).enumerate() {
      let (name, limit) = slot(i);
      if bytes.len() > limit || body.len() + bytes.len() > MAX_BYTES {
        return Err(format!("The kept run is too large at {name}."));
      }
      parts.push(Part {
        name,
        bytes: bytes.len(),
        digest: digest(bytes),
      });
      body.extend_from_slice(bytes);
    }
    let line = serde_json::to_string(&Manifest {
      format: 1,
      engine: self.engine.clone(),
      parts,
    })
    .map_err(|e| e.to_string())?;
    length(&line)?;
    Ok((line, body))
  }

  /// Pass the manifest line and exactly the inflated bytes in part order.
  /// The parts are checked before module execution. See [`Self::pack`].
  /// Check every part before interpreting any of them.
  ///
  /// # Errors
  /// A bad manifest, wrong length, digest mismatch or unreadable part.
  pub fn open(line: &str, mut body: &[u8]) -> Result<Self, String> {
    let manifest = Manifest::read(line)?;
    if body.len() != manifest.length() {
      return Err("The kept run has the wrong length.".into());
    }
    let mut parts = Vec::new();
    for part in manifest.parts {
      let (bytes, rest) = body.split_at(part.bytes);
      if digest(bytes) != part.digest {
        return Err(format!("The digest of the kept {} does not match.", part.name));
      }
      parts.push(bytes);
      body = rest;
    }
    let [schema, map, profile, budgets, options, report, modules @ ..] = parts.as_slice() else {
      return Err("Incomplete kept run.".into());
    };
    let mut settings: Settings = serde_json::from_slice(options).map_err(|_| "Invalid kept settings.")?;
    if settings.modules.len() != modules.len()
      || settings.map_digest.len() != 16
      || !settings.map_digest.bytes().all(|b| b.is_ascii_hexdigit())
    {
      return Err("Invalid module list or map digest in the kept run.".into());
    }
    if settings.refused && settings.map_digest != digest(map) {
      return Err("The digest of the refused map does not match.".into());
    }
    for (m, &bytes) in settings.modules.iter_mut().zip(modules) {
      m.bytes = bytes.to_vec();
    }
    let report: Value = serde_json::from_slice(report).map_err(|_| "Invalid kept report.")?;
    if !report["builds"].is_object() || !report["findings"].is_array() || !report["tried"].is_object() {
      return Err("Invalid kept report.".into());
    }
    let text = |bytes: &[u8]| String::from_utf8(bytes.to_owned()).map_err(|_| "Invalid text in the kept run.");
    Ok(Self {
      schema: text(schema)?,
      map: text(map)?,
      profile: text(profile)?,
      budgets: text(budgets)?,
      settings,
      report,
      engine: manifest.engine,
      unmeasured: Vec::new(),
    })
  }

  /// Judge from scratch, including attempting to open a refused map again.
  ///
  /// # Errors
  /// Malformed snapshots, incompatible schemas or setup failures.
  pub fn replay(&self) -> Result<Value, String> {
    self.replay_with(1)
  }

  /// Use a positive worker count, or parse `auto` with
  /// [`crate::judging::workers`]. Reopens stored bytes without consulting the
  /// original files. As [Self::replay], with a local choice of worker count.
  ///
  /// # Errors
  /// As [Self::replay].
  pub fn replay_with(&self, jobs: usize) -> Result<Value, String> {
    let schema = Schema::read(&self.schema)?;
    if self.settings.refused {
      let mut map = Map::new(schema)?;
      self.judge(jobs, None, || {
        rows::edit(&mut map, &self.map).map_err(|e| rows::refused(&self.schema, &self.map, &e))?;
        Ok(Some(map))
      })
    } else {
      let map = Map::from_snapshot(schema, &self.map)?;
      self.judge(jobs, None, || Ok(Some(map)))
    }
  }

  /// Whether all results agree, and a single line naming any differences.
  pub fn compare(&self, fresh: &Value) -> (bool, String) {
    compare::answers(&self.report, fresh, &self.engine)
  }

  /// Loaded bytes in their original order. A module's label is never opened.
  pub fn modules(&self) -> impl Iterator<Item = &[u8]> {
    self.settings.modules.iter().map(|m| m.bytes.as_slice())
  }

  /// Select a rule by its declared id, together with its settings and
  /// measurements.
  ///
  /// # Errors
  /// Invalid budgets. A missing rule leaves the list empty for schema lookups.
  pub fn for_explanation(&self, id: &str) -> Result<(Vec<Vec<u8>>, Value, u32), String> {
    let budgets = loxodrome_schema::read_budgets(&self.budgets)?;
    let times = budgets.get(id).map_or(1, |b| b.times);
    let mut files = serde_json::json!({"profile":{"text":self.profile,"file":"kept profile"}});
    let mut modules = Vec::new();
    let mut name: Option<&str> = None;
    for m in &self.settings.modules {
      if let Ok(text) = crate::says(&m.bytes)
        && let Ok(section) = serde_json::from_str::<Value>(&text)
        && section["rule"]["id"] == id
      {
        if let Some(name) = name {
          return Err(format!(
            "The id {id} is not clear because {name} and {} share it.",
            m.name
          ));
        }
        name = Some(&m.name);
        modules.push(m.bytes.clone());
        files["override"] = serde_json::json!({"text":m.beside,"file":"kept settings"});
        files["rule"] = files["override"].clone();
        modules.extend(
          self
            .modules()
            .filter(|m| crate::Measures::are_in(m))
            .map(<[u8]>::to_vec),
        );
      }
    }
    Ok((modules, files, times))
  }

  /// Whether the map part contains the refused input verbatim.
  pub fn refused(&self) -> bool {
    self.settings.refused
  }

  /// Normal command output and exit status, also for a refused map.
  pub fn output(&self, text: bool) -> (u8, String) {
    let said = &self.report;
    let status = if said["problems"][0]["fatal"] == true {
      3
    } else if !said["stopped"][0].is_null() {
      1
    } else if !said["findings"][0].is_null() {
      4
    } else {
      0
    };
    let output = if text && status != 3 {
      judging::lines(said)
    } else {
      format!("{said:#}\n")
    };
    (status, output)
  }
}

#[cfg(test)]
mod tests {
  use serde_json::{Value, json};

  use super::{Run, length};

  #[test]
  fn packed_capture_checks_the_expanded_map_limit() {
    assert!(super::check_map_size(256 * super::MIB).is_ok());
    let error = super::check_map_size(256 * super::MIB + 1).unwrap_err();
    assert!(error.contains("256 MiB before compression"));
  }

  #[test]
  fn fixed_members_and_bounded_lengths() {
    let layout = loxodrome_schema::read(
      "park.toml",
      "name='park'\nversion=1\ncrs='OGC:CRS84'\n[kind.Post]\nabout='A support'",
    )
    .unwrap();
    let run = Run::capture(
      layout.json(),
      Some(r#"{"crs":"OGC:CRS84","post":[]}"#),
      String::new(),
      String::new(),
      true,
      vec![],
    )
    .unwrap();
    let (line, mut body) = run.pack().unwrap();
    assert_eq!(length(&line).unwrap(), body.len());
    let header: Value = serde_json::from_str(&line).unwrap();
    for wrong in [json!("../map"), json!("/map"), json!("schema")] {
      let mut changed = header.clone();
      changed["parts"][1]["name"] = wrong;
      assert!(length(&changed.to_string()).is_err());
    }
    let mut future = header.clone();
    future["format"] = json!(2);
    assert!(length(&future.to_string()).unwrap_err().contains("format 2"));
    let mut huge = header;
    huge["parts"][1]["bytes"] = json!(u64::MAX);
    assert!(length(&huge.to_string()).is_err());
    body[0] ^= 1;
    assert!(Run::open(&line, &body).err().unwrap().contains("digest"));
    assert!(Run::open(&line, &body[1..]).is_err());
  }
}
