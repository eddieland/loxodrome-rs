use std::fs::File;
use std::io::{BufRead, BufReader, Read};

use flate2::{Decompress, FlushDecompress, Status};

use super::{MAX_HEADER, Run, length};

/// Standalone host entry point. Only this binary needs a Rust zlib decoder.
///
/// # Errors
/// A damaged or oversized file, or an invalid setup.
pub fn replay_file(path: &str) -> Result<(bool, String), String> {
  let bad = "Cannot decompress the kept run.";
  let mut reader = BufReader::new(File::open(path).map_err(|e| e.to_string())?);
  let mut line = String::new();
  reader
    .by_ref()
    .take(MAX_HEADER as u64 + 1)
    .read_line(&mut line)
    .map_err(|_| "Invalid kept run manifest.")?;
  let line = line.strip_suffix('\n').ok_or("Invalid kept run manifest.")?;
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
    .map_err(|_| bad)?;
  if status != Status::StreamEnd || decoder.total_in() != input.len() as u64 || decoder.total_out() != size as u64 {
    return Err(bad.into());
  }
  let run = Run::open(line, &body[..size])?;
  Ok(run.compare(&run.replay()?))
}
