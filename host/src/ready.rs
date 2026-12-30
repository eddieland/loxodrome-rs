//! Probe for docs/study-compiler-speed.md: machine code that is ready before
//! somebody asks for it. It decides nothing about a rule. What cannot be read
//! or compiled here is compiled where it always was, with the same error.
//!
//! `LOX_COMPILED=FOLDER` keeps the code between runs. `LOX_COMPILE_JOBS=1`
//! switches the threads off.

use std::collections::HashMap;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::{env, fs, thread};

use wasmtime::{Engine, Module};

#[derive(Default)]
pub struct Ready(Mutex<HashMap<Vec<u8>, Module>>);

impl Ready {
  /// The module from these bytes, compiled at most once.
  pub fn module(&self, engine: &Engine, bytes: &[u8]) -> wasmtime::Result<Module> {
    if let Some(found) = self.0.lock().ok().and_then(|all| all.get(bytes).cloned()) {
      return Ok(found);
    }
    let made = kept_or_made(engine, bytes)?;
    if let Ok(mut all) = self.0.lock() {
      all.insert(bytes.to_vec(), made.clone());
    }
    Ok(made)
  }

  /// Compile all of them, the largest first, on each processor.
  pub fn prepare(&self, engine: &Engine, mut all: Vec<&[u8]>) {
    let jobs = env::var("LOX_COMPILE_JOBS").ok().and_then(|jobs| jobs.parse().ok());
    let jobs = jobs.unwrap_or_else(|| thread::available_parallelism().map_or(1, usize::from));
    if jobs < 2 || all.len() < 2 {
      return;
    }
    all.sort_by_key(|bytes| std::cmp::Reverse(bytes.len()));
    let next = AtomicUsize::new(0);
    thread::scope(|scope| {
      for _ in 0..jobs.min(all.len()) {
        scope.spawn(|| {
          while let Some(bytes) = all.get(next.fetch_add(1, Ordering::Relaxed)) {
            let _ = self.module(engine, bytes);
          }
        });
      }
    });
  }
}

fn kept_or_made(engine: &Engine, bytes: &[u8]) -> wasmtime::Result<Module> {
  let Some(folder) = env::var_os("LOX_COMPILED").map(PathBuf::from) else {
    return Module::new(engine, bytes);
  };
  let mut name = DefaultHasher::new();
  (bytes, engine.precompile_compatibility_hash()).hash(&mut name);
  let file = folder.join(format!("{:016x}.cwasm", name.finish()));
  if let Some(module) = read(engine, &file, bytes) {
    return Ok(module);
  }
  let made = Module::new(engine, bytes)?;
  // A run without the file is only slower, so nobody hears of a full disk.
  let _ = write(&folder, &file, bytes, &made);
  Ok(made)
}

/// An entry is the length of the module, the module itself, a digest of the
/// code, and the code. So the name of the file proves nothing: the whole
/// module is compared.
fn read(engine: &Engine, file: &Path, bytes: &[u8]) -> Option<Module> {
  let kept = fs::read(file).ok()?;
  let (length, rest) = kept.split_at_checked(8)?;
  let (module, rest) = rest.split_at_checked(usize::from_le_bytes(length.try_into().ok()?))?;
  let (sum, code) = rest.split_at_checked(8)?;
  if module != bytes || sum != sum_of(code) {
    return None;
  }
  // SAFETY: only `write` puts files there, in a folder that the user trusts as
  // much as this program. Wasmtime refuses another version and other settings.
  unsafe { Module::deserialize(engine, code) }.ok()
}

fn write(folder: &Path, file: &Path, bytes: &[u8], made: &Module) -> wasmtime::Result<()> {
  let code = made.serialize()?;
  let entry = [&bytes.len().to_le_bytes()[..], bytes, &sum_of(&code), &code].concat();
  fs::create_dir_all(folder)?;
  let own = file.with_extension(format!("{}-{:?}", std::process::id(), thread::current().id()));
  fs::write(&own, entry)?;
  fs::rename(own, file)?;
  Ok(())
}

fn sum_of(code: &[u8]) -> [u8; 8] {
  let mut sum = DefaultHasher::new();
  code.hash(&mut sum);
  sum.finish().to_le_bytes()
}
