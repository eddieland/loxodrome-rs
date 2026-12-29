//! Extract a final comment block without interpreting TOML or executing a rule.

use std::path::Path;

/// Return the byte offset of the opening marker and the settings text,
/// padded so TOML locations still refer to physical lines in the source.
///
/// # Errors
/// Reject ambiguous ownership and incomplete or repeated blocks.
pub fn inside(file: &str, source: &str) -> Result<Option<(usize, String)>, String> {
  let path = Path::new(file);
  let (open, close, prefix) = match path.extension().and_then(|s| s.to_str()) {
    Some("py") => ("# /// lox", "# ///", "#"),
    Some("rs" | "ts") => ("// region lox", "// endregion", "//"),
    _ => return Ok(None),
  };
  let mut lines = source.split_inclusive('\n').enumerate();
  let mut offset = 0;
  while let Some((start, line)) = lines.next() {
    if line.trim_end() != open {
      offset += line.len();
      continue;
    }
    let at = format!("{file}:{}", start + 1);
    let beside = path.with_extension("toml");
    if beside.is_file() {
      return Err(format!("{at} and {} both give settings. Keep one.", beside.display()));
    }
    let mut text = "\n".repeat(start + 1);
    let mut closed = false;
    for (n, line) in lines {
      let line = line.strip_suffix('\n').unwrap_or(line);
      let line = line.strip_suffix('\r').unwrap_or(line);
      if line.trim_end() == open {
        return Err(format!("{at} and {file}:{} both give settings. Keep one.", n + 1));
      }
      if closed {
        if !line.trim().is_empty() {
          return Err(format!("{at}: put the settings last"));
        }
      } else if line.trim_end() == close {
        closed = true;
      } else {
        let body = line.strip_prefix(prefix).ok_or_else(|| {
          format!(
            "{file}:{}: prefix each settings line with {prefix} and end with {close}",
            n + 1
          )
        })?;
        text.push_str(body.strip_prefix(' ').unwrap_or(body));
        text.push('\n');
      }
    }
    if !closed {
      return Err(format!("{at}: end the settings with {close}"));
    }
    return Ok(Some((offset, text)));
  }
  Ok(None)
}

#[cfg(test)]
mod tests {
  use super::inside;

  #[test]
  fn preserve_source_lines_and_toml_comments() {
    let text = "//! Rule\r\n// region lox\r\n// count = 2 # old\r\n// endregion";
    for path in ["sample.rs", "sample.ts"] {
      assert_eq!(
        inside(path, text).unwrap(),
        Some((10, "\n\ncount = 2 # old\n".to_owned()))
      );
    }
    assert!(inside("sample.py", "# /// lox\n# count = 2").is_err());
    assert!(inside("sample.py", "# /// lox\n# ///\npass").is_err());
  }
}
