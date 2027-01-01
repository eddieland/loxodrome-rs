use std::fs::{File, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU32, Ordering};

use flate2::read::ZlibDecoder;
use flate2::write::ZlibEncoder;
use flate2::{Compression, Decompress, FlushDecompress, Status};
use serde_json::Value;

use super::{MAX_HEADER, Manifest, Run, length};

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
  let jobs = crate::judging::workers(
    crate::command::value_given(&mut args, "--jobs")?
      .as_deref()
      .unwrap_or("1"),
  )?;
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
  let (line, reader) = manifest(path.as_ref())?;
  if line == "LOXROW1" {
    return Err("This is a packed map. Give replay the run saved by lox judge --packed --keep.".into());
  }
  let size = length(&line)?;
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
  Run::open(&line, &body[..size])
}

fn manifest(path: &Path) -> Result<(String, BufReader<File>), String> {
  let mut reader = BufReader::new(File::open(path).map_err(|e| e.to_string())?);
  let mut line = String::new();
  reader
    .by_ref()
    .take(MAX_HEADER as u64 + 1)
    .read_line(&mut line)
    .map_err(|_| "Invalid kept run manifest.")?;
  let line = line.strip_suffix('\n').ok_or("Invalid kept run manifest.")?;
  Ok((line.to_owned(), reader))
}

/// Only the saved report, for a shell that waits for an answer. Inflates no
/// more than `most` bytes and checks no other part.
///
/// # Errors
/// A damaged file, or a report that ends beyond `most`.
pub fn report_in(path: impl AsRef<Path>, most: usize) -> Result<Value, String> {
  let (line, reader) = manifest(path.as_ref())?;
  let parts = Manifest::read(&line)?.parts;
  let at = parts.iter().position(|part| part.name == "report");
  let at = at.ok_or("Incomplete kept run.")?;
  let start: usize = parts[..at].iter().map(|part| part.bytes).sum();
  let end = start + parts[at].bytes;
  if end > most {
    return Err("The kept report is too large.".into());
  }
  let mut body = Vec::with_capacity(end);
  let mut inflated = ZlibDecoder::new(reader).take(end as u64);
  inflated.read_to_end(&mut body).map_err(|e| e.to_string())?;
  let report = body.get(start..end).ok_or("The compressed run is incomplete.")?;
  if loxodrome_digest::digest(report) != parts[at].digest {
    return Err("The digest of the kept report does not match.".into());
  }
  serde_json::from_slice(report).map_err(|_| "Invalid kept report.".into())
}

/// Make an empty file in a folder under a name that nothing there has. Only
/// its owner can read it. The caller removes it.
///
/// # Errors
/// The folder takes no new files.
pub fn new_file(folder: &Path) -> io::Result<(PathBuf, File)> {
  static NEXT: AtomicU32 = AtomicU32::new(0);
  loop {
    let next = NEXT.fetch_add(1, Ordering::Relaxed);
    let path = folder.join(format!(".lox-{}-{next}.tmp", std::process::id()));
    let mut options = OpenOptions::new();
    options.read(true).write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    match options.open(&path) {
      // Left by someone else. It is not ours to use or to remove.
      Err(error) if error.kind() == io::ErrorKind::AlreadyExists && next < u32::MAX => {}
      opened => return opened.map(|file| (path, file)),
    }
  }
}

/// Write a kept file. A reader sees the previous file until the new one is
/// complete. Only its owner can read it, because it holds the whole map.
///
/// # Errors
/// A part is too large or the folder cannot be written.
pub fn save_file(path: impl AsRef<Path>, run: &Run) -> Result<(), String> {
  let path = path.as_ref();
  let (line, body) = run.pack()?;
  let folder = path.parent().filter(|folder| !folder.as_os_str().is_empty());
  let failed = |error: io::Error| format!("{}: {error}", path.display());
  let (pending, mut file) = new_file(folder.unwrap_or(Path::new("."))).map_err(failed)?;
  let write = || {
    writeln!(file, "{line}")?;
    let mut encoder = ZlibEncoder::new(file, Compression::new(6));
    encoder.write_all(&body)?;
    encoder.finish()?;
    std::fs::rename(&pending, path)
  };
  write().map_err(|error| {
    let _ = std::fs::remove_file(&pending);
    failed(error)
  })
}
