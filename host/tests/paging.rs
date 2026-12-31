//! The allocator of the command, on its own and under a limit of memory.
#![cfg(all(target_os = "linux", target_pointer_width = "64"))]

use std::fmt::Write;
use std::path::PathBuf;
use std::process::{Command, Output};
use std::sync::Mutex;

use loxodrome_host::judging::paged::{Paged, begin};

#[global_allocator]
static MEMORY: Paged = Paged;

const MIB: usize = 1 << 20;
/// The whole process pages at once. One test must not see the columns of
/// another.
static ALONE: Mutex<()> = Mutex::new(());

/// Not the usual temporary folder, which can itself be in memory.
fn folder(name: &str) -> PathBuf {
  let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  std::fs::create_dir_all(&dir).unwrap();
  dir
}

/// How many mappings of nameless files in this folder the process has.
fn mapped(dir: &std::path::Path) -> usize {
  let maps = std::fs::read_to_string("/proc/self/maps").unwrap();
  let there = |line: &&str| line.contains(dir.to_str().unwrap()) && line.ends_with("(deleted)");
  maps.lines().filter(there).count()
}

#[test]
fn long_columns_keep_their_values_in_files_and_leave_nothing() {
  let _alone = ALONE.lock();
  let dir = folder("columns");
  // Before, across and after the time in which allocations go to files.
  let mut early: Vec<u64> = (0..200_000).collect();
  let paging = begin(&dir).expect("a folder on a disk");
  assert_eq!(mapped(&dir), 0);
  let short = [1_u8; 100].to_vec();
  assert_eq!(mapped(&dir), 0);
  let zeros = vec![0_u8; 3 * MIB + 1];
  assert_eq!(mapped(&dir), 1);
  assert!(zeros.iter().all(|&one| one == 0));

  early.extend(200_000..400_000);
  let mut grown = Vec::new();
  for i in 0..1_000_000_u64 {
    grown.push(i);
  }
  assert_eq!(mapped(&dir), 3);
  // Several workers grow and drop columns at once.
  std::thread::scope(|scope| {
    for seed in 0..8_u64 {
      scope.spawn(move || {
        for _ in 0..10 {
          let all: Vec<u64> = (seed..seed + 300_000).collect();
          let copy = all.clone();
          drop(all);
          assert!(copy.iter().zip(seed..).all(|(&a, b)| a == b));
        }
      });
    }
  });
  assert_eq!(mapped(&dir), 3);
  grown.truncate(100);
  grown.shrink_to_fit();
  assert_eq!(grown, (0..100).collect::<Vec<_>>());

  drop(paging);
  grown.extend(100..1_000_000);
  early.extend(400_000..600_000);
  assert!(grown.iter().zip(0..).all(|(&a, b)| a == b));
  assert!(early.iter().zip(0..).all(|(&a, b)| a == b) && early.len() == 600_000);
  drop((early, grown, zeros, short));
  assert_eq!(mapped(&dir), 0);
  assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 0);
}

#[test]
fn a_folder_in_memory_is_no_scratch() {
  let _alone = ALONE.lock();
  if std::path::Path::new("/dev/shm").is_dir() {
    assert!(begin("/dev/shm".as_ref()).is_none());
  }
  assert!(begin("/no/such/folder".as_ref()).is_none());
}

/// Judge a map without rules, in a shell that limits private memory.
fn judge(dir: &std::path::Path, paging: &str, limit_mib: Option<usize>) -> Output {
  let limit = limit_mib.map_or(String::new(), |mib| format!("ulimit -d {} && ", mib * 1024));
  Command::new("sh")
    .args([
      "-c",
      &format!("{limit}exec \"$0\" \"$@\""),
      env!("CARGO_BIN_EXE_lox-judge"),
    ])
    .arg(dir.join("schema.json"))
    .arg(dir.join("map.json"))
    .env("LOX_PAGING", paging)
    .env("TMPDIR", dir)
    .output()
    .unwrap()
}

#[test]
fn a_map_larger_than_the_memory_gets_the_same_report() {
  let _alone = ALONE.lock();
  let dir = folder("limited");
  let schema = r#"name = "walks"
version = 1
crs = "OGC:CRS84"
[kind.Path]
about = "One stage of a walk."
[kind.Path.geometry]
holds = "line"
required = true
about = "Walking direction."
[kind.Path.next]
link = "Path"
about = "The stage after it."
"#;
  let schema = loxodrome_schema::read("schema.toml", schema).unwrap();
  std::fs::write(dir.join("schema.json"), schema.json()).unwrap();
  let mut map = String::from(r#"{"crs":"OGC:CRS84","path":["#);
  for row in 0..100_000 {
    let comma = if row == 0 { "" } else { "," };
    write!(map, r#"{comma}{{"id":"W{row}","next":"W{}","geometry":["#, row + 1).unwrap();
    for x in 0..10 {
      let comma = if x == 0 { "" } else { "," };
      write!(map, "{comma}[{},{}]", 1_000_000 + x * 9, 2_000_000 + row * 9).unwrap();
    }
    map += "]}";
  }
  map += "]}";
  std::fs::write(dir.join("map.json"), &map).unwrap();

  let free = judge(&dir, "never", None);
  assert!(free.stderr.is_empty(), "{}", String::from_utf8_lossy(&free.stderr));
  // The last link leads nowhere.
  assert!(String::from_utf8_lossy(&free.stdout).contains("schema.missing"));
  // Paged, this map took less than 25 MiB. In memory it took more than 60.
  let limit = Some(40);
  assert_eq!(judge(&dir, "never", limit).status.code(), None);
  let paged = judge(&dir, "always", limit);
  assert_eq!(paged.status.code(), free.status.code());
  assert!(paged.stdout == free.stdout);
  assert!(String::from_utf8_lossy(&paged.stderr).contains(dir.to_str().unwrap()));
  assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 2);
  assert_eq!(judge(&dir, "sometimes", None).status.code(), Some(2));
}
