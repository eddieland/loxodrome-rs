//! What a caller of `lox-rs` can rely on, in the process of the test. The
//! comparison with the Python command stays in `tests/test_rust_command.py`.
//!
//! The rule is `chute.steep` of the park, compiled by 0.1.0 and taken from a
//! kept run in `tests/`. So nothing here needs Python or a build step.

use std::cell::RefCell;
use std::ffi::OsString;
use std::fs;
use std::io::{self, ErrorKind, Write};
use std::path::PathBuf;

use loxodrome_cli::{Outside, run};
use loxodrome_host::keep::open_file;
use serde_json::{Value, json};

const HARNESS: &[(&str, &str)] = &[("CLAUDECODE", "1")];
/// It falls 1 m on the 1113.195 mm that 10,000 nanodegrees are at the equator.
/// That is 898 mm for each metre, and the limit is 700.
const STEEP: &str = r#"{"id":"A","geometry":[[0,0,1000],[10000,0,0]]}"#;
const FLAT: &str = r#"{"id":"A","geometry":[[0,0,100],[10000,0,0]]}"#;

/// What one call left behind.
struct Said {
  code: u8,
  out: String,
  err: String,
  /// The streams in the order in which they were written.
  order: String,
}

impl Said {
  fn json(&self) -> Value {
    serde_json::from_str(&self.out).unwrap_or_else(|error| panic!("{error}: {}", self.out))
  }
}

/// One of the two streams. Both write to the same list.
struct Stream<'a>(char, &'a RefCell<Vec<(char, Vec<u8>)>>);

impl Write for Stream<'_> {
  fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
    self.1.borrow_mut().push((self.0, bytes.to_vec()));
    Ok(bytes.len())
  }

  fn flush(&mut self) -> io::Result<()> {
    Ok(())
  }
}

/// A stdout that nobody can write to.
struct Broken(ErrorKind);

impl Write for Broken {
  fn write(&mut self, _: &[u8]) -> io::Result<usize> {
    Err(self.0.into())
  }

  fn flush(&mut self) -> io::Result<()> {
    Ok(())
  }
}

fn call(words: &[&str], is_terminal: bool, env: &[(&str, &str)]) -> Said {
  let all = RefCell::new(Vec::new());
  let code = run(Outside {
    words: words.iter().map(OsString::from).collect(),
    env: &|name| env.iter().find(|one| one.0 == name).map(|one| one.1.into()),
    is_terminal,
    stdout: &mut Stream('o', &all),
    stderr: &mut Stream('e', &all),
  });
  let all = all.into_inner();
  let text = |stream: char| {
    let parts = all.iter().filter(|one| one.0 == stream);
    String::from_utf8(parts.flat_map(|one| one.1.clone()).collect()).expect("all output is UTF-8")
  };
  let mut order: Vec<_> = all.iter().map(|one| one.0).collect();
  order.dedup();
  Said {
    code,
    out: text('o'),
    err: text('e'),
    order: order.into_iter().collect(),
  }
}

/// As from a script, which has no terminal and no harness.
fn lox(words: &[&str]) -> Said {
  call(words, false, &[])
}

/// A run of the park that 0.1.0 kept.
fn kept(name: &str) -> String {
  format!("{}/../tests/{name}-0.1.0.lox", env!("CARGO_MANIFEST_DIR"))
}

/// A folder as `lox compile --out` writes it, with one map. Each test has its
/// own.
struct Park {
  folder: String,
  map: String,
}

impl Park {
  fn new(name: &str, run: &str, chutes: &[&str]) -> Self {
    let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("contract-{name}"));
    fs::create_dir_all(&folder).unwrap();
    let run = open_file(kept(run)).unwrap();
    fs::write(folder.join("schema.json"), &run.schema).unwrap();
    fs::write(folder.join("chute_steep.wasm"), run.modules().next().unwrap()).unwrap();
    let map = folder.join("map.json");
    let chutes = chutes.join(",");
    fs::write(&map, format!(r#"{{"crs":"OGC:CRS84","chute":[{chutes}]}}"#)).unwrap();
    let text = |path: PathBuf| path.to_str().unwrap().to_owned();
    Self {
      folder: text(folder),
      map: text(map),
    }
  }

  fn steep(name: &str, chutes: &[&str]) -> Self {
    Self::new(name, "chute-height", chutes)
  }

  /// `before` stands in front of the command and `after` at the end.
  fn judge(&self, before: &[&str], after: &[&str]) -> Said {
    self.judge_in(before, after, false, &[])
  }

  fn judge_in(&self, before: &[&str], after: &[&str], is_terminal: bool, env: &[(&str, &str)]) -> Said {
    let line = ["judge", &self.folder, "--map", &self.map];
    call(&[before, &line, after].concat(), is_terminal, env)
  }
}

/// Steep chutes with the ids C00, C01 and so on.
fn many(count: usize) -> Vec<String> {
  (0..count)
    .map(|n| STEEP.replace("\"A\"", &format!("\"C{n:02}\"")))
    .collect()
}

fn keys(list: &Value) -> Vec<&str> {
  let all = list.as_array().unwrap().iter();
  all.map(|one| one["key"].as_str().unwrap()).collect()
}

#[test]
fn judge_says_by_its_exit_code_what_it_found() {
  let said = Park::steep("pass", &[FLAT]).judge(&["--json"], &[]);
  assert_eq!((said.code, &said.json()["cli"]["ok"]), (0, &json!(true)));
  let said = Park::steep("finding", &[STEEP]).judge(&["--json"], &[]);
  assert_eq!((said.code, &said.json()["cli"]["status"]), (4, &json!("findings")));
  // An example of this old build expects what the engine no longer says.
  let said = Park::new("stopped", "chute-gap", &[STEEP]).judge(&["--json"], &[]);
  let result = said.json();
  assert_eq!((said.code, &result["findings"]), (1, &json!([])));
  assert_eq!(result["stopped"][0]["rule"], "chute.steep");
  let park = Park::steep("refused", &[]);
  fs::write(&park.map, r#"{"chute":[]}"#).unwrap();
  let said = park.judge(&["--json"], &[]);
  assert_eq!((said.code, &said.json()["problems"][0]["code"]), (3, &json!("crs")));
}

#[test]
fn other_commands_have_their_own_exit_codes() {
  let park = Park::steep("codes", &[STEEP]);
  let (folder, map) = (park.folder.as_str(), park.map.as_str());
  let (same, changed) = (kept("chute-height"), kept("chute-gap"));
  for (line, code) in [
    (&["--version"][..], 0),
    (&["help"], 0),
    (&["judge", "--help"], 0),
    // A finding is what somebody wants explained, and no failure.
    (&["explain", "chute.steep/A", folder, "--map", map], 0),
    (&["explain", "chute.steep", folder, "--map", map], 2),
    (&["replay", &same], 0),
    (&["replay", &changed], 1),
    (&["find", folder, "Chute"], 0),
    (&["jugde"], 2),
    (&["judge", "--jobs"], 2),
    // Wrong in front of the call for help.
    (&["judge", "--jobs", "--help"], 2),
    (&["completion", "tcsh"], 2),
    (&[], 2),
  ] {
    let said = lox(line);
    assert_eq!(said.code, code, "{line:?}: {}{}", said.out, said.err);
    // What went wrong never looks like a result.
    assert_eq!(said.out.is_empty(), code == 2, "{line:?}");
    assert_eq!(said.err.is_empty(), code != 2, "{line:?}");
  }
}

#[test]
fn the_envelope_comes_first_and_says_how_it_went() {
  let park = Park::steep("envelope", &[STEEP]);
  let said = park.judge(&["--json"], &[]);
  assert!(said.out.starts_with(r#"{"cli":{"command":"judge","version":""#) && said.out.ends_with("}\n"));
  assert_eq!((said.out.lines().count(), said.err.as_str()), (1, ""));
  let mut result = said.json();
  let next = result["cli"]["next"].take();
  let next = next.as_str().unwrap();
  assert!(
    next.starts_with("lox explain chute.steep/A ") && next.contains(" --map "),
    "{next}"
  );
  let version = env!("CARGO_PKG_VERSION");
  assert_eq!(
    result["cli"],
    json!({"command":"judge","version":version,"ok":false,"exit":4,"problems":[],"next":null,"status":"findings"})
  );
  let finding = &result["findings"][0];
  assert_eq!(
    (&finding["key"], &finding["measured"]),
    (&json!("chute.steep/A"), &json!(898))
  );
  assert_eq!(finding["limit"]["value"], 700);
}

#[test]
fn explain_gives_the_numbers_behind_a_finding() {
  let park = Park::steep("explain", &[STEEP]);
  let line = ["explain", "chute.steep/A", &park.folder, "--map", &park.map];
  let result = lox(&[&["--json"], &line[..]].concat()).json();
  assert_eq!(
    (&result["cli"]["exit"], &result["status"]),
    (&json!(0), &json!("finding"))
  );
  let answer = &result["occurrences"][0];
  assert_eq!(answer["readings"][0]["measured"], 898);
  // 700 - 898
  assert_eq!(answer["changes"][0]["delta"], -198);
  let said = lox(&line);
  assert!(said.out.starts_with("Finding   chute.steep/A\n"), "{}", said.out);
  assert!(
    said.out.contains("  A · Requires at most 700. 898 fails.\n"),
    "{}",
    said.out
  );
}

#[test]
fn a_refusal_names_the_file_and_what_to_do() {
  let folder = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("contract-refusal");
  fs::create_dir_all(&folder).unwrap();
  fs::write(folder.join("schema.toml"), "[park]\n").unwrap();
  let folder = folder.to_str().unwrap();
  let schema = format!("{folder}/schema.toml");
  let help = |name: &str| format!("lox help {name}");
  for (line, file, at, action, next) in [
    (
      &["replay", "nothing.lox"][..],
      json!("nothing.lox"),
      Value::Null,
      help("replay"),
      help("replay"),
    ),
    (
      &["layout", folder],
      json!(schema),
      json!(1),
      help("layout"),
      help("layout"),
    ),
    (
      &["judge", "nowhere"],
      Value::Null,
      Value::Null,
      "Run lox init in an empty folder or give the project folder.".to_owned(),
      help("judge"),
    ),
    (
      &["jugde"],
      Value::Null,
      Value::Null,
      "lox help".to_owned(),
      "lox help".to_owned(),
    ),
  ] {
    let said = lox(&[&["--json"], line].concat());
    // A person reads it on stderr, and first.
    assert_eq!((said.code, said.order.as_str()), (2, "eo"), "{line:?}");
    let message = said.err.strip_prefix("lox: ").and_then(|text| text.strip_suffix('\n'));
    let version = env!("CARGO_PKG_VERSION");
    assert_eq!(
      said.json(),
      json!({"cli":{"command":line[0],"version":version,"ok":false,"exit":2,"problems":[
        {"message":message.unwrap(),"file":file,"line":at,"rule":null,"action":action}],"next":next}})
    );
  }
  assert_eq!(
    lox(&["--json", "jugde"]).err,
    "lox: Unknown command jugde. Did you mean judge?\n"
  );
}

#[test]
fn help_says_which_format_the_call_got() {
  let plain = lox(&["judge", "--help"]);
  assert!(plain.out.starts_with("Run compiled rules on a map\n"), "{}", plain.out);
  // Options of the envelope, which 0.1.0 did not know.
  assert!(!plain.out.contains("--limit"));
  let text = lox(&["--text", "judge", "--help"]);
  assert!(
    text
      .out
      .starts_with("Output: text (--text)\nRun compiled rules on a map\n"),
    "{}",
    text.out
  );
  assert!(text.out.contains("--limit"));
  assert_eq!(text.out, lox(&["--text", "help", "judge"]).out);
  let result = call(&["help", "judge"], false, HARNESS).json();
  assert_eq!(
    (&result["cli"]["command"], &result["output"]),
    (&json!("judge"), &json!("Output: json (CLAUDECODE=1)"))
  );
  assert_eq!(result["help"], text.out.split_once('\n').unwrap().1.trim_end());
  // Without any word a person gets the help, and a script the usage.
  let person = call(&[], true, &[]);
  assert_eq!((person.code, person.err.as_str()), (0, ""));
  assert!(person.out.starts_with("Output: text (terminal)\n"), "{}", person.out);
}

#[test]
fn a_page_cuts_each_list_and_says_how_to_go_on() {
  let chutes = many(12);
  let park = Park::steep("pages", &chutes.iter().map(String::as_str).collect::<Vec<_>>());
  let first = park.judge(&[], &["--limit", "2"]);
  assert_eq!(first.code, 4);
  let first = first.json();
  assert_eq!(keys(&first["findings"]), ["chute.steep/C00", "chute.steep/C01"]);
  let page = &first["cli"]["page"];
  assert_eq!(page["totals"]["findings"], 12);
  assert_eq!(
    (&page["more"], &page["full"]),
    (&json!("--limit 2 --offset 2"), &json!("--json --full"))
  );
  let last = park.judge(&[], &["--limit", "5", "--offset", "10"]).json();
  assert_eq!(keys(&last["findings"]), ["chute.steep/C10", "chute.steep/C11"]);
  assert_eq!(last["cli"]["page"].get("more"), None);
  let count = |said: Said| said.json()["findings"].as_array().unwrap().len();
  assert_eq!(count(park.judge(&[], &["--limit", "1"])), 1);
  // A harness that asked for nothing gets ten, and whoever asks gets all.
  assert_eq!(count(park.judge_in(&[], &[], false, HARNESS)), 10);
  assert_eq!(count(park.judge_in(&["--json"], &[], false, HARNESS)), 12);
  assert_eq!(count(park.judge_in(&[], &["--full"], false, HARNESS)), 12);
  for (before, after, why) in [
    (
      &[][..],
      &["--limit", "0"][..],
      "Use a positive --limit and a nonnegative --offset.",
    ),
    (
      &[],
      &["--full", "--offset", "1"],
      "Omit --offset to request the full result.",
    ),
    (&["--text"], &["--limit", "2"], "Use --json for paging."),
  ] {
    let said = park.judge(before, after);
    assert_eq!((said.code, said.err), (2, format!("lox: {why}\n")));
  }
}

#[test]
fn flags_then_settings_then_the_terminal_choose_the_format() {
  let park = Park::steep("format", &[STEEP]);
  let text = [("CLAUDECODE", "1"), ("LOX_OUTPUT", "text")];
  let form = |said: Said| {
    assert_eq!(said.code, 4);
    match said.out.as_bytes() {
      [b'{', b'"', ..] => "envelope",
      // The report alone, as 0.1.0 wrote it.
      [b'{', b'\n', ..] => "report",
      _ => "lines",
    }
  };
  for (before, after, is_terminal, env, expected) in [
    (&[][..], &[][..], false, &[][..], "lines"),
    (&[], &["--json"], false, &[], "report"),
    (&["--json"], &[], false, &[], "envelope"),
    (&[], &[], false, HARNESS, "envelope"),
    (&[], &[], true, HARNESS, "lines"),
    (&["--json"], &[], true, &text, "envelope"),
    (&["--text"], &[], false, HARNESS, "lines"),
    (&[], &[], false, &text, "lines"),
    (&[], &[], true, &[("LOX_OUTPUT", "json")], "envelope"),
  ] {
    let said = park.judge_in(before, after, is_terminal, env);
    assert_eq!(form(said), expected, "{before:?} {after:?} {is_terminal} {env:?}");
  }
}

#[test]
fn rules_in_python_need_the_python_lox() {
  for env in [&[][..], &[("LOX_PYTHON", "off")]] {
    let said = call(&["check", "."], false, env);
    assert_eq!((said.code, said.out.as_str()), (2, ""));
    assert!(
      said
        .err
        .starts_with("lox: check needs the Python lox. Install lox on PATH"),
      "{}",
      said.err
    );
  }
  // Whatever lox started must not start it again. Any file will do.
  let file = concat!(env!("CARGO_MANIFEST_DIR"), "/Cargo.toml");
  let said = call(
    &["check", "."],
    false,
    &[("LOX_PYTHON", file), ("LOX_HANDED_OVER", "1")],
  );
  assert_eq!(
    (said.code, said.err),
    (
      2,
      format!("lox: {file} starts lox-rs again, so it is not the Python lox.\n")
    )
  );
}

#[test]
fn a_reader_who_left_gets_no_message() {
  let park = Park::steep("closed", &[STEEP]);
  for (words, explains) in [
    (&["--version"][..], true),
    (&["--json", "judge", &park.folder, "--map", &park.map], true),
    (&["judge", &park.folder, "--map", &park.map], true),
    // Tab never disturbs the line that somebody types.
    (&["__complete", "1", "ju"], false),
  ] {
    for (kind, message) in [
      (ErrorKind::BrokenPipe, ""),
      (ErrorKind::StorageFull, "lox: no storage space\n"),
    ] {
      let mut err = Vec::new();
      let code = run(Outside {
        words: words.iter().map(OsString::from).collect(),
        env: &|_| None,
        is_terminal: false,
        stdout: &mut Broken(kind),
        stderr: &mut err,
      });
      let message = if explains { message } else { "" };
      assert_eq!(
        (code, err.as_slice()),
        (u8::from(explains), message.as_bytes()),
        "{words:?} {kind}"
      );
    }
  }
}

#[cfg(unix)]
#[test]
fn a_word_that_is_no_text_is_refused() {
  let (mut out, mut err) = (Vec::new(), Vec::new());
  let word = std::os::unix::ffi::OsStringExt::from_vec(b"a\xff".to_vec());
  let code = run(Outside {
    words: vec!["judge".into(), word],
    env: &|_| None,
    is_terminal: false,
    stdout: &mut out,
    stderr: &mut err,
  });
  assert_eq!((code, out.len()), (2, 0));
  assert_eq!(String::from_utf8(err).unwrap(), "lox: a\u{fffd} is not UTF-8.\n");
}
