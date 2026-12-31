//! `lox-compile` with its files.

use std::path::PathBuf;
use std::{env, fs, process};

use serde_json::json;

use super::yard::{KINDS, Yard};
use crate::command::command;

/// A folder of its own for one test.
struct Folder(PathBuf);

impl Folder {
  fn new(name: &str) -> Self {
    let folder = env::temp_dir().join(format!("lox-compile-{name}-{}", process::id()));
    fs::create_dir_all(&folder).unwrap();
    Self(folder)
  }

  fn file(&self, name: &str, text: &str) -> String {
    let path = self.0.join(name);
    fs::write(&path, text).unwrap();
    path.to_str().unwrap().to_owned()
  }

  fn holds(&self, name: &str) -> bool {
    self.0.join(name).exists()
  }
}

impl Drop for Folder {
  fn drop(&mut self) {
    let _ = fs::remove_dir_all(&self.0);
  }
}

fn run(given: &[&str]) -> u8 {
  command(given.iter().map(|one| (*one).to_owned()).collect())
}

#[test]
fn a_tree_is_compiled_with_the_kinds_beside_it() {
  let folder = Folder::new("tree");
  let judge = json!({
    "name": "judge", "at": [1, 1, 1], "parameters": [["post", 1, 1, 1, [1, 1, 1, "name", "Post"]]],
    "returns": [1, 1, 1, "name", "Measured"],
    "body": [[1, 1, 1, "return", [1, 1, 1, "call", [1, 1, 1, "name", "Measured"], [[1, 1, 1, "int", 7]], []]]],
  });
  let imports = json!([["loxodrome.rules", "Measured", "Measured"], ["kinds", "Post", "Post"]]);
  let tree = json!({
    "files": [{"name": "some.ts", "path": "some.ts", "imports": imports, "functions": [judge]}],
    "rule": {"at": [1, 1, 1], "class": "Post"},
  });
  let said = json!({
    "rule": {
      "id": "post.some", "version": 1, "kind": "post", "link": null, "numbers": [],
      "limit": {"name": "most", "stricter": 1, "break_at": false},
    },
    "examples": [], "words": {},
  });
  let (tree, kinds) = (
    folder.file("some.tree.json", &tree.to_string()),
    folder.file("kinds.py", KINDS),
  );
  let (said, out) = (
    folder.file("some.json", &said.to_string()),
    folder.file("some.wasm", ""),
  );
  let given = [tree.as_str(), &kinds, &said, &out];
  assert_eq!(run(&given), 0);
  let plain = fs::read(&out).unwrap();
  assert_eq!(Yard::open(&plain).judge(0), "7");
  // Only these two say more.
  for more in ["--lines", "--explain"] {
    assert_eq!(run(&[&[more], &given[..]].concat()), 0);
    assert!(fs::read(&out).unwrap().len() > plain.len(), "{more}");
  }
  assert_eq!(run(&[&given[..], &["4"]].concat()), 0);
  // A number of times is one from 0 to 255.
  assert_eq!(run(&[&given[..], &["256"]].concat()), 2);
}

#[test]
fn a_command_that_fails_writes_nothing() {
  let folder = Folder::new("failure");
  let rule = folder.file("some.py", "import os\n");
  let said = folder.file("some.json", "{}");
  let out = folder.0.join("some.wasm");
  let (rule, said, out) = (rule.as_str(), said.as_str(), out.to_str().unwrap());
  for given in [
    &[][..],
    &[rule, said],
    &[rule, said, out],
    &[rule, rule, out],
    &[said, said, out],
    &["nowhere.py", said, out],
    &[rule, said, out, "1", "2"],
  ] {
    assert_eq!(run(given), 2, "{given:?}");
    assert!(!folder.holds("some.wasm"), "{given:?}");
  }
}
