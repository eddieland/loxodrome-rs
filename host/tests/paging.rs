//! The command on a map that is larger than its memory, for somebody who asks
//! for paging and for somebody who does not.
#![cfg(all(target_os = "linux", target_pointer_width = "64"))]

use std::fmt::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;

/// Not the usual temporary folder, which can itself be in memory.
fn folder(name: &str) -> PathBuf {
  let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  std::fs::create_dir_all(&dir).unwrap();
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
  dir
}

/// Judge that map without rules, after `limits` of a shell.
fn judge(dir: &Path, limits: &str, paging: Option<&str>, args: &str) -> Output {
  let line = format!("{limits} \"$0\" {args}");
  let mut command = Command::new("sh");
  command
    .args(["-c", &line, env!("CARGO_BIN_EXE_lox-judge")])
    .current_dir(dir)
    .env("TMPDIR", dir)
    .env_remove("LOX_PAGING");
  if let Some(paging) = paging {
    command.env("LOX_PAGING", paging);
  }
  command.output().unwrap()
}

fn said(output: &Output) -> &str {
  std::str::from_utf8(&output.stderr).unwrap()
}

#[test]
fn a_map_larger_than_the_memory_gets_the_same_report() {
  let dir = folder("limited");
  let files = "schema.json map.json";
  let free = judge(&dir, "", None, files);
  // The last link leads nowhere.
  assert!(String::from_utf8_lossy(&free.stdout).contains("schema.missing"));
  // Paged, this map took less than 25 MiB. In memory it took more than 60.
  let limit = "ulimit -d 40960;";
  assert!(!String::from_utf8_lossy(&judge(&dir, limit, None, files).stdout).contains("schema.missing"));
  let paged = judge(&dir, limit, Some("always"), files);
  assert_eq!(paged.status.code(), free.status.code());
  assert!(paged.stdout == free.stdout);
  assert_eq!((said(&free), said(&paged)), ("", ""));
  assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 2);
  assert_eq!(judge(&dir, "", Some("sometimes"), files).status.code(), Some(2));
}

/// A file of more than one block ends this process, as a full disk could.
#[test]
fn nobody_who_did_not_ask_needs_a_disk() {
  let dir = folder("unasked");
  let free = judge(&dir, "", Some("never"), "--record-passes schema.json map.json");
  for args in ["schema.json map.json", "schema.json /dev/stdin"] {
    let limits = "ulimit -f 1; cat map.json |";
    let out = judge(&dir, limits, None, &format!("--record-passes {args}"));
    assert_eq!(out.status.code(), free.status.code(), "{}", said(&out));
    assert!(out.stdout == free.stdout && out.stderr.is_empty());
  }
  // The same limit for somebody who asked. All stays in memory.
  let out = judge(
    &dir,
    "ulimit -f 1;",
    Some("always"),
    "--record-passes schema.json map.json",
  );
  assert!(out.stdout == free.stdout);
  assert!(said(&out).starts_with("note: The map stays in memory: ") && said(&out).contains("ulimit -f"));
}

#[test]
fn each_line_of_the_timings_is_json() {
  let dir = folder("timings");
  let notes = |limits, paging| {
    let out = judge(&dir, limits, paging, "--timings schema.json map.json");
    let lines = said(&out)
      .lines()
      .map(|line| serde_json::from_str::<Value>(line).unwrap());
    let stages: Vec<_> = lines.map(|line| line["stage"].as_str().unwrap().to_owned()).collect();
    assert!(stages.iter().any(|one| one == "tree"));
    stages.iter().filter(|one| *one == "note").count()
  };
  assert_eq!(notes("", None), 0);
  assert_eq!(notes("", Some("always")), 0);
  assert_eq!(notes("ulimit -f 1;", Some("always")), 1);
}
