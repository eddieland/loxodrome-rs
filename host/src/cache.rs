//! Compiled modules on disk, so that the next run does not compile them again.
//!
//! An entry holds native code. Whoever can write one can run code as the user
//! and can make a rule pass. Wasmtime cannot tell such an entry from its own
//! work, and no checksum in the same folder can either. The boundary is
//! therefore the folder: it and each entry must belong to the user and be
//! closed to everyone else. Someone who can still write there can change
//! `~/.profile` too.
//!
//! Within that boundary an entry has to prove that it fits. It holds the whole
//! WebAssembly module, which must equal the one to be judged byte for byte, so
//! no digest stands in for it. Its key covers the exact version of Wasmtime,
//! the settings of the engine, the features of the processor and the folder.
//! A checksum finds damage. Whatever does not fit counts as absent, and no
//! error of the cache reaches a report.

use std::collections::hash_map::DefaultHasher;
use std::fs::{self, DirBuilder, File, Metadata, OpenOptions};
use std::hash::{Hash, Hasher};
use std::io::{self, Read, Write};
use std::ops::Range;
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, SystemTime};

use rustix::process::{Resource, geteuid, getrlimit};
use wasmtime::{Engine, Module};

/// Turns the cache off, or names another folder by its full path.
pub const SETTING: &str = "LOX_MODULE_CACHE";
/// Changes with the layout of an entry.
const MAGIC: &[u8; 8] = b"LOXCODE1";
/// Magic, key and the two lengths. A checksum follows the two parts.
const HEAD: usize = 32;
const SUM: usize = 8;
/// Most bytes in the folder. Beyond them the oldest entries go.
const MOST: u64 = 64 << 20;
/// An entry that is used gets a new date this often.
const DAY: Duration = Duration::from_secs(24 * 60 * 60);
/// A file that is still being written after this long was left behind.
const ABANDONED: Duration = Duration::from_secs(60 * 60);
const ENTRY: &str = "lox";
const PART: &str = "part";

pub struct Cache {
  folder: PathBuf,
  /// Covers all that the native code depends on besides the module.
  key: u64,
  most: u64,
  /// Bytes written since the folder was last tidied.
  written: AtomicU64,
}

/// `None` turns the cache off.
fn folder(setting: impl Fn(&str) -> Option<PathBuf>) -> Option<PathBuf> {
  let full = |path: PathBuf| path.is_absolute().then_some(path);
  let set = |name: &str| setting(name).filter(|value| !value.as_os_str().is_empty());
  if let Some(chosen) = set(SETTING) {
    // Never relative: a folder that somebody else supplies could hold one.
    return full(chosen);
  }
  let home = || set("HOME").and_then(full);
  let caches = if cfg!(target_os = "macos") {
    home()?.join("Library/Caches")
  } else {
    let own = set("XDG_CACHE_HOME").and_then(full);
    own.or_else(|| Some(home()?.join(".cache")))?
  };
  Some(caches.join("loxodrome/modules"))
}

/// Belongs to this user, and nobody else may read or write it.
fn is_private(of: &Metadata) -> bool {
  of.uid() == geteuid().as_raw() && of.mode() & 0o077 == 0
}

/// What a file in the folder can be by its name. `write` gives no others.
#[derive(Debug, PartialEq)]
enum Named {
  /// 16 hex digits and `.lox`.
  Entry,
  /// 16 hex digits, a process, a number and `.part`.
  Part,
}

fn named(name: &str) -> Option<Named> {
  let (digest, rest) = name.split_at_checked(16)?;
  if !digest.bytes().all(|one| matches!(one, b'0'..=b'9' | b'a'..=b'f')) {
    return None;
  }
  let (writer, ending) = rest.strip_prefix('.')?.rsplit_once('.').unwrap_or(("", &rest[1..]));
  let is_number = |text: &str| !text.is_empty() && text.bytes().all(|one| one.is_ascii_digit());
  match ending {
    ENTRY if writer.is_empty() && rest.len() == ENTRY.len() + 1 => Some(Named::Entry),
    PART
      if writer
        .split_once('-')
        .is_some_and(|(id, next)| is_number(id) && is_number(next)) =>
    {
      Some(Named::Part)
    }
    _ => None,
  }
}

/// Whether an entry begins as `write` lets it begin.
fn is_marked(file: &Path) -> bool {
  let mut magic = [0; MAGIC.len()];
  File::open(file).is_ok_and(|mut file| file.read_exact(&mut magic).is_ok()) && magic == *MAGIC
}

/// Whether the folder, or the nearest one above it that exists, is the user's.
fn is_own(folder: &Path) -> bool {
  let about = folder.ancestors().find_map(|place| fs::metadata(place).ok());
  about.is_some_and(|about| about.uid() == geteuid().as_raw())
}

fn sum(parts: &[&[u8]]) -> [u8; SUM] {
  let mut hasher = DefaultHasher::new();
  for part in parts {
    hasher.write(part);
  }
  hasher.finish().to_le_bytes()
}

impl Cache {
  /// The folder of the user, unless it is off or not theirs alone.
  pub fn of_user(engine: &Engine) -> Option<Self> {
    let folder = folder(|name| std::env::var_os(name).map(PathBuf::from))?;
    // Under sudo HOME can still be that of the user. Leave nothing of root
    // there.
    if std::env::var_os(SETTING).is_none() && !is_own(&folder) {
      return None;
    }
    Self::open(folder, engine)
  }

  pub fn open(folder: PathBuf, engine: &Engine) -> Option<Self> {
    DirBuilder::new().recursive(true).mode(0o700).create(&folder).ok()?;
    let place = fs::symlink_metadata(&folder).ok()?;
    if !place.is_dir() || !is_private(&place) {
      return None;
    }
    let mut key = DefaultHasher::new();
    // Has the exact version, where Module::deserialize compares only the major
    // one, the settings, the target and the features of the processor.
    engine.precompile_compatibility_hash().hash(&mut key);
    // A folder that was copied or restored is foreign.
    (place.dev(), place.ino()).hash(&mut key);
    Some(Self {
      folder,
      key: key.finish(),
      most: MOST,
      written: AtomicU64::new(MOST),
    })
  }

  /// The module from its entry, or compiled and then kept.
  pub fn module(&self, engine: &Engine, bytes: &[u8]) -> wasmtime::Result<Module> {
    let file = self.file(bytes);
    if let Some((entry, code)) = self.read(&file, bytes) {
      // SAFETY: The file is private to this user, and `read` has found it whole
      // and equal to what `write` left for this module and this engine.
      if let Ok(module) = unsafe { Module::deserialize(engine, &entry[code]) } {
        return Ok(module);
      }
    }
    let module = Module::new(engine, bytes)?;
    if let Ok(code) = module.serialize() {
      let _ = self.write(&file, bytes, &code);
    }
    Ok(module)
  }

  fn file(&self, bytes: &[u8]) -> PathBuf {
    let name = u64::from_le_bytes(sum(&[&self.key.to_le_bytes(), bytes]));
    self.folder.join(format!("{name:016x}.{ENTRY}"))
  }

  fn head(&self, bytes: &[u8], code: &[u8]) -> [u8; HEAD] {
    let mut head = [0; HEAD];
    head[..8].copy_from_slice(MAGIC);
    head[8..16].copy_from_slice(&self.key.to_le_bytes());
    head[16..24].copy_from_slice(&(bytes.len() as u64).to_le_bytes());
    head[24..].copy_from_slice(&(code.len() as u64).to_le_bytes());
    head
  }

  /// An entry that fits in every respect, and where its native code lies. It
  /// is read whole before anything is checked, so a later change of the file
  /// has no effect.
  fn read(&self, file: &Path, bytes: &[u8]) -> Option<(Vec<u8>, Range<usize>)> {
    // To open a pipe would wait for its other end.
    if !fs::symlink_metadata(file).ok()?.is_file() {
      return None;
    }
    let mut file = File::open(file).ok()?;
    let about = file.metadata().ok()?;
    // A second name could be a file of the user that somebody else planted.
    if !about.is_file() || !is_private(&about) || about.nlink() != 1 || about.len() > self.most {
      return None;
    }
    let mut entry = Vec::with_capacity(usize::try_from(about.len()).ok()? + 1);
    file.read_to_end(&mut entry).ok()?;
    let (rest, found) = entry.split_last_chunk::<SUM>()?;
    let (head, rest) = rest.split_at_checked(HEAD)?;
    let (module, code) = rest.split_at_checked(bytes.len())?;
    if module != bytes || head != self.head(bytes, code) || *found != sum(&[head, module, code]) {
      return None;
    }
    let old = |date: SystemTime| date.elapsed().is_ok_and(|age| age > DAY);
    if about.modified().is_ok_and(old) {
      let _ = file.set_modified(SystemTime::now());
    }
    let start = HEAD + bytes.len();
    let code = start..start + code.len();
    Some((entry, code))
  }

  /// Under a name of its own first, so that no reader sees a part of it. If two
  /// processes write the same entry, the last one stays.
  fn write(&self, file: &Path, bytes: &[u8], code: &[u8]) -> io::Result<()> {
    static NEXT: AtomicU64 = AtomicU64::new(0);
    let head = self.head(bytes, code);
    let size = (HEAD + bytes.len() + code.len() + SUM) as u64;
    // One large module must not push all the others out.
    if size > self.most / 8 {
      return Ok(());
    }
    // Under `ulimit -f` the signal for a larger file would end the process.
    if getrlimit(Resource::Fsize).current.is_some_and(|most| size > most) {
      return Ok(());
    }
    if self.written.fetch_add(size, Ordering::Relaxed) + size > self.most / 8 {
      self.written.store(0, Ordering::Relaxed);
      self.tidy(size)?;
    }
    let next = NEXT.fetch_add(1, Ordering::Relaxed);
    let part = file.with_extension(format!("{}-{next}.{PART}", std::process::id()));
    let whole = || {
      let mut out = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&part)?;
      for one in [&head[..], bytes, code, &sum(&[&head, bytes, code])] {
        out.write_all(one)?;
      }
      drop(out);
      fs::rename(&part, file)
    };
    whole().inspect_err(|_| {
      let _ = fs::remove_file(&part);
    })
  }

  /// Remove the oldest entries until there is room, and files that a process
  /// left behind when it ended. The folder can hold files of the user, so only
  /// what `write` made is removed or counted.
  fn tidy(&self, room: u64) -> io::Result<()> {
    let mut entries = Vec::new();
    for one in fs::read_dir(&self.folder)? {
      let one = one?;
      let Some(named) = one.file_name().to_str().and_then(named) else {
        continue;
      };
      let path = one.path();
      // Another process can remove it at the same time.
      let Ok(about) = fs::symlink_metadata(&path) else {
        continue;
      };
      if !about.is_file() || !is_private(&about) {
        continue;
      }
      let date = about.modified()?;
      match named {
        Named::Entry if is_marked(&path) => entries.push((date, about.len(), path)),
        Named::Part if date.elapsed().is_ok_and(|age| age > ABANDONED) => {
          let _ = fs::remove_file(path);
        }
        _ => {}
      }
    }
    let mut all: u64 = entries.iter().map(|one| one.1).sum();
    if all + room <= self.most {
      return Ok(());
    }
    entries.sort();
    for (_, size, path) in entries {
      // Leave room for a while, or every new entry would look here again.
      if all + room <= self.most / 4 * 3 {
        break;
      }
      let _ = fs::remove_file(path);
      all -= size;
    }
    Ok(())
  }
}

#[cfg(test)]
mod tests {
  use std::fs::{self, Permissions};
  use std::os::unix::fs::{PermissionsExt, symlink};
  use std::path::{Path, PathBuf};
  use std::sync::atomic::{AtomicU64, Ordering};
  use std::time::SystemTime;

  use wasmtime::{Config, Engine, Instance, Module, ModuleVersionStrategy, Store};

  use super::{ABANDONED, Cache, DAY, HEAD, MAGIC, Named, SETTING, folder, named};

  /// A folder that goes with the test.
  struct Place(PathBuf);

  impl Place {
    fn new() -> Self {
      static NEXT: AtomicU64 = AtomicU64::new(0);
      let name = format!(
        "lox-cache-{}-{}",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
      );
      Self(std::env::temp_dir().join(name))
    }

    fn cache(&self, engine: &Engine) -> Cache {
      Cache::open(self.0.join("modules"), engine).expect("a private folder")
    }
  }

  impl Drop for Place {
    fn drop(&mut self) {
      let _ = fs::remove_dir_all(&self.0);
    }
  }

  fn engine(fuel: bool) -> Engine {
    Engine::new(Config::new().consume_fuel(fuel)).unwrap()
  }

  fn giving(number: i32) -> Vec<u8> {
    wat::parse_str(format!(
      "(module (func (export \"f\") (result i32) i32.const {number}))"
    ))
    .unwrap()
  }

  fn given(engine: &Engine, module: &Module) -> i32 {
    let mut store = Store::new(engine, ());
    let _ = store.set_fuel(1_000);
    let made = Instance::new(&mut store, module, &[]).unwrap();
    let f = made.get_typed_func::<(), i32>(&mut store, "f").unwrap();
    f.call(&mut store, ()).unwrap()
  }

  fn age(file: &Path, by: std::time::Duration) {
    let file = fs::File::options().append(true).open(file).unwrap();
    file.set_modified(SystemTime::now() - by).unwrap();
  }

  fn count(cache: &Cache) -> usize {
    fs::read_dir(&cache.folder).unwrap().count()
  }

  #[test]
  fn an_entry_serves_its_own_module_alone() {
    let (place, engine) = (Place::new(), engine(true));
    let cache = place.cache(&engine);
    let (one, two) = (giving(1), giving(2));
    for _ in 0..2 {
      assert_eq!(given(&engine, &cache.module(&engine, &one).unwrap()), 1);
      assert_eq!(given(&engine, &cache.module(&engine, &two).unwrap()), 2);
    }
    assert_eq!(count(&cache), 2);
    let file = cache.file(&one);
    assert_eq!(fs::metadata(&file).unwrap().permissions().mode() & 0o777, 0o600);
    assert!(cache.read(&file, &one).is_some());
    // As if both had the same digest.
    assert!(cache.read(&file, &two).is_none());
    fs::copy(&file, cache.file(&two)).unwrap();
    assert_eq!(given(&engine, &cache.module(&engine, &two).unwrap()), 2);
    // An invalid module gives the same error with and without the cache.
    let error = |module: wasmtime::Result<Module>| module.err().map(|error| format!("{error:?}"));
    assert_eq!(error(cache.module(&engine, b"no")), error(Module::new(&engine, b"no")));
  }

  /// What `is_private` is there for. Such an entry runs instead of the module.
  #[test]
  fn whoever_can_write_an_entry_decides_what_runs() {
    let (place, engine) = (Place::new(), engine(true));
    let cache = place.cache(&engine);
    let (one, other) = (giving(1), Module::new(&engine, giving(2)).unwrap());
    cache
      .write(&cache.file(&one), &one, &other.serialize().unwrap())
      .unwrap();
    assert_eq!(given(&engine, &cache.module(&engine, &one).unwrap()), 2);
  }

  #[test]
  fn a_damaged_entry_is_written_again() {
    let (place, engine) = (Place::new(), engine(true));
    let cache = place.cache(&engine);
    let one = giving(1);
    cache.module(&engine, &one).unwrap();
    let file = cache.file(&one);
    let whole = fs::read(&file).unwrap();
    let step = whole.len() / 300 + 1;
    let head = 0..HEAD + one.len() + 200;
    for at in head
      .chain((0..whole.len()).step_by(step))
      .chain(whole.len() - 8..whole.len())
    {
      let mut bad = whole.clone();
      bad[at] ^= 1;
      fs::write(&file, &bad).unwrap();
      assert!(cache.read(&file, &one).is_none(), "byte {at}");
      fs::write(&file, &whole[..at]).unwrap();
      assert!(cache.read(&file, &one).is_none(), "cut at {at}");
    }
    fs::write(&file, [&whole[..], b"x"].concat()).unwrap();
    assert!(cache.read(&file, &one).is_none());
    assert_eq!(given(&engine, &cache.module(&engine, &one).unwrap()), 1);
    assert_eq!(fs::read(&file).unwrap(), whole);
  }

  #[test]
  fn other_settings_and_other_folders_are_foreign() {
    let (place, counted) = (Place::new(), engine(true));
    let cache = place.cache(&counted);
    let one = giving(1);
    cache.module(&counted, &one).unwrap();
    let file = cache.file(&one);
    // Without fuel a rule could run for ever.
    let free = engine(false);
    let other = place.cache(&free);
    assert!(other.file(&one) != file && other.read(&file, &one).is_none());
    let mut plain = Config::new();
    plain.consume_fuel(true).cranelift_opt_level(wasmtime::OptLevel::None);
    let plain = Engine::new(&plain).unwrap();
    assert!(place.cache(&plain).read(&file, &one).is_none());
    // Restored from an archive, or copied from another machine.
    let copy = Cache::open(place.0.join("copy"), &counted).unwrap();
    let copied = copy.file(&one);
    fs::copy(&file, &copied).unwrap();
    assert!(copy.read(&copied, &one).is_none());
    assert!(cache.read(&file, &one).is_some());
  }

  /// Wasmtime alone would take code of 51.0.1 in 51.0.2.
  #[test]
  fn another_wasmtime_or_processor_is_foreign() {
    let (place, own) = (Place::new(), engine(true));
    let (cache, one) = (place.cache(&own), giving(1));
    cache.module(&own, &one).unwrap();
    let mine = cache.file(&one);
    let with = |change: &dyn Fn(&mut Config)| {
      let mut config = Config::new();
      change(config.consume_fuel(true));
      Engine::new(&config).unwrap()
    };
    let version = |text: &str| {
      let strategy = ModuleVersionStrategy::Custom(text.to_owned());
      with(&|config| {
        config.module_version(strategy.clone()).unwrap();
      })
    };
    // With a named target Wasmtime takes no feature from this processor.
    let target = format!("{}-unknown-linux-gnu", std::env::consts::ARCH);
    let plain = with(&|config| {
      config.target(&target).unwrap();
    });
    // The first is what Wasmtime itself compares: the major version.
    let major = Module::new(&own, &one).unwrap().serialize().unwrap();
    assert!(unsafe { Module::deserialize(&own, &major) }.is_ok());
    for (what, other) in [
      ("major", version("51")),
      ("patch", version("51.0.1")),
      ("processor", plain),
    ] {
      let theirs = place.cache(&other);
      assert_ne!(theirs.key, cache.key, "{what}");
      let code = Module::new(&other, &one).map(|module| module.serialize().unwrap());
      let code = code.unwrap_or_else(|_| major.clone());
      theirs.write(&theirs.file(&one), &one, &code).unwrap();
      assert!(theirs.read(&theirs.file(&one), &one).is_some(), "{what}");
      assert!(cache.read(&theirs.file(&one), &one).is_none(), "{what}");
      // Even under the name that this engine looks for.
      fs::copy(theirs.file(&one), &mine).unwrap();
      assert!(cache.read(&mine, &one).is_none(), "{what}");
      assert_eq!(given(&own, &cache.module(&own, &one).unwrap()), 1, "{what}");
      assert!(cache.read(&mine, &one).is_some(), "{what}");
    }
  }

  #[test]
  fn the_names_of_the_cache() {
    let digest = "0123456789abcdef";
    for (rest, what) in [
      (".lox", Some(Named::Entry)),
      (".12-0.part", Some(Named::Part)),
      ("0.lox", None),
      (".LOX", None),
      (".1.lox", None),
      ("..lox", None),
      (".lox.part", None),
      (".part", None),
      (".12.part", None),
      (".12-.part", None),
      (".-1.part", None),
      (".1-2-3.part", None),
      ("", None),
      (".", None),
    ] {
      assert_eq!(named(&format!("{digest}{rest}")), what, "{rest}");
    }
    for name in [
      "saved.lox",
      "0123456789ABCDEF.lox",
      "123456789abcdef.lox",
      "0123456789abcdé.lox",
      ".lox",
      "a.1-2.part",
    ] {
      assert_eq!(named(name), None, "{name}");
    }
  }

  /// `LOX_MODULE_CACHE` can name a folder with files of the user.
  #[test]
  fn files_of_the_user_neither_go_nor_count() {
    let (place, engine) = (Place::new(), engine(true));
    let mut cache = place.cache(&engine);
    cache.module(&engine, &giving(0)).unwrap();
    cache.most = 10 * fs::metadata(cache.file(&giving(0))).unwrap().len();
    let marked = [&MAGIC[..], &vec![0; 2 * usize::try_from(cache.most).unwrap()]].concat();
    let mut all = Vec::new();
    for (name, data, mode) in [
      ("saved.lox", &marked[..], 0o600),
      ("notes.part", b"x", 0o600),
      ("a.1-2.part", b"x", 0o600),
      // With the name of an entry, but it does not begin as one.
      ("0123456789abcdef.lox", &marked[1..], 0o600),
      ("0123456789abcde0.lox", b"LOX", 0o600),
      // Somebody else can read these, so this module did not write them.
      ("0123456789abcde1.lox", &marked, 0o644),
      ("0123456789abcde1.1-2.part", b"x", 0o644),
    ] {
      let file = cache.folder.join(name);
      fs::write(&file, data).unwrap();
      fs::set_permissions(&file, Permissions::from_mode(mode)).unwrap();
      age(&file, 9 * DAY);
      all.push(file);
    }
    let link = cache.folder.join("0123456789abcde2.lox");
    symlink("saved.lox", &link).unwrap();
    fs::create_dir(cache.folder.join("0123456789abcde3.lox")).unwrap();
    all.push(link);
    all.push(cache.folder.join("0123456789abcde3.lox"));
    cache.written.store(cache.most, Ordering::Relaxed);
    for number in 1..5 {
      cache.module(&engine, &giving(number)).unwrap();
    }
    cache.tidy(0).unwrap();
    assert!(all.iter().all(|file| fs::symlink_metadata(file).is_ok()));
    assert!((0..5).all(|number| cache.file(&giving(number)).exists()));
  }

  #[test]
  fn only_what_is_private_counts() {
    let (place, engine) = (Place::new(), engine(true));
    let cache = place.cache(&engine);
    let one = giving(1);
    cache.module(&engine, &one).unwrap();
    let file = cache.file(&one);
    let allow = |path: &Path, mode| fs::set_permissions(path, Permissions::from_mode(mode)).unwrap();
    for mode in [0o644, 0o620, 0o602] {
      allow(&file, mode);
      assert!(cache.read(&file, &one).is_none());
    }
    allow(&file, 0o600);
    let second = cache.folder.join("second");
    fs::hard_link(&file, &second).unwrap();
    assert!(cache.read(&file, &one).is_none());
    fs::remove_file(second).unwrap();
    assert!(cache.read(&file, &one).is_some());
    for mode in [0o755, 0o770, 0o701] {
      allow(&cache.folder, mode);
      assert!(Cache::open(cache.folder.clone(), &engine).is_none());
    }
    allow(&cache.folder, 0o700);
    let link = place.0.join("link");
    symlink(&cache.folder, &link).unwrap();
    assert!(Cache::open(link, &engine).is_none());
    assert!(Cache::open(file, &engine).is_none());
    // Of another user. Only root can make one here.
    if std::os::unix::fs::chown(&cache.folder, Some(12_345), None).is_ok() {
      assert!(Cache::open(cache.folder.clone(), &engine).is_none());
    }
  }

  #[test]
  fn the_oldest_go_when_the_folder_is_full() {
    let (place, engine) = (Place::new(), engine(true));
    let mut cache = place.cache(&engine);
    cache.module(&engine, &giving(0)).unwrap();
    let size = fs::metadata(cache.file(&giving(0))).unwrap().len();
    cache.most = 10 * size;
    let part = |name: &str| cache.folder.join(format!("0123456789abcdef.{name}.part"));
    let (left, busy, own) = (part("1-2"), part("1-3"), cache.folder.join("notes.txt"));
    for file in [&left, &busy, &own] {
      fs::write(file, "x").unwrap();
      fs::set_permissions(file, Permissions::from_mode(0o600)).unwrap();
    }
    age(&left, 2 * ABANDONED);
    age(&own, 9 * DAY);
    age(&cache.file(&giving(0)), 3 * DAY);
    // One that is used stays.
    cache.module(&engine, &giving(0)).unwrap();
    for number in 1..40 {
      cache.module(&engine, &giving(number)).unwrap();
      age(
        &cache.file(&giving(number)),
        DAY / 2 - DAY / 100 * number.unsigned_abs(),
      );
    }
    assert!((5..=13).contains(&count(&cache)), "{}", count(&cache));
    assert!(!left.exists() && busy.exists() && own.exists());
    assert!(cache.file(&giving(0)).exists() && cache.file(&giving(39)).exists());
  }

  #[test]
  fn many_at_once() {
    let (place, engine) = (Place::new(), engine(true));
    std::thread::scope(|scope| {
      for _ in 0..8 {
        scope.spawn(|| {
          // Each thread as another process: with a cache of its own.
          let cache = place.cache(&engine);
          for number in (0..5).cycle().take(40) {
            let module = cache.module(&engine, &giving(number)).unwrap();
            assert_eq!(given(&engine, &module), number);
            if number == 3 {
              let _ = fs::remove_file(cache.file(&giving(number)));
            }
          }
        });
      }
    });
    let cache = place.cache(&engine);
    let names = fs::read_dir(&cache.folder).unwrap().map(|one| one.unwrap().file_name());
    assert!(names.into_iter().all(|name| name.to_string_lossy().ends_with(".lox")));
  }

  #[test]
  fn where_it_lies() {
    let with =
      |all: &[(&str, &str)]| folder(|name| all.iter().find(|one| one.0 == name).map(|one| PathBuf::from(one.1)));
    let home = ("HOME", "/home/kay");
    assert_eq!(with(&[home, (SETTING, "off")]), None);
    assert_eq!(with(&[home, (SETTING, "park/cache")]), None);
    assert_eq!(with(&[home, (SETTING, "/c")]), Some("/c".into()));
    assert_eq!(with(&[]), None);
    assert_eq!(with(&[("HOME", "")]), None);
    if cfg!(not(target_os = "macos")) {
      let usual = Some(PathBuf::from("/home/kay/.cache/loxodrome/modules"));
      assert_eq!(with(&[home]), usual);
      assert_eq!(with(&[home, (SETTING, "")]), usual);
      assert_eq!(with(&[home, ("XDG_CACHE_HOME", "cache")]), usual);
      let own = with(&[home, ("XDG_CACHE_HOME", "/c")]);
      assert_eq!(own, Some("/c/loxodrome/modules".into()));
    }
  }
}
