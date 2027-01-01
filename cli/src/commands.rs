//! The command line as clap sees it. Help and completion follow from it.

use clap::{Arg, ArgAction, ArgGroup, Command, value_parser};

/// Every command of the Python `lox`, in the order of its help.
pub const NAMES: [&str; 21] = [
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
  "shadow",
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
/// Commands with `--limit`, `--full` and `--offset`.
pub const PAGED: [&str; 4] = ["judge", "explain", "schema-change", "find"];
const SHELLS: [&str; 3] = ["bash", "zsh", "fish"];

/// Whether this program has the command as well.
pub fn is_here(name: &str) -> bool {
  matches!(
    name,
    "find"
      | "judge"
      | "explain"
      | "report"
      | "schema-change"
      | "replay"
      | "layout"
      | "json-schema"
      | "describe"
      | "types"
      | "completion"
  )
}

fn flag(name: &'static str, help: &'static str) -> Arg {
  Arg::new(name).long(name).action(ArgAction::SetTrue).help(help)
}

fn option(name: &'static str, value: &'static str, help: &'static str) -> Arg {
  Arg::new(name).long(name).value_name(value).help(help)
}

fn number(name: &'static str, help: &'static str) -> Arg {
  option(name, "N", help).value_parser(value_parser!(i64))
}

/// Known so that `--ma` is as ambiguous as in `lox`. The Makefile builds
/// sources with it, and here is nothing to build.
fn make() -> Arg {
  flag("make", "").hide(true)
}

fn folder(help: &'static str) -> Arg {
  Arg::new("folder").value_name("FOLDER").help(help)
}

/// `paging` adds the options of the envelope. Without it they are unknown, as
/// they were in lox 0.1.0.
pub fn root(paging: bool) -> Command {
  let judge = Command::new("judge")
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
    .arg(flag("text", "Print the report for people"))
    .arg(flag("json", "Print the full report as JSON"))
    .group(ArgGroup::new("form").args(["text", "json"]))
    .arg(make())
    .after_help(
      "Examples after lox compile . --out built\n  lox-rs judge built --map map.json\n  \
       lox-rs judge built --map map.json --keep run.lox\n\n\
       Exit 0 success, 2 usage or setup, 3 refused map, 1 stopped rule, 4 findings.\n\
       Trials do not set the exit code. Check gaps and missing tables even on 0.",
    );
  let paged = |command: Command| {
    if !paging {
      return command;
    }
    command
      .arg(number("limit", "JSON items per list"))
      .arg(flag("full", "All JSON items"))
      .group(ArgGroup::new("page").args(["limit", "full"]))
      .arg(number("offset", "Skip N items per list"))
  };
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
    .disable_help_subcommand(true)
    .disable_version_flag(true)
    .subcommand_required(true)
    .arg(flag(
      "json",
      "One JSON object with the result and the metadata of the call",
    ))
    .arg(flag("text", "Output for people"))
    .subcommand(paged(judge))
    .subcommand(paged(explain()))
    .subcommand(report())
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
    .subcommand(paged(schema_change()))
    .subcommand(paged(find()))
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
    // A misspelled option of find could read as a term, so it takes no short
    // forms, as in Python.
    .mut_subcommands(|one| {
      let short = one.get_name() != "find";
      // As in argparse the last value of an option holds, and -1 is a value.
      let mut one = one.infer_long_args(short).args_override_self(true);
      // The envelope gives every command the two formats. The words are taken
      // off the line before, but short forms can be ambiguous with them.
      for name in ["json", "text"] {
        if paging && one.get_arguments().all(|arg| arg.get_id() != name) {
          one = one.arg(flag(name, "").hide(true));
        }
      }
      one.mut_args(|arg| {
        let takes = arg.get_action().takes_values();
        arg.allow_negative_numbers(takes)
      })
    })
}

fn explain() -> Command {
  Command::new("explain")
    .about("Trace one comparison key")
    .arg(
      Arg::new("key")
        .value_name("KEY")
        .required(true)
        .help("Exact comparison key, including escapes and any station"),
    )
    .arg(
      Arg::new("folder")
        .value_name("FOLDER|RUN.lox")
        .default_value(".")
        .help("Folder of compiled rules or a kept run"),
    )
    .arg(option("map", "FILE", "JSON map (default: first in data/)"))
    .arg(option("profile", "FILE", "TOML overrides for this map"))
    .arg(option("rule", "FILE", "Choose one compiled .wasm rule"))
    .arg(option("report", "FILE", "Compare the rule build with a JSON report"))
    .arg(option("html", "FILE", "Write a self-contained page"))
    .arg(flag("json", "Print the evidence for this key as JSON"))
    .arg(make())
    .after_help(
      "Examples\n  lox-rs explain bin.fill/B built --map map.json\n  lox-rs explain bin.fill/B run.lox --html key.html\n\n\
       Exit 0 success, 2 usage or setup, 3 refused map, 1 stopped rule.",
    )
}

fn report() -> Command {
  let publishing = crate::report::PUBLISHING.map(|name| {
    let action = if matches!(name, "allow-http" | "dry-run") {
      ArgAction::Count
    } else {
      ArgAction::Set
    };
    Arg::new(name).long(name).action(action).hide(true)
  });
  Command::new("report")
    .about("Judge a map and write one offline HTML file")
    .arg(
      Arg::new("folder")
        .value_name("FOLDER|RUN.lox")
        .default_value(".")
        .help("Folder of compiled rules or a kept run"),
    )
    .arg(option(
      "map",
      "FILE",
      "JSON map (with --report defaults to adjacent map.json)",
    ))
    .arg(option("profile", "FILE", "TOML overrides for this map"))
    .arg(option("out", "FILE", "File to write").default_value("report.html"))
    .arg(option("report", "FILE", "Verify a saved judge JSON run"))
    .arg(option("time", "TIME", "Run time to print verbatim (default: omit)"))
    .arg(flag("record-skips", "Include explicit skips and their reasons"))
    .arg(flag("record-passes", "Include passing comparison keys"))
    .args(publishing)
    .after_help(
      "Examples\n  lox-rs report built --map map.json\n  lox-rs report run.lox --out mill.html\n\n\
       Exit 0 success, 2 usage or setup, 3 refused map, 1 stopped rule, 4 findings.\n\
       Trials do not set the exit code. Check gaps and missing tables even on 0.",
    )
}

fn schema_change() -> Command {
  let schema = |name: &'static str, value: &'static str, help: &'static str| {
    Arg::new(name).value_name(value).required(true).help(help)
  };
  Command::new("schema-change")
    .about("Check old rules and data against a proposed schema")
    .arg(schema(
      "old",
      "OLD",
      "Folder with schema.toml and compiled rules in rules/, or just a schema",
    ))
    .arg(schema("new", "NEW", "Proposed schema file or its folder"))
    .arg(flag("json", "Print the full report as JSON"))
    .after_help("Exit 0 success, 2 usage or setup, 1 required changes.")
}

fn find() -> Command {
  let terms = |name: &'static str, help: &'static str| option(name, "TERM", help).num_args(1..);
  Command::new("find")
    .about("Find compiled rules by use or wording, and measurements by what they do")
    .arg(folder("Compiled rules in rules/ or as lox compile --out wrote them"))
    .arg(
      Arg::new("terms")
        .value_name("TERM")
        .num_args(0..)
        .help("Require each use, such as Swing, Swing.seats, judge:Swing or measure:turns"),
    )
    .arg(terms("any", "Also require at least one of these uses"))
    .arg(option("without", "TERM", "Exclude this use (repeatable)").action(ArgAction::Append))
    .arg(terms("only", "Allow only these map fields, links or kinds"))
    .arg(option(
      "words",
      "TEXT",
      "Rank the text of rules and look up measurements",
    ))
    .arg(flag("measurements", "List all Python measurements for this schema"))
    .arg(option("like", "RULE", "Five nearest rules by compiled use and words"))
    .arg(flag("unused", "List kinds, links and fields no rule can use"))
    .group(ArgGroup::new("what").args(["only", "words", "measurements", "like", "unused"]))
    .arg(flag("json", "Print structured matches with paths and evidence"))
    .after_help(
      "Examples\n  lox-rs find built Bin.level\n  lox-rs find built --words full\n\n\
       Also try judge:Bin, direct:Bin.level, search:near, geometry:point, height, angle or limit:max_fill_mm.",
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
