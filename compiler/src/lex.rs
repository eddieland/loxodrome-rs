//! Cuts a file into words, with the indentation as words of its own.

use crate::Problem;
use crate::ast::Span;

#[derive(Debug, Clone, PartialEq)]
pub enum Token {
  Name(String),
  Int(i64),
  Float(f64),
  Text(String),
  Sign(&'static str),
  Newline,
  Indent,
  Dedent,
  End,
  /// What a compiled rule cannot use. It matters only where it is used.
  Strange(Problem),
}

impl Token {
  /// For a message.
  pub fn shown(&self) -> String {
    match self {
      Self::Name(name) => format!("`{name}`"),
      Self::Int(value) => format!("`{value}`"),
      Self::Float(value) => format!("`{value}`"),
      Self::Text(_) => "a text".into(),
      Self::Sign(sign) => format!("`{sign}`"),
      Self::Newline => "the end of the line".into(),
      Self::Indent => "a deeper indentation".into(),
      Self::Dedent => "the end of the block".into(),
      Self::End => "the end of the file".into(),
      Self::Strange(problem) => problem.text.clone(),
    }
  }
}

/// Longer ones first.
const SIGNS: [&str; 36] = [
  "...", "//=", "**=", "%=", "->", "==", "!=", "<=", ">=", "//", "**", "+=", "-=", "*=", "/=", ":=", "(", ")", "[",
  "]", "{", "}", ",", ":", ".", "=", "<", ">", "+", "-", "*", "/", "%", "@", "&", "|",
];

/// # Errors
/// Returns the first thing that is no word of the language.
pub fn lex(source: &str, file: u32) -> Result<Vec<(Token, Span)>, Problem> {
  let text: Vec<char> = source.chars().collect();
  let mut words = Vec::new();
  let mut indents = vec![0_u32];
  let mut open = 0_i32;
  let (mut at, mut line, mut start) = (0, 1_u32, 0);
  let mut fresh = true;
  while at < text.len() {
    let place = |from: usize, length: usize, line: u32, start: usize| Span {
      line,
      column: (from - start) as u32 + 1,
      length: length as u32,
      original_line: 0,
      file,
    };
    if fresh && open == 0 {
      let mut width = 0;
      while at < text.len() && (text[at] == ' ' || text[at] == '\t') {
        if text[at] == '\t' {
          return Err(Problem::new(
            place(at, 1, line, start),
            "indent with spaces, not with tabs",
          ));
        }
        width += 1;
        at += 1;
      }
      // Lines without code do not count.
      if at < text.len() && text[at] != '\n' && text[at] != '#' && text[at] != '\r' {
        let span = place(at, 1, line, start);
        if width > indents[indents.len() - 1] {
          indents.push(width);
          words.push((Token::Indent, span));
        }
        while width < indents[indents.len() - 1] {
          indents.pop();
          words.push((Token::Dedent, span));
        }
        if width != indents[indents.len() - 1] {
          return Err(Problem::new(
            span,
            "this line is indented differently from the lines above",
          ));
        }
      }
      fresh = false;
      continue;
    }
    let letter = text[at];
    match letter {
      '\n' => {
        if open == 0 {
          if words
            .last()
            .is_some_and(|word| !matches!(word.0, Token::Newline | Token::Indent | Token::Dedent))
          {
            words.push((Token::Newline, place(at, 1, line, start)));
          }
          fresh = true;
        }
        at += 1;
        line += 1;
        start = at;
      }
      ' ' | '\r' | '\t' => at += 1,
      '\\' if text.get(at + 1) == Some(&'\n') => {
        at += 2;
        line += 1;
        start = at;
      }
      '#' => {
        while at < text.len() && text[at] != '\n' {
          at += 1;
        }
      }
      '"' | '\'' => {
        let from = place(at, 1, line, start);
        let long = text[at..].starts_with(&[letter; 3]);
        let quotes = if long { 3 } else { 1 };
        let first = at;
        at += quotes;
        let mut content = String::new();
        let mut strange = None;
        loop {
          match text.get(at) {
            None => return Err(Problem::new(from, "this text never ends")),
            Some('\n') if !long => return Err(Problem::new(from, "this text does not end on its line")),
            Some(_) if text[at..].starts_with(&vec![letter; quotes]) => break,
            Some('\\') => {
              let escaped = text.get(at + 1).copied();
              content.push(match escaped {
                Some('n') => '\n',
                Some('t') => '\t',
                Some(other @ ('\\' | '"' | '\'')) => other,
                Some('\n') => {
                  line += 1;
                  start = at + 2;
                  at += 2;
                  continue;
                }
                _ => {
                  let shown = "a compiled rule knows only \\n, \\t, \\\\ and \\\" in a text";
                  strange = Some(Problem::new(place(at, 2, line, start), shown));
                  ' '
                }
              });
              at += 2;
            }
            Some(&other) => {
              content.push(other);
              at += 1;
              if other == '\n' {
                line += 1;
                start = at;
              }
            }
          }
        }
        at += quotes;
        let length = if from.line == line {
          (at - first) as u32
        } else {
          quotes as u32
        };
        let word = strange.map_or(Token::Text(content), Token::Strange);
        words.push((word, Span { length, ..from }));
      }
      '.' if text.get(at + 1).is_some_and(char::is_ascii_digit) => {
        return Err(Problem::new(place(at, 1, line, start), "write a 0 before the point"));
      }
      '0'..='9' => {
        let from = at;
        let digits = |mut at: usize| {
          while at < text.len() && (text[at].is_ascii_digit() || text[at] == '_') {
            at += 1;
          }
          at
        };
        at = digits(at);
        let mut whole = true;
        if text.get(at) == Some(&'.') {
          whole = false;
          at = digits(at + 1);
        }
        if matches!(text.get(at), Some('e' | 'E')) {
          whole = false;
          at += 1;
          if matches!(text.get(at), Some('+' | '-')) {
            at += 1;
          }
          at = digits(at);
        }
        let span = place(from, at - from, line, start);
        // Python refuses these.
        let written: String = text[from..at].iter().collect();
        let zeros = whole
          && written.len() > 1
          && written.starts_with('0')
          && written.contains(|digit| digit != '0' && digit != '_');
        if zeros
          || written.contains("__")
          || written.ends_with('_')
          || written.contains("_.")
          || written.contains("._")
          || written.contains("_e")
          || written.contains("_E")
        {
          return Err(Problem::new(span, "Python does not read this as a number"));
        }
        let number: String = text[from..at].iter().filter(|&&digit| digit != '_').collect();
        let bad = || Problem::new(span, "this is no number that fits into 64 bits");
        words.push((
          if whole {
            Token::Int(number.parse().map_err(|_error| bad())?)
          } else {
            Token::Float(number.parse().map_err(|_error| bad())?)
          },
          span,
        ));
      }
      // Python takes some letters for others, such as a wide A for an A.
      _ if letter.is_alphabetic() && !letter.is_ascii() => {
        let shown = "write names with the letters a to z";
        return Err(Problem::new(place(at, 1, line, start), shown));
      }
      _ if letter.is_alphabetic() || letter == '_' => {
        let from = at;
        while at < text.len() && (text[at].is_ascii_alphanumeric() || text[at] == '_') {
          at += 1;
        }
        let name: String = text[from..at].iter().collect();
        if matches!(text.get(at), Some('"' | '\'')) {
          let shown = format!("a compiled rule has no text with `{name}` before it");
          let here = place(from, at - from, line, start);
          words.push((Token::Strange(Problem::new(here, shown)), here));
          continue;
        }
        words.push((Token::Name(name), place(from, at - from, line, start)));
      }
      _ => {
        let sign = SIGNS.iter().find(|sign| {
          let mut letters = sign.chars();
          (0..sign.len()).all(|next| text.get(at + next) == letters.next().as_ref())
        });
        let Some(sign) = sign else {
          return Err(Problem::new(
            place(at, 1, line, start),
            format!("`{letter}` means nothing here"),
          ));
        };
        match *sign {
          "(" | "[" | "{" => open += 1,
          ")" | "]" | "}" => open -= 1,
          _ => {}
        }
        words.push((Token::Sign(sign), place(at, sign.len(), line, start)));
        at += sign.len();
      }
    }
  }
  let end = Span {
    line,
    original_line: 0,
    column: 1,
    length: 1,
    file,
  };
  if words.last().is_some_and(|word| word.0 != Token::Newline) {
    words.push((Token::Newline, end));
  }
  indents[1..].iter().for_each(|_| words.push((Token::Dedent, end)));
  words.push((Token::End, end));
  Ok(words)
}
