//! A global snapshot in bounded frames. No object tree, row strings or
//! second copy of the file. The format and units are in docs/tables.md.

use std::io::Read;

use crate::map::{Batch, Cells, EMPTY, Map, Text, UNKNOWN, check_id};
use crate::schema::{Property, Schema};

const MAGIC: &[u8] = b"LOXROW1\n";

/// A failed packed read requires the binary format, even for a short file.
pub fn refused(text: &str) -> serde_json::Value {
  super::refusal::report(
    text,
    "unreadable_map",
    None,
    None,
    text.into(),
    "a complete LOXROW1 packed map for this schema",
  )
}

/// Read a complete packed snapshot against the declared layout. Observe
/// link rebuilding as in [super::edit_observed].
///
/// # Errors
/// A bad frame, incompatible schema, invalid cell, duplicate id or I/O
/// error refuses the snapshot. No partial map is returned.
pub fn open<F: FnOnce()>(
  schema: Schema,
  mut input: impl Read,
  before_links: impl FnOnce() -> F,
) -> Result<Map, String> {
  // A short JSON map is complete. Only a prefix of the magic bytes
  // can be an interrupted packed header.
  let mut header = Vec::with_capacity(24);
  input
    .by_ref()
    .take(24)
    .read_to_end(&mut header)
    .map_err(|error| read_error(error, 0))?;
  if !MAGIC.starts_with(&header[..header.len().min(MAGIC.len())]) {
    return Err("Invalid packed header. Supply a LOXROW1 file or omit --packed for a JSON map.".into());
  }
  if header.len() < 24 {
    return Err(read_error(std::io::ErrorKind::UnexpectedEof.into(), 0));
  }
  if &header[MAGIC.len()..] != schema.digest.as_bytes() {
    return Err(
      "The packed map was built with another schema. Rebuild it or supply the matching schema and rules.".into(),
    );
  }
  let mut map = Map::new(schema)?;
  let mut frame = Vec::new();
  let mut offsets = vec![0; map.schema.tables().count()];
  for number in 1.. {
    let reading = |error| read_error(error, number);
    let mut size = [0; 4];
    input.read_exact(&mut size).map_err(reading)?;
    let length = u32::from_le_bytes(size) as usize;
    if length == 0 {
      if input.read(&mut [0]).map_err(reading)? != 0 {
        return Err("Remove the trailing data after the last packed frame.".into());
      }
      break;
    }
    if length > 8 << 20 {
      return Err(format!(
        "Packed frame {number} exceeds 8 MiB. Split between complete rows. \
         If one row exceeds 8 MiB, use a JSON map without --packed."
      ));
    }
    frame.resize(length, 0);
    input.read_exact(&mut frame).map_err(reading)?;
    batch(&map.schema, &offsets, &frame)
      .and_then(|batch| {
        let offset = &mut offsets[usize::from(batch.kind)];
        map.append(&batch, *offset)?;
        *offset += batch.ids.len();
        Ok(())
      })
      .map_err(|why| {
        let why = why.trim_end_matches('.');
        format!("Packed frame {number}: {why}. Rebuild the frame after correcting the source.")
      })?;
  }
  map.edit = 1;
  let after_links = before_links();
  map.connect();
  after_links();
  Ok(map)
}

fn read_error(error: std::io::Error, number: usize) -> String {
  let part = if number == 0 {
    "the header".to_owned()
  } else {
    format!("frame {number}")
  };
  if error.kind() == std::io::ErrorKind::UnexpectedEof {
    return format!("The packed map ends before {part} is complete. Finish writing the file before reading it again.");
  }
  format!("Cannot read {part}: {error}. Check the input file.")
}

struct Bytes<'a>(&'a [u8]);

impl<'a> Bytes<'a> {
  fn take<const N: usize>(&mut self) -> Result<[u8; N], String> {
    let (first, rest) = self.0.split_first_chunk::<N>().ok_or("short row")?;
    self.0 = rest;
    Ok(*first)
  }

  fn count(&mut self) -> Result<u32, String> {
    Ok(u32::from_le_bytes(self.take()?))
  }

  fn text(&mut self) -> Result<&'a str, String> {
    let n = self.count()? as usize;
    let bytes = self.0.split_off(..n).ok_or("short string")?;
    std::str::from_utf8(bytes).map_err(|_| "invalid UTF-8".into())
  }

  fn id(&mut self) -> Result<&'a str, String> {
    let id = self.text()?;
    check_id(id)?;
    Ok(id)
  }

  fn cell(&mut self, p: &Property, cells: &mut Cells<'a>) -> Result<(), String> {
    let [tag] = self.take()?;
    if tag > 2 || (tag == 1 && !p.optional && p.link != "several") || (tag == 0 && p.required && p.link.is_empty()) {
      return Err(format!("invalid presence tag for {}", p.column()));
    }
    match cells {
      Cells::Texts(all) => all.push(match tag {
        0 => Text::Unknown,
        1 => Text::Empty,
        _ => {
          let value = self.text()?;
          if p
            .choices
            .as_ref()
            .is_some_and(|allowed| !allowed.iter().any(|s| s == value))
          {
            return Err(format!("invalid choice for {}", p.column()));
          }
          Text::Is(value)
        }
      }),
      Cells::Numbers(all) => all.push(match tag {
        0 => UNKNOWN,
        1 => EMPTY,
        _ => {
          let n = f64::from_le_bytes(self.take()?);
          let valid = match p.holds.as_str() {
            "float" => n.abs() < super::TOO_LARGE,
            "bool" => matches!(n, 0.0 | 1.0),
            _ => super::exact(n).is_some(),
          };
          if !valid {
            let mut advice = super::advice::value(p, true);
            if !p.required {
              advice.push_str(" If the value is unknown, omit it at export (tag 0 with no payload).");
            }
            return Err(format!("invalid number for {}. {advice}", p.column()));
          }
          n
        }
      }),
      Cells::Links(ranges, ids) => {
        let count = if tag == 2 { self.count()? } else { 0 };
        if tag == 2 && p.link == "one" && count != 1 {
          return Err(format!("expected one id in {}", p.column()));
        }
        ranges.push((tag != 0).then_some((ids.len() as u32, count)));
        for _ in 0..count {
          ids.push(self.id()?);
        }
      }
    }
    Ok(())
  }
}

fn batch<'a>(schema: &Schema, offsets: &[usize], frame: &'a [u8]) -> Result<Batch<'a>, String> {
  let mut bytes = Bytes(frame);
  let [kind] = bytes.take()?;
  if schema.table(kind).is_empty() {
    return Err(format!("unknown table {kind}"));
  }
  let mut batch = Batch {
    kind,
    starts: vec![0],
    ..Batch::default()
  };
  let fields: Vec<_> = schema.of(kind).filter(|p| p.reverse_of.is_none()).collect();
  for p in fields.iter().filter(|p| !p.geometry()) {
    let cells = if !p.link.is_empty() {
      Cells::Links(Vec::new(), Vec::new())
    } else if p.holds == "str" {
      Cells::Texts(Vec::new())
    } else {
      Cells::Numbers(Vec::new())
    };
    batch.cells.push((p.number, cells));
  }
  while !bytes.0.is_empty() {
    if batch.ids.len() == 8192 {
      return Err("more than 8192 rows in one frame".into());
    }
    let id = bytes.id()?;
    batch.ids.push(id);
    let mut cells = batch.cells.iter_mut();
    for p in &fields {
      if p.geometry() {
        for _ in 0..bytes.count()? {
          batch.lon_ndeg.push(i64::from_le_bytes(bytes.take()?));
          batch.lat_ndeg.push(i64::from_le_bytes(bytes.take()?));
          if p.survey() != 0 {
            batch.survey.heights.push(i64::from_le_bytes(bytes.take()?));
          }
        }
      } else {
        bytes
          .cell(p, &mut cells.next().expect("one column per field").1)
          .map_err(|why| {
            let row = offsets[usize::from(kind)] + batch.ids.len();
            format!("{} row {row} (id {id:?}), {why}", schema.table(kind))
          })?;
      }
    }
    batch.starts.push(batch.lon_ndeg.len() as u32);
  }
  Ok(batch)
}

#[cfg(test)]
mod tests {
  use super::{MAGIC, open};
  use crate::tests::open as empty;

  fn file(frames: &[&[u8]]) -> Vec<u8> {
    packed(&empty().schema.digest, frames)
  }

  fn packed(digest: &str, frames: &[&[u8]]) -> Vec<u8> {
    let mut bytes = MAGIC.to_vec();
    bytes.extend(digest.as_bytes());
    for frame in frames {
      bytes.extend((frame.len() as u32).to_le_bytes());
      bytes.extend(*frame);
    }
    bytes.extend(0u32.to_le_bytes());
    bytes
  }

  #[test]
  fn a_bad_cell_counts_a_shed_rejected_in_an_earlier_frame() {
    let schema = crate::tests::sheds();
    let missing_mowers = b"\x00\x01\0\0\0A\0\0";
    let mower = b"\x01\x01\0\0\0Q";
    let bad_doors = b"\x00\x01\0\0\0B\x03";
    let data = packed(&schema.digest, &[missing_mowers, mower, bad_doors]);
    let why = open(schema, data.as_slice(), || || ()).unwrap_err();
    assert!(
      why.contains(r#"frame 3: shed row 2 (id "B"), invalid presence tag for shed.doors"#),
      "{why}"
    );
  }

  #[test]
  fn a_bad_point_never_reaches_projection_or_restarts_the_row_count() {
    // Table left, with unknown use and a plan at longitude zero.
    let point = |id: u8, latitudes: &[i64]| {
      let mut row = vec![1, 0, 0, 0, id, 0];
      row.extend((latitudes.len() as u32).to_le_bytes());
      for lat in latitudes {
        row.extend(0i64.to_le_bytes());
        row.extend(lat.to_le_bytes());
      }
      row
    };
    let first = [vec![3], point(b'A', &[0]), point(b'B', &[0])].concat();
    let read = |latitudes: &[i64]| {
      let second = [vec![3], point(b'C', latitudes)].concat();
      let bytes = file(&[&first, &second]);
      open((*empty().schema).clone(), bytes.as_slice(), || || ())
    };
    // The first two fail grid validation. A missing point fails shape
    // validation later and must carry the same offset.
    for latitudes in [&[i64::MIN][..], &[91_000_000_000], &[]] {
      let why = read(latitudes).unwrap_err();
      assert!(
        why.contains("frame 2") && why.contains("left row 3") && why.contains("Rebuild"),
        "{why}"
      );
    }
    assert_eq!(read(&[89_000_000_000]).unwrap().things(3).count(), 3);
  }

  #[test]
  fn no_partial_map_on_a_short_read_duplicate_or_bad_cell() {
    // thing A: unknown size, explicitly empty sort, one link, width and count.
    let mut a = b"\x02\x01\0\0\0A\0\x01\x02\x01\0\0\0\x01\0\0\0B\x02".to_vec();
    a.extend(7000f64.to_le_bytes());
    a.push(2);
    a.extend(5f64.to_le_bytes());
    let b = b"\x02\x01\0\0\0B\0\0\x01\0\0";
    let read = |data: &[u8]| open((*empty().schema).clone(), data, || || ());
    let ok = file(&[&a, b, &[4]]);
    let map = read(&ok).unwrap();
    assert_eq!(map.links(1, 3), Some(&[0][..]));
    assert_eq!(map.text(0, 1), crate::map::TEXT_EMPTY);
    assert_eq!(map.number(0, 4), 7000.);
    assert_eq!(map.number(0, 5), 5.);
    for count in [5.5, crate::rows::TOO_LARGE, f64::INFINITY, f64::NAN] {
      let mut wrong = a[..a.len() - 8].to_vec();
      wrong.extend(count.to_le_bytes());
      assert!(read(&file(&[&wrong, b])).unwrap_err().contains("whole number"));
    }
    assert!(map.number(0, 0).is_nan());
    assert!(map.missing_table(4).is_none());
    assert!(map.missing_table(3).is_some());
    for i in 0..ok.len() {
      let Err(error) = read(&ok[..i]) else {
        panic!("accepted {i} bytes")
      };
      let where_ = if i < 24 { "header" } else { "frame" };
      assert!(error.contains(where_) && error.contains("Finish writing"), "{error}");
    }
    let mut bad = ok.clone();
    bad[9] ^= 1;
    assert!(read(&bad).is_err_and(|e| e.contains("schema") && e.contains("Rebuild")));
    bad = ok;
    bad.push(0);
    assert!(read(&bad).is_err());
    assert!(read(&file(&[b, b])).is_err());
    assert!(read(&file(&[&[255]])).is_err());
    a[7] = 7;
    assert!(read(&file(&[&a])).is_err());
  }
}
