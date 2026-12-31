//! What a kept run looks like. An older version wrote the files in `tests`, and
//! a newer one has to read what this one writes.

use serde_json::{Value, json};

use super::*;

const LAYOUT: &str = include_str!("../../../tests/contract/layout.json");
const NAMES: [&str; 6] = ["schema", "map", "profile", "budgets", "settings", "report"];

/// The first line of a run with these sizes, written by hand.
fn line(sizes: &[usize]) -> String {
  let part = |(at, bytes): (usize, &usize)| {
    let name = NAMES
      .get(at)
      .map_or_else(|| format!("module-{}", at - 6), |name| (*name).to_owned());
    json!({"name": name, "bytes": bytes, "digest": "cbf29ce484222325"})
  };
  let parts: Vec<_> = sizes.iter().enumerate().map(part).collect();
  json!({"format": 1, "engine": "0.1.0", "parts": parts}).to_string()
}

#[test]
fn a_part_has_its_place_and_its_limit() {
  let mib = 1 << 20;
  let limits = [4 * mib, 256 * mib, mib, mib, 4 * mib, 256 * mib, 4 * mib];
  assert_eq!(length(&line(&[1, 2, 3, 4, 5, 6, 7])), Ok(28));
  for (at, limit) in limits.into_iter().enumerate() {
    let mut sizes = [0; 7];
    sizes[at] = limit;
    assert_eq!(length(&line(&sizes)), Ok(limit), "{at}");
    sizes[at] += 1;
    assert!(length(&line(&sizes)).is_err(), "{at}");
  }
  // All together have less than the sum of these.
  assert!(length(&line(&limits)).is_err());
  let mut sizes = vec![0; 6 + 512];
  assert_eq!(length(&line(&sizes)), Ok(0));
  sizes.push(0);
  assert!(length(&line(&sizes)).is_err());
  assert!(length(&line(&sizes[..5])).is_err());
}

#[test]
fn a_first_line_that_is_not_on_the_page_is_refused() {
  let said = |change: fn(&mut Value)| {
    let mut said: Value = serde_json::from_str(&line(&[0; 6])).unwrap();
    change(&mut said);
    length(&said.to_string())
  };
  assert_eq!(said(|_| ()), Ok(0));
  assert!(said(|said| said["format"] = json!(2)).is_err());
  assert!(said(|said| said["colour"] = json!("red")).is_err());
  assert!(said(|said| said["parts"][0]["path"] = json!("/etc")).is_err());
  assert!(said(|said| said["engine"] = json!("")).is_err());
  assert!(said(|said| said["parts"].as_array_mut().unwrap().swap(0, 1)).is_err());
  let long = line(&[0; 6]) + &" ".repeat(64 * 1024);
  assert!(length(&long[..64 * 1024]).is_ok());
  assert!(length(&long[..=64 * 1024]).is_err());
}

#[test]
fn a_run_is_written_as_it_is_read() {
  let rows = r#"{"crs": "OGC:CRS84", "post": [{"id": "P", "geometry": [0, 0]}], "swing": []}"#;
  let empty = String::new;
  let run = Run::capture(LAYOUT.into(), Some(rows), empty(), empty(), true, vec![]).unwrap();
  let (line, body) = run.pack().unwrap();
  assert!(!line.contains('\n'));
  let said: Value = serde_json::from_str(&line).unwrap();
  assert_eq!((&said["format"], &said["engine"]), (&json!(1), &json!(VERSION)));
  let mut rest = body.as_slice();
  let mut parts = Vec::new();
  for (part, name) in said["parts"].as_array().unwrap().iter().zip(NAMES) {
    let (bytes, more) = rest.split_at(part["bytes"].as_u64().unwrap() as usize);
    assert_eq!(
      *part,
      json!({"name": name, "bytes": bytes.len(), "digest": digest(bytes)})
    );
    parts.push(serde_json::from_slice::<Value>(bytes).unwrap_or_default());
    rest = more;
  }
  assert!(rest.is_empty());
  assert_eq!(parts[1]["rows"]["post"], json!([{"id": "P", "geometry": [0, 0]}]));
  let map_digest = digest(rows.as_bytes());
  assert_eq!(
    parts[4],
    json!({"record_passes": true, "refused": false, "map_digest": map_digest, "modules": []})
  );
  assert_eq!(parts[5]["map_digest"], map_digest);
}

#[test]
fn one_changed_byte_is_seen() {
  let empty = String::new;
  let rows = r#"{"crs": "OGC:CRS84"}"#;
  let run = Run::capture(LAYOUT.into(), Some(rows), empty(), empty(), false, vec![]).unwrap();
  let (line, body) = run.pack().unwrap();
  assert!(Run::open(&line, &body).is_ok());
  for at in (0..body.len()).step_by(97).chain([body.len() - 1]) {
    let mut other = body.clone();
    other[at] ^= 1;
    assert!(Run::open(&line, &other).is_err(), "{at}");
  }
  assert!(Run::open(&line, &body[1..]).is_err());
  assert!(Run::open(&line, &[body, vec![0]].concat()).is_err());
}

#[test]
fn an_exit_code_says_the_worst() {
  let empty = String::new;
  let mut run = Run::capture(LAYOUT.into(), Some("{"), empty(), empty(), false, vec![]).unwrap();
  assert_eq!(run.output(false).0, 3);
  for (stopped, findings, tried, wanted) in [
    (json!([]), json!([]), json!([]), 0),
    (json!([]), json!([]), json!([{}]), 0),
    (json!([]), json!([{}]), json!([]), 4),
    (json!([{}]), json!([{}]), json!([]), 1),
  ] {
    run.report = json!({"stopped": stopped, "findings": findings, "tried": {"findings": tried, "stopped": tried}});
    assert_eq!(run.output(false).0, wanted);
  }
}

#[cfg(feature = "replay")]
#[test]
fn a_run_that_an_older_version_kept_gives_the_same_answer() {
  let replayed = |name: &str| {
    let file = format!("{}/../tests/{name}-0.1.0.lox", env!("CARGO_MANIFEST_DIR"));
    replay_file(&file).unwrap()
  };
  for name in ["chute-height", "chute-join", "post-strip"] {
    let (same, text) = replayed(name);
    assert!(same, "{name}: {text}");
  }
  // Its example expects a gap where `2000.0` was no whole number yet.
  let (same, text) = replayed("chute-gap");
  assert!(!same && text.contains("Whole decimal heights are now valid"), "{text}");
}
