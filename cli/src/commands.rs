//! The command line as clap sees it. Help and completion follow from it.

use clap::{Arg, ArgAction, Command, value_parser};

/// Every command of the Python `lox`, in the order of its help.
pub const NAMES: [&str; 20] = [
  "init",
  "describe",
  "find",
  "said",
  "check",
  "try",
  "watch",
  "fuzz",
  "profile",
  "judge",
  "explain",
  "report",
  "replay",
  "compile",
  "types",
  "layout",
  "json-schema",
  "schema-change",
  "upgrade",
  "completion",
];
const SHELLS: [&str; 3] = ["bash", "zsh", "fish"];

/// Whether this program has the command as well.
pub fn is_here(name: &str) -> bool {
  matches!(
    name,
    "judge" | "replay" | "layout" | "json-schema" | "describe" | "types" | "completion"
  )
}

fn flag(name: &'static str, help: &'static str) -> Arg {
  Arg::new(name).long(name).action(ArgAction::SetTrue).help(help)
}

fn option(name: &'static str, value: &'static str, help: &'static str) -> Arg {
  Arg::new(name).long(name).value_name(value).help(help)
}

fn number(name: &'static str, help: &'static str) -> Arg {
  option(name, "N", help)
    .value_parser(value_parser!(i64))
    .allow_negative_numbers(true)
}

fn folder(help: &'static str) -> Arg {
  Arg::new("folder").value_name("FOLDER").help(help)
}

/// `paging` adds the options of the envelope. Without it they are unknown, as
/// they were in lox 0.1.0.
pub fn root(paging: bool) -> Command {
  let mut judge = Command::new("judge")
    .about("Run compiled rules on a map")
    .arg(
      folder("Folder of compiled rules, with schema.toml and rules/ or as lox compile --out wrote it")
        .default_value("."),
    )
    .arg(option("map", "FILE", "JSON map (default: first in data/)"))
    .arg(option("profile", "FILE", "TOML overrides for this map"))
    .arg(option("keep", "FILE", "Keep the whole run for replay"))
    .arg(option("jobs", "N|auto", "Judge whole rules on N workers").default_value("1"))
    .arg(flag("packed", "Read a LOXROW1 map with --map"))
    .arg(option("spill", "DIR", "Batch JSON output on disk without --keep"))
    .arg(flag("record-skips", "Include explicit skips and their reasons"))
    .arg(flag("record-passes", "Include passing comparison keys"))
    .arg(flag("text", "Print the report for people").conflicts_with("json"))
    .arg(flag("json", "Print the full report as JSON"))
    .after_help(
      "Examples after lox compile . --out built\n  lox-rs judge built --map map.json\n  \
       lox-rs judge built --map map.json --keep run.lox\n\n\
       Exit 0 success, 2 usage or setup, 3 refused map, 1 stopped rule, 4 findings.\n\
       Trials do not set the exit code. Check gaps and missing tables even on 0.",
    );
  if paging {
    judge = judge
      .arg(number("limit", "JSON items per list").conflicts_with("full"))
      .arg(flag("full", "All JSON items"))
      .arg(number("offset", "Skip N items per list"));
  }
  let schema = |name: &'static str, about: &'static str| {
    let folder = folder("Folder with schema.toml").required(true);
    Command::new(name).about(about).arg(folder)
  };
  Command::new("lox-rs")
    .version(crate::VERSION)
    .about("Judge maps with compiled rules. Needs no Python.")
    .after_help(
      "Put --json or --text before the command to choose the output, or set LOX_OUTPUT.\n\
       The other commands of lox, such as check and try, need Python. Run lox for them.",
    )
    .infer_long_args(true)
    .disable_help_subcommand(true)
    .subcommand_required(true)
    .arg(flag(
      "json",
      "One JSON object with the result and the metadata of the call",
    ))
    .arg(flag("text", "Output for people"))
    .subcommand(judge)
    .subcommand(
      Command::new("replay")
        .about("Judge a kept run again and compare the answers")
        .arg(
          Arg::new("file")
            .value_name("FILE")
            .required(true)
            .help("Run saved by judge --keep"),
        )
        .arg(option("jobs", "N|auto", "Judge whole rules on N workers").default_value("1"))
        .arg(flag("packed", "").hide(true))
        .arg(option("spill", "DIR", "").hide(true))
        .after_help("Exit 0 same answers, 1 changed answers, 2 usage or setup."),
    )
    .subcommand(schema("layout", "Print the compiled schema as JSON"))
    .subcommand(
      schema(
        "json-schema",
        "Print JSON Schema 2020-12 to check maps in an editor (layout is for the engine)",
      )
      .after_help(
        "Only the loader checks repeated ids, link targets, extent, lines without\n\
         two distinct places, and quantities after conversion.",
      ),
    )
    .subcommand(schema("describe", "Print the schema as a page to read"))
    .subcommand(schema("types", "Print TypeScript types for the rows"))
    .subcommand(
      Command::new("completion")
        .about("Print a shell script without editing any files")
        .arg(
          Arg::new("shell")
            .value_name("SHELL")
            .required(true)
            .value_parser(SHELLS),
        )
        .after_help(
          "Load now in bash or zsh (after compinit): source <(lox-rs completion bash --text)\n\
           In fish: lox-rs completion fish --text | source",
        ),
    )
    .subcommand(
      Command::new("help")
        .about("Print the help of a command")
        .arg(Arg::new("command").value_name("COMMAND")),
    )
}

/// The script that makes a shell complete this command line.
pub fn completion(shell: &str) -> String {
  let shell = shell.parse::<clap_complete::Shell>().expect("clap checked the name");
  // clap_complete 4.6 spells a hyphen in two ways within one bash script, so
  // that no option of a command is found. Only the last word has to be right.
  let name = if shell == clap_complete::Shell::Bash {
    "loxrs"
  } else {
    "lox-rs"
  };
  let mut out = Vec::new();
  clap_complete::generate(shell, &mut root(true), name, &mut out);
  let script = String::from_utf8(out).expect("a script in UTF-8");
  script.replace(" loxrs\n", " lox-rs\n")
}

#[cfg(test)]
mod tests {
  #[test]
  fn clap_accepts_the_declaration() {
    super::root(false).debug_assert();
    super::root(true).debug_assert();
  }
}
