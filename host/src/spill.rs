//! Transactional external sort for the command's pretty JSON report.
//! A rule owns its runs until it succeeds. Merge in input order to keep
//! equal keys stable. Never hold more than FAN_IN files open for a merge.

use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::{self, BufRead, BufReader, BufWriter, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};

use serde_json::Value;

use crate::Sums;

const FIELDS: [&str; 3] = ["findings", "gaps", "passed"];
const FAN_IN: usize = 32;

struct Run(PathBuf);

impl Drop for Run {
  fn drop(&mut self) {
    let _ = fs::remove_file(&self.0);
  }
}

impl Run {
  fn write(dir: &Path, write: impl FnOnce(&mut BufWriter<File>) -> io::Result<()>) -> io::Result<Self> {
    static NEXT: AtomicUsize = AtomicUsize::new(0);
    let name = format!(
      "lox-{}-{}.part",
      std::process::id(),
      NEXT.fetch_add(1, Ordering::Relaxed)
    );
    let path = dir.join(name);
    let mut create = File::options();
    create.write(true).create_new(true);
    #[cfg(unix)]
    {
      use std::os::unix::fs::OpenOptionsExt;
      create.mode(0o600);
    }
    let file = create.open(&path)?;
    let run = Self(path);
    let mut out = BufWriter::new(file);
    write(&mut out)?;
    out.flush()?;
    Ok(run)
  }
}

#[derive(Default)]
struct Lists([Vec<Run>; 3]);

impl Lists {
  fn append(&mut self, dir: &Path, said: &mut Value) -> io::Result<()> {
    for (field, runs) in FIELDS.iter().zip(&mut self.0) {
      if let Some(rows) = said.get_mut(*field).and_then(Value::as_array_mut)
        && !rows.is_empty()
      {
        runs.push(Run::write(dir, |file| {
          for row in rows.drain(..) {
            writeln!(file, "{row}")?;
          }
          Ok(())
        })?);
      }
    }
    Ok(())
  }
}

/// After every batch the rule has no more than a few counters in memory.
pub(crate) struct Batch {
  dir: PathBuf,
  lists: Lists,
  sums: Sums,
  pub error: Option<String>,
}

impl Batch {
  pub fn new(dir: &Path) -> Self {
    Self {
      dir: dir.into(),
      lists: Lists::default(),
      sums: Sums::default(),
      error: None,
    }
  }

  pub fn add(&mut self, mut said: Value) -> Result<(), String> {
    self.lists.append(&self.dir, &mut said).map_err(|error| {
      let why = format!("writing temporary results in {}: {error}", self.dir.display());
      self.error = Some(why.clone());
      why
    })?;
    self.sums.add(said);
    Ok(())
  }
}

pub(crate) struct Spill {
  pub dir: PathBuf,
  lists: [Lists; 2],
}

impl Spill {
  pub fn new(dir: String) -> Result<Self, String> {
    if !Path::new(&dir).is_dir() {
      return Err(format!("--spill needs a directory: {dir}"));
    }
    Ok(Self {
      dir: dir.into(),
      lists: Default::default(),
    })
  }

  pub fn commit(&mut self, trial: bool, mut batch: Batch, last: Value) -> Result<Value, String> {
    batch.add(last)?;
    for (out, runs) in self.lists[usize::from(trial)].0.iter_mut().zip(batch.lists.0) {
      out.extend(runs);
    }
    Ok(batch.sums.said())
  }

  pub fn has_findings(&self) -> bool {
    !self.lists[0].0[0].is_empty()
  }

  pub fn write(&mut self, said: &mut Value, to: impl Write) -> io::Result<()> {
    // Include validation findings and gaps for whole rules, already sorted.
    for trial in [false, true] {
      let mut first = Lists::default();
      first.append(&self.dir, if trial { &mut said["tried"] } else { &mut *said })?;
      for (list, runs) in self.lists[usize::from(trial)].0.iter_mut().zip(first.0) {
        list.splice(0..0, runs);
      }
    }
    let mut out = BufWriter::new(to);
    self.object(said, false, &mut out)?;
    writeln!(out)?;
    out.flush()
  }

  // Only the root and tried object contain streamed arrays. Let serde_json
  // print everything else, including arbitrary strings and their escapes.
  fn object(&mut self, value: &Value, trial: bool, out: &mut impl Write) -> io::Result<()> {
    let indent = if trial { "  " } else { "" };
    write!(out, "{{")?;
    let mut sep = "";
    for (name, v) in value.as_object().expect("a report") {
      write!(out, "{sep}\n{indent}  {}: ", Value::from(name.as_str()))?;
      sep = ",";
      if !trial && name == "tried" {
        self.object(v, true, out)?;
      } else if let Some(i) = FIELDS.iter().position(|field| *field == name) {
        let runs = std::mem::take(&mut self.lists[usize::from(trial)].0[i]);
        write!(out, "[")?;
        if !runs.is_empty() {
          let pad = format!("{indent}    ");
          let mut comma = "";
          merge(&self.dir, name, runs, |row| {
            write!(out, "{comma}\n{pad}")?;
            comma = ",";
            pretty(&row, &pad, out)
          })?;
          write!(out, "\n{indent}  ")?;
        }
        write!(out, "]")?;
      } else {
        pretty(v, &format!("{indent}  "), out)?;
      }
    }
    write!(out, "\n{indent}}}")
  }
}

fn pretty(v: &Value, pad: &str, out: &mut impl Write) -> io::Result<()> {
  if v.is_string() {
    return write!(out, "{v}");
  }
  let text = format!("{v:#}");
  let mut lines = text.lines();
  write!(out, "{}", lines.next().unwrap_or_default())?;
  for line in lines {
    write!(out, "\n{pad}{line}")?;
  }
  Ok(())
}

fn merge(dir: &Path, field: &str, mut runs: Vec<Run>, emit: impl FnMut(Value) -> io::Result<()>) -> io::Result<()> {
  while runs.len() > FAN_IN {
    let mut reduced = Vec::new();
    for group in runs.chunks(FAN_IN) {
      reduced.push(Run::write(dir, |file| {
        ordered(field, group, |row| writeln!(file, "{row}"))
      })?);
    }
    runs = reduced;
  }
  ordered(field, &runs, emit)
}

fn ordered(field: &str, runs: &[Run], mut emit: impl FnMut(Value) -> io::Result<()>) -> io::Result<()> {
  let mut files = runs
    .iter()
    .map(|r| File::open(&r.0).map(BufReader::new))
    .collect::<io::Result<Vec<_>>>()?;
  let mut heads = BTreeMap::new();
  let mut line = String::new();
  let mut next = |index: usize| -> io::Result<_> {
    line.clear();
    if files[index].read_line(&mut line)? == 0 {
      return Ok(None);
    }
    let row: Value = serde_json::from_str(&line)?;
    let key = crate::sort_key(field, &row);
    Ok(Some(((key, index), row)))
  };
  for i in 0..runs.len() {
    heads.extend(next(i)?);
  }
  while let Some(((_, i), row)) = heads.pop_first() {
    emit(row)?;
    heads.extend(next(i)?);
  }
  Ok(())
}

#[test]
fn stable_merge_over_many_runs_with_equal_keys_and_escaped_text() {
  use serde_json::json;
  let dir = std::env::temp_dir();
  let mut spill = Spill::new(dir.to_str().unwrap().into()).unwrap();
  let mut sums = Sums::new(true);
  let mut kept = Sums::new(true);
  for i in 0..=FAN_IN {
    let said = json!({
      "findings":[{"key":"same","measured":i,"text":"λ\n\"\\"}],
      "gaps":[{"rule":"x","key":"same","reason":"missing_value","about":null,"order":i}],
      "passed":["a", "a", format!("雪{i}")],
      "not_in_data":{"thing.width":2}
    });
    sums.add(said.clone());
    kept.add(spill.commit(false, Batch::new(&dir), said).unwrap());
  }
  let report = |s: Sums| {
    let mut v = s.said();
    v["tried"] = Sums::new(true).said();
    v
  };
  let mut bytes = Vec::new();
  spill.write(&mut report(kept), &mut bytes).unwrap();
  assert_eq!(String::from_utf8(bytes).unwrap(), format!("{:#}\n", report(sums)));
}
