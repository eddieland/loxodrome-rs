use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::Path;

use flate2::write::ZlibEncoder;
use flate2::{Compression, Decompress, FlushDecompress, Status};

use super::{MAX_HEADER, Run, length};

/// Standalone host entry point. Only this binary needs a Rust zlib decoder.
///
/// # Errors
/// A damaged or oversized file, or an invalid setup.
pub fn replay_file(path: &str) -> Result<(bool, String), String> {
  replay(path, 1)
}

/// Replay from a kept file with the requested number of local workers.
///
/// # Errors
/// As [replay_file], or an incompatible command option.
pub fn replay_command(mut args: Vec<String>) -> Result<(bool, String), String> {
  if args.iter().any(|arg| arg == "--spill") {
    return Err("Replay compares the whole report in memory. Omit --spill.".into());
  }
  if args.iter().any(|arg| arg == "--packed") {
    return Err("Replay uses the saved map. Use --packed with lox judge --keep, then replay the run.".into());
  }
  let jobs = crate::judging::workers(crate::value_given(&mut args, "--jobs")?.as_deref().unwrap_or("1"))?;
  match args.as_slice() {
    [flag, file] if flag == "--replay" => replay(file, jobs),
    _ => Err("Use lox-judge --replay FILE [--jobs N|auto].".into()),
  }
}

fn replay(path: &str, jobs: usize) -> Result<(bool, String), String> {
  let run = open_file(path)?;
  Ok(run.compare(&run.replay_with(jobs)?))
}

/// Read a kept file and check its sizes and digests. Runs no module.
///
/// # Errors
/// A damaged, oversized or incompatible file. The texts are those of `lox`.
pub fn open_file(path: impl AsRef<Path>) -> Result<Run, String> {
  let mut reader = BufReader::new(File::open(path).map_err(|e| e.to_string())?);
  let mut line = String::new();
  reader
    .by_ref()
    .take(MAX_HEADER as u64 + 1)
    .read_line(&mut line)
    .map_err(|_| "Invalid kept run manifest.")?;
  let line = line.strip_suffix('\n').ok_or("Invalid kept run manifest.")?;
  if line == "LOXROW1" {
    return Err("This is a packed map. Give replay the run saved by lox judge --packed --keep.".into());
  }
  let size = length(line)?;
  let mut input = Vec::new();
  let limit = size + size / 100 + 1024;
  reader
    .take(limit as u64 + 1)
    .read_to_end(&mut input)
    .map_err(|e| e.to_string())?;
  if input.len() > limit {
    return Err("The compressed run is too large.".into());
  }
  let mut body = vec![0; size + 1];
  let mut decoder = Decompress::new(true);
  let status = decoder
    .decompress(&input, &mut body, FlushDecompress::Finish)
    .map_err(|_| "Cannot decompress the kept run.")?;
  if status != Status::StreamEnd || decoder.total_in() != input.len() as u64 || decoder.total_out() != size as u64 {
    return Err("The compressed run is incomplete or has extra data.".into());
  }
  Run::open(line, &body[..size])
}

/// Write a kept file. A reader sees the previous file until the new one is
/// complete. Only its owner can read it, because it holds the whole map.
///
/// # Errors
/// A part is too large or the folder cannot be written.
pub fn save_file(path: impl AsRef<Path>, run: &Run) -> Result<(), String> {
  let path = path.as_ref();
  let (line, body) = run.pack()?;
  let mut name = std::ffi::OsString::from(".");
  name.push(path.file_name().unwrap_or_default());
  name.push(format!(".{}.tmp", std::process::id()));
  let pending = path.with_file_name(name);
  let write = || {
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let mut file = options.open(&pending)?;
    writeln!(file, "{line}")?;
    let mut encoder = ZlibEncoder::new(file, Compression::new(6));
    encoder.write_all(&body)?;
    encoder.finish()?;
    std::fs::rename(&pending, path)
  };
  write().map_err(|e: std::io::Error| {
    let _ = std::fs::remove_file(&pending);
    format!("{}: {e}", path.display())
  })
}
