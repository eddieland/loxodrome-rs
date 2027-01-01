//! Hand a command over to the Python `lox`, which imports and builds rules
//! written in Python. It gets the very same words, streams and environment, so
//! nobody sees a difference.

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::{env, io};

use crate::outside::{Env, Outside};

/// The full path of the Python `lox`, or `off`.
pub const SETTING: &str = "LOX_PYTHON";
/// Set for the program that is started. If it comes back, it is not Python's.
const MARK: &str = "LOX_HANDED_OVER";
/// Added to what this program says when it cannot go on alone.
pub const HINT: &str = "Install lox on PATH, or give its full path in LOX_PYTHON, and lox-rs runs it for you.";

/// The program to run. Never one from the folder of a project, which can come
/// from elsewhere: a virtual environment counts once it is on PATH.
pub fn program(outside: &Outside) -> Option<PathBuf> {
  let found = choose((outside.env)(SETTING), (outside.env)("PATH"))?;
  // A link with the name of lox could lead back here.
  let own = (outside.program)().and_then(|own| own.canonicalize()).ok()?;
  (found.canonicalize().ok()? != own).then_some(found)
}

/// Whether the program that was started came back here, as a script with the
/// name of `lox` can. It would do so for ever.
pub fn is_back(env: Env) -> bool {
  env(MARK).is_some()
}

fn choose(setting: Option<OsString>, path: Option<OsString>) -> Option<PathBuf> {
  if let Some(chosen) = setting.filter(|value| !value.is_empty()) {
    let chosen = PathBuf::from(chosen);
    return (chosen.is_absolute() && chosen.is_file()).then_some(chosen);
  }
  let name = format!("lox{}", env::consts::EXE_SUFFIX);
  env::split_paths(&path?)
    .filter(|folder| folder.is_absolute())
    .map(|folder| folder.join(&name))
    .find(|file| file.is_file())
}

/// Become that program, with the same words. Returns only where a process
/// cannot be replaced, or if it does not start.
pub fn run(program: &Path, words: &[OsString]) -> io::Result<u8> {
  let mut command = Command::new(program);
  command.args(words).env(MARK, "1");
  #[cfg(unix)]
  {
    Err(std::os::unix::process::CommandExt::exec(&mut command))
  }
  #[cfg(not(unix))]
  {
    let status = command.status()?;
    Ok(status.code().and_then(|code| u8::try_from(code).ok()).unwrap_or(1))
  }
}

#[cfg(all(test, unix))]
mod tests {
  use std::{env, fs};

  use super::choose;

  #[test]
  fn only_a_full_path_counts() {
    let folder = env::temp_dir().join(format!("lox-rs-python-{}", std::process::id()));
    fs::create_dir_all(&folder).unwrap();
    let file = folder.join("lox");
    fs::write(&file, "").unwrap();
    let name = |path: &std::path::Path| path.to_str().unwrap().to_owned();
    let (folder, file) = (name(&folder), name(&file));
    let empty = "/nowhere".to_owned();
    for (setting, path, expected) in [
      (None, format!("{empty}:{folder}"), Some(&file)),
      (Some(""), folder.clone(), Some(&file)),
      (Some(file.as_str()), empty.clone(), Some(&file)),
      (Some("off"), folder.clone(), None),
      (Some("lox"), folder.clone(), None),
      (Some(empty.as_str()), folder.clone(), None),
      (None, empty.clone(), None),
      // An empty part means the working directory for a shell.
      (None, "::.:bin".to_owned(), None),
    ] {
      let found = choose(setting.map(Into::into), Some(path.into()));
      assert_eq!(found, expected.map(Into::into), "{setting:?}");
    }
    fs::remove_dir_all(folder).unwrap();
  }
}
