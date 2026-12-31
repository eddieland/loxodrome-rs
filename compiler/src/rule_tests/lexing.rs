//! Which letters and numbers a file is made of.

use super::{KINDS, compiles, gives, made_of, made_with, refused, refused_below, written};

#[test]
fn a_number_is_written_as_python_reads_it() {
  gives(&[
    ("1_000", "1000"),
    ("0", "0"),
    ("1e3 == 1000.0", "true"),
    ("1.5e-1 == 0.15", "true"),
    ("1_0.2_5 == 10.25", "true"),
    ("9223372036854775807", "9223372036854775807"),
  ]);
  for number in ["007", "1__0", "1_", "1_.0"] {
    refused(&[(&format!("a = {number}"), "Python does not read this as a number")]);
  }
  refused(&[
    ("a = .5", "write a 0 before the point"),
    ("a = 9223372036854775808", "this is no number that fits into 64 bits"),
  ]);
}

#[test]
fn a_text_ends_on_its_line_and_has_few_signs() {
  gives(&[
    ("\"slow down\" == 'slow down'", "true"),
    ("\"a\\\"b\" == 'a\"b'", "true"),
    ("post.words == \"a\\\\\"", "false"),
  ]);
  refused(&[
    ("a = \"b", "this text does not end on its line"),
    ("a = f\"b\"", "a compiled rule has no text with `f` before it"),
    ("a = \"\\x41\"", "a compiled rule knows only"),
    ("a = \"\"\"b", "this text never ends"),
  ]);
}

#[test]
fn a_line_belongs_to_the_block_that_it_is_indented_like() {
  refused(&[
    ("if post.is_wet:\n\ta = 1", "indent with spaces, not with tabs"),
    (
      "if post.is_wet:\n        a = 1\n    b = 1",
      "this line is indented differently from the lines above",
    ),
    ("a = 1\n  b = 2", "indent"),
    ("if post.is_wet:\na = 1", "indent"),
  ]);
  // Inside brackets the lines are free, and a comment is no line.
  compiles(
    "",
    "a = [\n1,\n      2,\n  ]\n# nothing\n      # nothing\nb = (1 +\n2)\nc = 1 + \\\n   2",
  );
}

#[test]
fn a_sign_that_python_has_not_is_named() {
  refused(&[
    ("a = 1 $ 2", "`$` means nothing here"),
    ("a = 1 ? 2", "`?` means nothing here"),
    ("größe = 1", "write names with the letters a to z"),
    ("a = 1 +", "a value is missing"),
    (
      "a = (1\nb = 2",
      "`,` is missing: between values, or `)` after the last one",
    ),
    ("a = 1)", ")"),
  ]);
}

#[test]
fn an_editor_and_python_agree_on_the_lines_of_a_file() {
  for (sign, words) in [("\u{c}", "means nothing here"), ("\r", "a line ends here for Python")] {
    let (_, text) = made_of(&format!("a = 1{sign}b = 2\n")).unwrap_err();
    assert!(text.contains(words), "{sign:?}: {text}");
  }
  let (line, text) = made_of("# one\n# -*- coding: latin-1 -*-\n").unwrap_err();
  assert_eq!((line, text.contains("write the file in UTF-8")), (1, true), "{text}");
  // The third line says nothing about the letters.
  let (_, text) = made_of("# one\n# two\n# coding: latin-1\n").unwrap_err();
  assert!(text.contains("a rule file needs a function"), "{text}");
}

#[test]
fn a_file_may_be_so_long() {
  let filled = |bytes: usize| made_of(&"#".repeat(bytes)).unwrap_err().1;
  assert!(filled(100_000).contains("a rule file needs a function"));
  assert_eq!(filled(100_001), "this file is too long for a rule");
}

#[test]
fn a_mistake_in_a_function_is_told_in_its_line() {
  refused_below(
    "def one() -> int:\n    a = 1\n    b = .5  # here\n    return a\n",
    &[("", "write a 0 before the point")],
  );
}

#[test]
fn a_mistake_covers_the_word_that_is_wrong() {
  for (line, column, length) in [("a = postt", 9, 5), ("a = 1 + postt.x", 13, 5)] {
    let source = written("", line);
    let at = made_with(&[("rules.some", &source), ("kinds", KINDS)]).unwrap_err().at;
    assert_eq!((at.column, at.length), (column, length), "{line}");
  }
}
