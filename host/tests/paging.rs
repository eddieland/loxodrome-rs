//! The command on a map that is larger than its memory, for somebody who asks
//! for paging and for somebody who does not.
#![cfg(all(target_os = "linux", target_pointer_width = "64"))]

#[path = "paging/map.rs"]
mod map;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;

/// Not the usual temporary folder, which can itself be in memory.
fn folder(name: &str) -> PathBuf {
  let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
  std::fs::create_dir_all(&dir).unwrap();
  map::write(&dir);
  dir
}

/// The command tries TMPDIR and then /var/tmp. On a container's overlay
/// both can be ineligible, in which case the command must say exactly why.
fn fallback(dir: &Path) -> String {
  let folders = [dir, Path::new("/var/tmp")];
  for folder in folders {
    let kind = Command::new("stat")
      .args(["-f", "-c", "%t"])
      .arg(folder)
      .output()
      .unwrap();
    assert!(kind.status.success());
    if matches!(kind.stdout.as_slice(), b"ef53\n" | b"58465342\n") {
      return String::new();
    }
  }
  format!(
    "The map stays in memory: {} is not on ext4 or xfs, /var/tmp is not on ext4 or xfs. Set TMPDIR or --spill DIR.",
    dir.display()
  )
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
  // Paged, this map took less than 18 MiB. In memory it took more than 30.
  let limit = "ulimit -d 24576;";
  assert!(!String::from_utf8_lossy(&judge(&dir, limit, None, files).stdout).contains("schema.missing"));
  let note = fallback(&dir);
  let paged = judge(&dir, if note.is_empty() { limit } else { "" }, Some("always"), files);
  assert_eq!(paged.status.code(), free.status.code());
  assert!(paged.stdout == free.stdout);
  assert_eq!(said(&free), "");
  let expected = if note.is_empty() {
    note
  } else {
    format!("note: {note}\n")
  };
  assert_eq!(said(&paged), expected);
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
    let lines: Vec<_> = lines.collect();
    assert!(lines.iter().any(|one| one["stage"] == "tree"));
    lines
      .into_iter()
      .filter(|one| one["stage"] == "note")
      .map(|one| one["text"].as_str().unwrap().to_owned())
      .collect::<Vec<_>>()
  };
  assert!(notes("", None).is_empty());
  let expected = fallback(&dir);
  assert_eq!(notes("", Some("always")), expected.lines().collect::<Vec<_>>());
  assert_eq!(
    notes("ulimit -f 1;", Some("always")),
    ["The map stays in memory: this process has a limit for the size of a file (ulimit -f)."]
  );
}
