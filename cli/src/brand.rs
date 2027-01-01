//! The title mark, tab icon and palette of the offline pages, from the files of
//! the Python package.

use sha2::{Digest, Sha256};

const ICON: &str = include_str!("../../loxodrome/src/loxodrome/rules/icon.svg");
const PALETTE: &str = include_str!("../../loxodrome/src/loxodrome/rules/palette.css");

pub fn title_mark() -> String {
  ICON.trim().replace(
    r#"xmlns="http://www.w3.org/2000/svg""#,
    r#"class="title-mark" aria-hidden="true""#,
  )
}

/// Tabs can have a different ground from the page, even after a theme switch.
pub fn favicon() -> String {
  let tab = ICON
    .trim()
    .replace(r#"viewBox="0 0 100 100""#, r#"viewBox="-6 -6 112 112""#)
    .replace(
      "</title>",
      r##"</title><rect x="-6" y="-6" width="112" height="112" rx="12" fill="#f7f1e6"/>"##,
    );
  format!(
    r#"<link rel="icon" href="data:image/svg+xml;base64,{}">"#,
    base64(tab.as_bytes())
  )
}

/// The explanation follows the system. The report also has its own switch.
pub fn palette(automatic: bool) -> String {
  if !automatic {
    return PALETTE.to_owned();
  }
  let (light, dark) = PALETTE
    .split_once(r#":root[data-theme="dark"]"#)
    .expect("a dark palette");
  format!("{light}@media screen and (prefers-color-scheme:dark){{:root{dark}}}")
}

/// The digest by which a content security policy knows a script or a style.
pub fn sha256(text: &str) -> String {
  format!("sha256-{}", base64(&Sha256::digest(text)))
}

pub fn base64(bytes: &[u8]) -> String {
  const LETTERS: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
  for group in bytes.chunks(3) {
    let at = |n: usize| u32::from(group.get(n).copied().unwrap_or_default());
    let bits = at(0) << 16 | at(1) << 8 | at(2);
    for n in 0..4 {
      out.push(if n > group.len() {
        '='
      } else {
        char::from(LETTERS[(bits >> (18 - 6 * n)) as usize & 63])
      });
    }
  }
  out
}

#[cfg(test)]
mod tests {
  use super::{base64, sha256};

  #[test]
  fn known_texts() {
    let all = ["", "f", "fo", "foo", "foob"].map(|text| base64(text.as_bytes()));
    assert_eq!(all, ["", "Zg==", "Zm8=", "Zm9v", "Zm9vYg=="]);
    assert_eq!(sha256(""), "sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=");
  }
}
