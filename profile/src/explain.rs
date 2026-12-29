//! A watch on the selected call only. Run the whole rule so a later trap
//! invalidates even an earlier, apparently complete result.
mod probes;

use std::cell::RefCell;

use loxodrome_engine::judge::explain as evidence;
use loxodrome_engine::map::Map;
use loxodrome_engine::schema::Schema;
use loxodrome_engine::{each_word, rows, session};
use loxodrome_host::keep::Run;
use loxodrome_host::{Host, Measures, Rule, State, Watch, open_map, says};
use serde_json::{Value, json};
use wasmtime::{Caller, Config, Linker, Module, Store, WasmBacktrace, WasmBacktraceDetails};

use crate::lines::Lines;

struct Observer {
  number: i32,
  active: bool,
  module: Option<Module>,
  lines: Lines,
  files: Vec<String>,
  marked: bool,
  marks_nothing: bool,
  replaying: bool,
  code: Option<i32>,
  fault: Vec<Value>,
  stop: Value,
  recording: Option<Recording>,
}

struct Recording {
  probes: probes::Probes,
  events: Vec<Value>,
  call: usize,
}

impl Recording {
  fn push(&mut self, mut event: Value) {
    if self.events.len() <= MAX_EVENTS {
      event["call"] = self.call.into();
      self.events.push(event);
    }
  }
}

// Exceeding the allowance invalidates the entire observation.
const MAX_EVENTS: usize = 32_768;

#[derive(Clone, Copy)]
enum Input {
  Rows,
  Snapshot,
  Decisions,
  Live { independent: bool, record: bool },
}

impl Input {
  fn recording(self) -> bool {
    matches!(self, Self::Decisions | Self::Live { record: true, .. })
  }
}

thread_local! {
  static CURRENT:RefCell<Option<Observer>> = const {RefCell::new(None)};
}

/// Use a report key such as `gate.steps/west` and a positive budget
/// multiplier. Check `status` even on success. A refused map returns
/// `refused`. Without a rule, only a matching schema finding can be
/// explained.
///
/// ```
/// use loxodrome_profile::explain;
/// use serde_json::json;
/// # fn main() -> Result<(), String> {
/// # let mut layout = json!({"format":3,"crs":"OGC:CRS84","name":"park",
/// #     "version":1,"limits_by":[],"quantities":{},"kinds":[]});
/// # layout["digest"] = json!(loxodrome_digest::of_layout(&layout));
/// # let layout = layout.to_string();
/// let answer = explain::run(&layout, "{}", "gate.steps/west", &[], &json!({}), 1)?;
/// assert_eq!(answer["status"], "refused");
/// # Ok(())
/// # }
/// ```
///
/// The rule comes
/// first, followed by its measurement modules. Settings include their text
/// and local source paths.
///
/// # Errors
/// Malformed settings or an unreadable module.
pub fn run(
  layout: &str,
  rows: &str,
  key: &str,
  modules: &[Vec<u8>],
  files: &Value,
  times: u32,
) -> Result<Value, String> {
  inspect(layout, rows, key, modules, files, times, Input::Rows)
}

/// As [run], with ordered reads, Wasm operations and exits for selected
/// calls. Supply an explanation build. A private copy runs the probes. Its
/// extra fuel can cause a stop, so check the ordinary run independently.
///
/// # Errors
/// As [run]. Incomplete instrumentation yields a stopped observation.
pub fn decisions(
  layout: &str,
  rows: &str,
  key: &str,
  modules: &[Vec<u8>],
  files: &Value,
  times: u32,
) -> Result<Value, String> {
  inspect(layout, rows, key, modules, files, times, Input::Decisions)
}

/// Explain a settled watch result on this thread's **selected** map.
/// Call only after examples and the ordinary judgement succeeded. Set
/// `independent` only for compiler-generated calls that share no state.
/// Compare the ordinary module (`record = false`) with the probed module
/// (`record = true`) before presenting a decision. An unmarked Rust build
/// can supply read locations but no return marker.
///
/// # Errors
/// As [decisions]. An absent map, invalid subject or interrupted replay
/// can produce a stopped observation. Discard its evidence.
pub fn live_decisions(
  layout: &str,
  key: &str,
  modules: &[Vec<u8>],
  files: &Value,
  times: u32,
  independent: bool,
  record: bool,
) -> Result<Value, String> {
  inspect(
    layout,
    "",
    key,
    modules,
    files,
    times,
    Input::Live { independent, record },
  )
}

/// `changed` replaces the whole stored snapshot. Supply a complete
/// edited snapshot even for a one-cell change. `None` uses the kept one.
///
/// # Errors
/// As [run], and for malformed snapshots.
pub fn kept(run: &Run, id: &str, key: &str, changed: Option<&str>) -> Result<Value, String> {
  let (modules, files, times) = run.for_explanation(id)?;
  inspect(
    &run.schema,
    changed.unwrap_or(&run.map),
    key,
    &modules,
    &files,
    times,
    if run.refused() { Input::Rows } else { Input::Snapshot },
  )
}

fn inspect(
  layout: &str,
  rows: &str,
  key: &str,
  modules: &[Vec<u8>],
  files: &Value,
  times: u32,
  input: Input,
) -> Result<Value, String> {
  let before = session::selected();
  let map = match input {
    Input::Live { .. } => None,
    Input::Snapshot => {
      let map = Map::from_snapshot(Schema::read(layout)?, rows)?;
      Some(session::with(|s| s.hold_map(map)))
    }
    Input::Rows | Input::Decisions => match open_map(layout, rows) {
      Ok(map) => Some(map),
      Err(e) => return Ok(json!({"status":"refused","problem":rows::refused(layout,rows,&e)["problems"][0]})),
    },
  };
  let profile = files["profile"]["text"].as_str().unwrap_or_default();
  let result = session::validation(profile).and_then(|validation| {
    let findings = validation.findings;
    if let Some(finding) = findings.iter().find(|f| f["key"] == key) {
      return Ok(json!({"status":"schema","problem":finding}));
    }
    let Some((module, measures)) = modules.split_first() else {
      return Ok(json!({"status":"unknown_rule"}));
    };
    let said: Value = serde_json::from_str(&says(module)?).map_err(|e| e.to_string())?;
    let rule = &said["rule"];
    let mut out = json!({"rule":rule["id"],"text":rule["text"],"version":rule["version"],"link":rule["link"]});
    match judge(layout, (module, measures), files, key, (times, input), &said, &mut out) {
      Err(why) => {
        out["status"] = "stopped".into();
        out["why"] = why.into();
      }
      Ok((mut answers, trial)) => {
        out["trial"] = trial.into();
        for answer in &mut answers {
          if answer["gap"]["reason"] == "outside_coverage"
            && let Ok(map) = serde_json::from_str::<Value>(rows)
            && let Some(kind) = answer["gap"]["about"].as_str()
          {
            let covers = &map["covers"];
            let window = covers["kinds"].get(kind).unwrap_or(covers);
            if let Some(border) = window["shell"].as_array() {
              answer["window"] = border
                .iter()
                .map(|p| json!({"lon_ndeg":p[0],"lat_ndeg":p[1]}))
                .collect();
            }
          }
          let context = if input.recording() {
            files["context"].as_array().map_or(&[][..], Vec::as_slice)
          } else {
            &[]
          };
          scene(answer, context);
          if let Some(key) = answer["gap"]["cause"].as_str()
            && let Some(row) = findings.iter().find(|f| f["key"] == key)
          {
            answer["problem"] = row.clone();
          }
        }
        out["status"] = answers.first().map_or(json!("not_judged"), |a| a["status"].clone());
        out["occurrences"] = answers.into();
      }
    }
    Ok(out)
  });
  if let Some(map) = map {
    session::drop_map(map);
    session::select(before);
  }
  result
}

fn judge(
  layout: &str,
  (module, measures): (&[u8], &[Vec<u8>]),
  files: &Value,
  key: &str,
  (times, input): (u32, Input),
  said: &Value,
  out: &mut Value,
) -> Result<(Vec<Value>, bool), String> {
  let mut config = Config::new();
  config.wasm_backtrace_details(WasmBacktraceDetails::Disable);
  let watch = if input.recording() {
    Watch {
      link: link_recording,
      ..WATCH
    }
  } else {
    WATCH
  };
  let host = Host::watched(config, watch)?;
  let measures = measures
    .iter()
    .map(|m| Measures::new(&host, layout, m))
    .collect::<Result<Vec<_>, _>>()?;
  let paths: Vec<_> = said["files"]
    .as_array()
    .into_iter()
    .flatten()
    .filter_map(|f| f.as_str().map(str::to_owned))
    .collect();
  let lines = Lines::new(module, paths.clone())?;
  // Earlier Rust builds leave an emission's position in memory on
  // nothing(). Never present that stale position as the exit.
  let marked = loxodrome_digest::module::section(module, ".debug_lox") == Some(b"1");
  let marks_nothing = loxodrome_digest::module::section(module, ".debug_lox_nothing") == Some(b"1");
  let copy;
  let (bytes, recording) = if input.recording() {
    let rust_lines = matches!(input, Input::Live { .. }) && paths.iter().any(|path| path.ends_with(".rs"));
    if !(marked || rust_lines) || !lines.are_there() {
      return Err("recording needs an explanation build with source lines".into());
    }
    Module::validate(host.engine(), module).map_err(|e| e.to_string())?;
    let probes;
    (copy, probes) = probes::instrument(module, &lines)?;
    (
      copy.as_slice(),
      Some(Recording {
        probes,
        events: Vec::new(),
        call: 0,
      }),
    )
  } else {
    (module, None)
  };
  let mut rule = Rule::new(&host, layout, bytes, &measures)?;
  rule.allow(times);
  let text = |name: &str| files[name]["text"].as_str().unwrap_or_default();
  rule.lay(layout, text("override"), text("profile"))?;
  let observer = Observer {
    number: -1,
    active: false,
    replaying: false,
    code: None,
    fault: Vec::new(),
    stop: Value::Null,
    module: None,
    lines,
    recording,
    files: paths,
    marked,
    marks_nothing,
  };
  let before = CURRENT.replace(Some(observer));
  let result = (|| {
    if !matches!(input, Input::Live { .. }) {
      let wrong = rule.check()?;
      if !wrong.is_empty() {
        return Err(wrong.join("\n"));
      }
    }
    let number = rule.observe(key, files)?;
    CURRENT.with_borrow_mut(|o| o.as_mut().unwrap().number = number);
    let report = match input {
      Input::Live { independent: true, .. } => rule.for_decision(key)?,
      _ => rule.all()?,
    };
    Ok((evidence::finish(number, &report)?, rule.is_on_trial()))
  })();
  let Some(o) = CURRENT.replace(before) else {
    return result;
  };
  if result.is_ok()
    && let Some(recording) = o.recording
  {
    if recording.events.len() > MAX_EVENTS {
      return Err(format!("recording exceeded {MAX_EVENTS} events"));
    }
    out["events"] = recording.events.into();
  }
  if !o.stop.is_null() {
    let mut stop = o.stop;
    if let Some(index) = stop["example"].as_u64() {
      let example = &said["examples"][index as usize];
      stop["example"] = example["name"].clone();
      for row in stop["rows"].as_array_mut().into_iter().flatten() {
        if let Some(thing) = example["things"]
          .as_array()
          .into_iter()
          .flatten()
          .find(|t| t["id"] == row["id"])
        {
          row["values"] = thing["values"].clone();
        }
      }
    }
    out["stop"] = stop;
  }
  result
}

const WATCH: Watch = Watch {
  link,
  replay: Some(replay),
  failed_example: |index| {
    CURRENT.with_borrow_mut(|o| {
      if let Some(o) = o
        && !o.stop.is_null()
      {
        o.stop["example"] = index.into();
      }
    })
  },
  started: |store, instance| {
    CURRENT.with_borrow_mut(|o| {
      if let Some(o) = o {
        o.module = Some(instance.module(store).clone());
      }
    });
    Ok(())
  },
  begin: |_| {
    CURRENT.with_borrow_mut(|o| {
      if let Some(o) = o {
        o.active = o.number >= 0 && evidence::active(o.number);
        if o.active
          && let Some(recording) = &mut o.recording
        {
          recording.call += 1;
        }
        o.fault.clear();
      }
    })
  },
  end: |_, code, memory| {
    CURRENT.with_borrow_mut(|o| {
      let Some(o) = o else { return };
      o.code = code;
      if o.active
        && o.recording.is_some()
        && let Some(mut event) = evidence::recorded_exit(o.number, code, memory)
      {
        let rust = o.files.iter().any(|name| name.ends_with(".rs"));
        let site = if o.marked && (matches!(code, Some(0 | 2)) || (code == Some(1) && o.marks_nothing)) {
          o.site(memory)
        } else {
          None
        };
        if let Some(recording) = &mut o.recording {
          if let Some(site) = site {
            event["code"] = site;
          } else if code == Some(1)
            && !rust
            && let Some(last) = recording.events.last()
            && last["kind"] == "return"
            && last["call"] == recording.call
          {
            event["code"] = last["code"].clone();
          }
          recording.push(event);
        }
      }
      if o.active
        && o.marked
        && matches!(code, Some(0 | 2))
        && let Some(mut site) = o.site(memory)
      {
        if code == Some(2) && !o.fault.is_empty() {
          o.attach(&mut site, &o.fault);
        }
        evidence::formed(o.number, site);
      }
    })
  },
};

fn replay(pair: [i32; 2], store: &mut Store<State>, instance: wasmtime::Instance) {
  CURRENT.with_borrow_mut(|o| {
    let Some(o) = o else { return };
    o.replaying = true;
    o.active = false;
    o.fault.clear();
  });
  let result = instance
    .get_typed_func::<(i32, i32), i32>(&mut *store, "judge")
    .and_then(|judge| judge.call(store, pair.into()));
  CURRENT.with_borrow_mut(|o| {
    let Some(o) = o else { return };
    let rows: Vec<_> = session::with(|s| {
      pair
        .into_iter()
        .filter(|&t| t >= 0)
        .filter_map(|t| {
          let map = s.map()?;
          Some(json!({"id":map.id(t as u32),"kind":map.schema.table(map.kind(t as u32))}))
        })
        .collect()
    });
    let stack = match result {
      Err(e) if o.code.is_none() => e
        .downcast_ref::<WasmBacktrace>()
        .map(|trace| o.stack(trace))
        .unwrap_or_default(),
      Ok(code) if o.code == Some(code) && code < 0 => std::mem::take(&mut o.fault),
      _ => Vec::new(),
    };
    let mut stop = json!({"rows":rows});
    o.attach(&mut stop, &stack);
    o.stop = stop;
  });
}

impl Observer {
  fn attach(&self, site: &mut Value, stack: &[Value]) {
    site["stack"] = json!(stack);
    if !self.lines.are_there() {
      site["help"] = "No line information. Rerun from source to see the call path.".into();
    } else if self.files.iter().any(|file| file.ends_with(".rs")) {
      site["help"] = "Rust may have inlined calls. Only recorded frames are shown.".into();
    } else if stack.is_empty() {
      site["help"] = "The call path could not be recovered on replay.".into();
    }
  }

  fn frames(&self, trace: &WasmBacktrace) -> impl Iterator<Item = crate::stack::Named> {
    trace
      .frames()
      .iter()
      .filter(|f| self.module.as_ref().is_some_and(|m| Module::same(m, f.module())))
      .filter_map(|f| f.module_offset())
      .filter_map(|at| match &self.recording {
        Some(recording) => recording.probes.calls.get(&at).copied(),
        None => Some(at),
      })
      .flat_map(|at| self.lines.at(at))
      .filter(|f| !f.file.is_empty())
  }

  fn stack(&self, trace: &WasmBacktrace) -> Vec<Value> {
    let mut frames: Vec<_> = self
      .frames(trace)
      .filter(|f| !f.name.is_empty())
      .map(|f| json!({"file":f.file,"line":f.line,"name":f.name}))
      .collect();
    frames.reverse();
    frames
  }

  fn site(&self, memory: &[u8]) -> Option<Value> {
    let at = u32::from_le_bytes(memory.get(56..60)?.try_into().ok()?);
    let line = at & 0xffff;
    let file = self.files.get(((at >> 16) & 0xff) as usize)?;
    (line > 0 && at != u32::MAX).then(|| json!({"file":file,"line":line}))
  }
}

fn record(caller: &mut Caller<'_, State>, name: &str, args: &[f64], result: f64) {
  CURRENT.with_borrow_mut(|o| {
    let Some(o) = o.as_mut().filter(|o| o.active) else {
      return;
    };
    let mut source = Value::Null;
    if o.marked
      && matches!(name, "emit" | "emit_gap")
      && let Some(memory) = caller.get_export("memory").and_then(wasmtime::Extern::into_memory)
      && let Some(site) = o.site(memory.data(&*caller))
    {
      source = site;
      if name == "emit_gap" && !o.fault.is_empty() {
        o.attach(&mut source, &o.fault);
      }
    } else if o.lines.are_there() {
      let trace = WasmBacktrace::force_capture(caller);
      if let Some(frame) = o.frames(&trace).next() {
        source = json!({"file":frame.file,"line":frame.line});
        if session::read_status() == 1 {
          let mut at = source.clone();
          o.attach(&mut at, &o.stack(&trace));
          evidence::formed(o.number, at);
        }
      }
    }
    if let Some(recording) = &mut o.recording {
      if let Some(event) = evidence::recorded_word(o.number, name, args, result, source) {
        recording.push(event);
      }
    } else {
      evidence::word(o.number, name, args, result, source);
    }
  });
}

fn link_recording(store: &mut Store<State>, linker: &mut Linker<State>) -> wasmtime::Result<()> {
  link(store, linker)?;
  // Rust can replace a multiplication with addition and move it to
  // another line. Quantity methods supply the caller and the actual
  // operands and result, before any such change of representation.
  linker.func_wrap(
    "debug",
    "quantity",
    |at: i32, op: i32, left: f64, right: f64, result: f64| {
      CURRENT.with_borrow_mut(|o| {
        let Some(o) = o.as_mut().filter(|o| o.active) else {
          return;
        };
        let Some(recording) = &mut o.recording else { return };
        let line = at & 0xffff;
        let Some(file) = o.files.get((at >> 16) as usize).filter(|_| line > 0) else {
          return;
        };
        let Some(name) = ["f64.add", "f64.sub", "f64.mul"].get(op as usize) else {
          return;
        };
        recording.push(json!({
            "kind":"arithmetic","op":name,"left":left,"right":right,"result":result,
            "code":{"file":file,"line":line},"quantity":true
        }));
      });
    },
  )?;
  linker.func_wrap("debug", "decision", |result: i64, site: i32, left: i64, right: i64| {
    CURRENT.with_borrow_mut(|o| {
      if let Some(o) = o
        && o.active
        && let Some(recording) = &mut o.recording
        && recording.events.len() <= MAX_EVENTS
        && let Some(event) = recording.probes.event(site, result, left, right)
      {
        recording.push(event);
      }
    });
    result
  })?;
  Ok(())
}

fn link(_: &mut Store<State>, linker: &mut Linker<State>) -> wasmtime::Result<()> {
  linker.allow_shadowing(true);
  linker.func_wrap("debug", "fault", |caller: Caller<'_, State>, code: i32| {
    CURRENT.with_borrow_mut(|o| {
      if let Some(o) = o
        && code != 0
        && (o.replaying || o.active)
      {
        o.fault = o.stack(&WasmBacktrace::force_capture(&caller));
      }
    })
  })?;
  macro_rules! words {
    ($($name:ident($($value:ident: $kind:ty),*) -> $gives:ty;)*) => {
      $(linker.func_wrap("core",stringify!($name),|mut caller:Caller<'_,State>, $($value:$kind),*|->wasmtime::Result<$gives>{
        loxodrome_host::asked(&mut caller)?;
        loxodrome_host::limit_profile(&mut caller,stringify!($name))?;
        let result=session::$name($($value),*);
        loxodrome_host::charge_profile(&mut caller,stringify!($name))?;
        record(&mut caller,stringify!($name),&[$(f64::from($value)),*],f64::from(result));
        loxodrome_host::checked_read(result)
      })?;)*
    };
  }
  each_word!(words);
  Ok(())
}

// Freeze only accepted rows. Rejected geometry is never a drawing.
// Keep nanodegrees for surveying and the judge's east/north frame for SVG.
fn scene(answer: &mut Value, context: &[Value]) {
  let mut ids = Vec::new();
  let mut add = |v: &Value| {
    if let Some(id) = v.as_str()
      && !ids.contains(&id.to_owned())
    {
      ids.push(id.to_owned())
    }
  };
  for id in answer["subjects"].as_array().into_iter().flatten() {
    add(id);
  }
  for r in answer["reads"].as_array().into_iter().flatten() {
    add(&r["id"]);
    add(&r["other"]);
    match r["op"].as_str() {
      Some("near_place" | "near_thing" | "near_place_if_covered" | "near_thing_if_covered" | "along_open") => {
        for v in [&r["value"], &r["right"]] {
          for id in v.as_array().into_iter().flatten() {
            add(id);
          }
        }
      }
      Some("link_at" | "parent") => add(&r["value"]),
      _ => {}
    }
  }
  // A reduced witness can need other rows to satisfy links. Append
  // them after the subjects so the original local frame stays fixed.
  for id in context.iter().take(32) {
    add(id);
  }
  session::with(|s| {
    let Some(map) = s.map() else { return };
    let rows: Vec<_> = ids
      .iter()
      .filter_map(|name| map.ids.find(name))
      .filter(|&t| map.kind(t) != loxodrome_engine::map::NOT_HERE)
      .collect();
    let origin = rows
      .iter()
      .find(|&&t| !map.ecef(t).is_empty())
      .map(|&t| map.position(t, 0));
    let frame = origin.map(loxodrome_engine::frame::LocalFrame::at);
    answer["origin"] = json!(origin);
    answer["things"] = rows
      .into_iter()
      .map(|t| {
        let kind = map.kind(t);
        let geometry = map.schema.of(kind).find(|p| p.geometry());
        let shape = geometry.map(|p| &p.holds);
        let points = map
          .ecef(t)
          .iter()
          .enumerate()
          .map(|(i, &point)| {
            let mut p = json!(map.position(t, i));
            p["xy_um"] = json!(frame.map(|f| f.project(point)));
            p
          })
          .collect::<Vec<_>>();
        json!({"id":map.id(t),"kind":map.schema.table(kind),"shape":shape,"points":points})
      })
      .collect();
    if let Some(f) = frame {
      for key in ["at", "shown", "reads", "window"] {
        if let Some(value) = answer.get_mut(key) {
          project(value, &f);
        }
      }
    }
  });
}

fn project(value: &mut Value, frame: &loxodrome_engine::frame::LocalFrame) {
  if let (Some(lat), Some(lon)) = (value["lat_ndeg"].as_i64(), value["lon_ndeg"].as_i64()) {
    value["xy_um"] = json!(frame.project(loxodrome_engine::frame::ecef(lat, lon)));
  } else {
    match value {
      Value::Array(a) => a.iter_mut().for_each(|v| project(v, frame)),
      Value::Object(o) => o.values_mut().for_each(|v| project(v, frame)),
      _ => {}
    }
  }
}
