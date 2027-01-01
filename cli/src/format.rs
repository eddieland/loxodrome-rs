//! Which of the output formats a call gets, and why. `docs/command.md` has the
//! order, and `loxodrome.console` the same decision in Python.

/// Commands whose own `--json`, after the name, is older than the envelope.
const LOCAL_JSON: [&str; 8] = [
  "schema-change",
  "try",
  "judge",
  "watch",
  "explain",
  "profile",
  "find",
  "fuzz",
];
/// Streams that a shell often writes to a file or sources.
const FILE_OUTPUT: [&str; 8] = [
  "completion",
  "describe",
  "json-schema",
  "layout",
  "said",
  "schema-change",
  "types",
  "upgrade",
];
const LOCAL: &str = "local --json";

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Mode {
  /// As lox 0.1.0 wrote it.
  Plain,
  Text,
  Json,
}

#[derive(Debug)]
pub struct Format {
  pub mode: Mode,
  pub reason: String,
}

impl Format {
  pub fn choose(args: &[String], terminal: bool, env: impl Fn(&str) -> Option<String>) -> Self {
    let new = |mode, reason: &str| Self {
      mode,
      reason: reason.to_owned(),
    };
    let flags: Vec<_> = args
      .iter()
      .map(String::as_str)
      .take_while(|word| *word != "--")
      .collect();
    if flags.is_empty() && !terminal {
      return new(Mode::Plain, "default");
    }
    let first = flags.first().copied().unwrap_or_default();
    let formats: Vec<_> = flags
      .iter()
      .filter(|word| matches!(**word, "--text" | "--json"))
      .collect();
    let paging = flags.iter().any(|word| {
      let name = word.split_once('=').map_or(*word, |(name, _)| name);
      matches!(name, "--limit" | "--offset" | "--full")
    });
    let named = |word: &str| match word {
      "text" => Some(Mode::Text),
      "json" => Some(Mode::Json),
      _ => None,
    };
    if let Some(last) = formats.last() {
      if LOCAL_JSON.contains(&first) && !paging && !formats.contains(&&"--text") {
        return new(Mode::Plain, LOCAL);
      }
      return new(named(&last[2..]).expect("one of the two"), last);
    }
    if paging {
      return new(Mode::Json, "paging");
    }
    if let Some(setting) = env("LOX_OUTPUT")
      && let Some(mode) = named(&setting)
    {
      return new(mode, &format!("LOX_OUTPUT={setting}"));
    }
    if terminal {
      return new(Mode::Plain, "terminal");
    }
    if FILE_OUTPUT.contains(&first) || (first == "judge" && flags.contains(&"--record-passes")) {
      return new(Mode::Plain, "file output");
    }
    for key in ["OPENCODE", "CLAUDECODE", "GEMINI_CLI"] {
      if env(key).as_deref() == Some("1") {
        return new(Mode::Json, &format!("{key}=1"));
      }
    }
    if env("CODEX_THREAD_ID").is_some_and(|id| !id.is_empty()) {
      return new(Mode::Json, "CODEX_THREAD_ID");
    }
    new(Mode::Plain, "default")
  }

  /// `--json` after the name of a command that always had one.
  pub fn is_local(&self) -> bool {
    self.reason == LOCAL
  }

  /// Nobody asked for JSON, so a long list is cut.
  pub fn is_automatic(&self) -> bool {
    self.mode == Mode::Json && !matches!(self.reason.as_str(), "--json" | "LOX_OUTPUT=json")
  }

  /// The arguments without the two flags, which can stand anywhere before `--`.
  /// A command with its own `--json` still sees it, and can refuse it beside a
  /// short form of `--text`.
  pub fn strip(&self, args: Vec<String>) -> Vec<String> {
    if self.mode == Mode::Plain {
      return args;
    }
    let mut open = true;
    let mut keep = |word: &String| {
      open &= word != "--";
      !(open && (word == "--json" || word == "--text"))
    };
    args.into_iter().filter(|word| keep(word)).collect()
  }
}

#[cfg(test)]
mod tests {
  use super::{Format, Mode};

  fn choose(line: &str, terminal: bool, env: &[(&str, &str)]) -> (Mode, String) {
    let args: Vec<_> = line.split_whitespace().map(str::to_owned).collect();
    let env = |name: &str| env.iter().find(|one| one.0 == name).map(|one| one.1.to_owned());
    let format = Format::choose(&args, terminal, env);
    (format.mode, format.reason)
  }

  #[test]
  fn the_order_of_the_signals() {
    let agent = [("CLAUDECODE", "1")];
    let both = [("CLAUDECODE", "1"), ("LOX_OUTPUT", "text")];
    for (line, terminal, env, mode, reason) in [
      ("", false, &agent[..], Mode::Plain, "default"),
      ("judge . --json", false, &agent, Mode::Plain, "local --json"),
      ("judge . --json --text", false, &[], Mode::Text, "--text"),
      ("--json judge .", false, &[], Mode::Json, "--json"),
      ("judge . --json --limit 3", false, &[], Mode::Json, "--json"),
      ("judge . --limit=3", true, &both, Mode::Json, "paging"),
      ("judge .", false, &both, Mode::Text, "LOX_OUTPUT=text"),
      ("judge .", true, &agent, Mode::Plain, "terminal"),
      ("judge .", false, &agent, Mode::Json, "CLAUDECODE=1"),
      ("judge . --record-passes", false, &agent, Mode::Plain, "file output"),
      ("layout .", false, &agent, Mode::Plain, "file output"),
      (
        "replay a.lox",
        false,
        &[("CODEX_THREAD_ID", "")],
        Mode::Plain,
        "default",
      ),
      ("replay a.lox -- --json", false, &[], Mode::Plain, "default"),
    ] {
      assert_eq!(choose(line, terminal, env), (mode, reason.to_owned()), "{line}");
    }
  }
}
