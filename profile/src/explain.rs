//! A watch on the selected call only. Run the whole rule so a later trap
//! invalidates even an earlier, apparently complete result.
use std::cell::RefCell;

use loxodrome_engine::judge::explain as evidence;
use loxodrome_engine::{each_word, rows, session};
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
}

thread_local! {
  static CURRENT:RefCell<Option<Observer>> = const {RefCell::new(None)};
}

/// Run a single compiled rule or look up a schema finding. The rule comes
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
  let before = session::selected();
  let map = match open_map(layout, rows) {
    Ok(map) => map,
    Err(e) => return Ok(json!({"status":"refused","problem":rows::refused(layout,rows,&e)["problems"][0]})),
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
    match judge(layout, module, measures, files, key, times, &said) {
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
          scene(answer);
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
  session::drop_map(map);
  session::select(before);
  result
}

fn judge(
  layout: &str,
  module: &[u8],
  measures: &[Vec<u8>],
  files: &Value,
  key: &str,
  times: u32,
  said: &Value,
) -> Result<(Vec<Value>, bool), String> {
  let mut config = Config::new();
  config.wasm_backtrace_details(WasmBacktraceDetails::Disable);
  let host = Host::watched(config, WATCH)?;
  let measures = measures
    .iter()
    .map(|m| Measures::new(&host, layout, m))
    .collect::<Result<Vec<_>, _>>()?;
  let mut rule = Rule::new(&host, layout, module, &measures)?;
  rule.allow(times);
  let text = |name: &str| files[name]["text"].as_str().unwrap_or_default();
  rule.lay(layout, text("override"), text("profile"))?;
  let wrong = rule.check()?;
  if !wrong.is_empty() {
    return Err(wrong.join("\n"));
  }
  let number = rule.observe(key, files)?;
  let paths: Vec<_> = said["files"]
    .as_array()
    .into_iter()
    .flatten()
    .filter_map(|f| f.as_str().map(str::to_owned))
    .collect();
  let observer = Observer {
    number,
    active: false,
    module: None,
    lines: Lines::new(module, paths.clone())?,
    files: paths,
    marked: loxodrome_digest::module::section(module, ".debug_lox") == Some(b"1"),
  };
  let before = CURRENT.replace(Some(observer));
  let result = rule.all();
  CURRENT.replace(before);
  Ok((evidence::finish(number, &result?)?, rule.is_on_trial()))
}

const WATCH: Watch = Watch {
  link,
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
        o.active = evidence::active(o.number);
      }
    })
  },
  end: |_, code, memory| {
    CURRENT.with_borrow(|o| {
      let Some(o) = o.as_ref().filter(|o| o.active && o.marked) else {
        return;
      };
      if matches!(code, Some(0 | 2))
        && let Some(site) = o.site(memory)
      {
        evidence::formed(o.number, site);
      }
    })
  },
};

impl Observer {
  fn site(&self, memory: &[u8]) -> Option<Value> {
    let at = u32::from_le_bytes(memory.get(56..60)?.try_into().ok()?);
    let line = at & 0xffff;
    let file = self.files.get(((at >> 16) & 0xff) as usize)?;
    (line > 0 && at != u32::MAX).then(|| json!({"file":file,"line":line}))
  }
}

fn record(caller: &mut Caller<'_, State>, name: &str, args: &[f64], result: f64) {
  CURRENT.with_borrow(|o| {
    let Some(o) = o.as_ref().filter(|o| o.active) else {
      return;
    };
    let mut source = Value::Null;
    if o.marked
      && matches!(name, "emit" | "emit_gap")
      && let Some(memory) = caller.get_export("memory").and_then(wasmtime::Extern::into_memory)
      && let Some(site) = o.site(memory.data(&*caller))
    {
      source = site;
    } else if o.lines.are_there() {
      let trace = WasmBacktrace::force_capture(caller);
      let offsets = trace
        .frames()
        .iter()
        .filter(|f| o.module.as_ref().is_some_and(|m| Module::same(m, f.module())))
        .filter_map(|f| f.module_offset());
      if let Some(frame) = offsets
        .flat_map(|offset| o.lines.at(offset))
        .find(|f| !f.file.is_empty())
      {
        source = json!({"file":frame.file,"line":frame.line});
      }
    }
    evidence::word(o.number, name, args, result, source);
  });
}

fn link(_: &mut Store<State>, linker: &mut Linker<State>) -> wasmtime::Result<()> {
  linker.allow_shadowing(true);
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
fn scene(answer: &mut Value) {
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
