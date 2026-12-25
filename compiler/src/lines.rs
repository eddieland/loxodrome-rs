//! Which line each instruction was written for, as DWARF: the form in which
//! runtimes, browsers and profilers look for it. A module has it only if
//! somebody asked, and its code is the same with and without.

use gimli::write::{
  Address, AttributeValue, DwarfUnit, EndianVec, FileId, LineProgram, LineString, Sections, UnitEntryId,
};
use gimli::{Encoding, Format, LineEncoding, LittleEndian};

/// A function of the finished module.
pub struct Function {
  pub name: String,
  /// Its file, by its place in the list, and its line. A helper of the compiler
  /// has none.
  pub at: Option<(usize, u32)>,
  /// Its first byte, counted from the first one of the section with the code,
  /// and how many it has.
  pub start: u64,
  pub length: u64,
  /// Where each line begins, counted from `start`: file and line.
  pub lines: Vec<(u64, usize, u32)>,
}

/// The sections, by name.
///
/// # Errors
/// Says what `gimli` could not write.
pub fn sections(files: &[String], all: &[Function]) -> Result<Vec<(&'static str, Vec<u8>)>, gimli::write::Error> {
  let encoding = Encoding {
    format: Format::Dwarf32,
    version: 4,
    address_size: 4,
  };
  let mut dwarf = DwarfUnit::new(encoding);
  let text = |text: &str| LineString::String(text.as_bytes().to_vec());
  // Names as in the section `rule`, and no folder that they lie in.
  let here = text(".");
  let mut program = LineProgram::new(
    encoding,
    LineEncoding::default(),
    here.clone(),
    None,
    text("rule"),
    None,
  );
  let folder = program.default_directory();
  let known: Vec<FileId> = files
    .iter()
    .map(|name| program.add_file(text(name), folder, None))
    .collect();
  let mut end = 0;
  let first = all.first().map_or(0, |one| one.start);
  program.begin_sequence(Some(Address::Constant(first)));
  for one in all {
    // From one that has lines to one that has none.
    let none = one.lines.is_empty().then_some((0, 0, 0));
    for &(at, file, line) in one.lines.iter().chain(&none) {
      let row = program.row();
      row.address_offset = one.start - first + at;
      row.file = known[file];
      row.line = line.into();
      program.generate_row();
    }
    end = one.start - first + one.length;
  }
  program.end_sequence(end);
  dwarf.unit.line_program = program;

  let root = dwarf.unit.root();
  range(&mut dwarf, root, first, end);
  let name = dwarf.strings.add("rule");
  dwarf
    .unit
    .get_mut(root)
    .set(gimli::DW_AT_name, AttributeValue::StringRef(name));
  for one in all {
    let entry = dwarf.unit.add(root, gimli::DW_TAG_subprogram);
    range(&mut dwarf, entry, one.start, one.length);
    let name = dwarf.strings.add(one.name.as_str());
    let entry = dwarf.unit.get_mut(entry);
    entry.set(gimli::DW_AT_name, AttributeValue::StringRef(name));
    if let Some((file, line)) = one.at {
      entry.set(gimli::DW_AT_decl_file, AttributeValue::FileIndex(Some(known[file])));
      entry.set(gimli::DW_AT_decl_line, AttributeValue::Udata(line.into()));
    }
  }

  let mut sections = Sections::new(EndianVec::new(LittleEndian));
  dwarf.write(&mut sections)?;
  let mut out = Vec::new();
  sections.for_each(|id, data| {
    if !data.slice().is_empty() {
      out.push((id.name(), data.slice().to_vec()));
    }
    Ok::<_, gimli::write::Error>(())
  })?;
  Ok(out)
}

fn range(dwarf: &mut DwarfUnit, entry: UnitEntryId, start: u64, length: u64) {
  let entry = dwarf.unit.get_mut(entry);
  entry.set(gimli::DW_AT_low_pc, AttributeValue::Address(Address::Constant(start)));
  entry.set(gimli::DW_AT_high_pc, AttributeValue::Udata(length));
}
