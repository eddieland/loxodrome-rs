use std::fs;
use std::process::Command;

#[test]
#[ignore = "needs Taplo CLI on PATH"]
fn check_the_playground_with_and_without_a_typo() {
  let dir = std::env::temp_dir().join(format!("park-editor-{}", std::process::id()));
  fs::create_dir(&dir).unwrap();
  let printed = Command::new(env!("CARGO_BIN_EXE_lox-schema"))
    .arg("editor")
    .output()
    .unwrap();
  assert!(printed.status.success());
  let schema = dir.join("editor.json");
  fs::write(&schema, printed.stdout).unwrap();
  let check = |source: &str| {
    let file = dir.join("park.toml");
    fs::write(&file, source).unwrap();
    Command::new("taplo")
      .args(["lint", "--no-auto-config", "--schema"])
      .arg(format!("file://{}", schema.display()))
      .arg(file)
      .output()
      .unwrap()
  };
  let park = include_str!("../../example/playground/schema.toml");
  let original = check(park);
  let typo = check(&park.replace("choice =", "choices ="));
  fs::remove_dir_all(dir).unwrap();
  assert!(original.status.success(), "{original:?}");
  assert!(!typo.status.success());
  assert!(String::from_utf8_lossy(&typo.stderr).contains("choices"), "{typo:?}");
}
