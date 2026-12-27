//! Change a single source number in a disposable copy. A count can grow
//! across a signed LEB boundary, so rebuild body sizes and the code section.

use std::collections::BTreeSet;

use wasm_encoder::{CodeSection, Encode, Instruction, Module, RawSection};
use wasmparser::{Operator, Parser, Payload};

/// Each site identifies a function body and a byte offset from its start.
/// Check the instruction and old value, even for compiler-supplied offsets.
///
/// # Errors
/// Refuse stale metadata, non-constants and numbers outside the exact range.
pub fn shifted(bytes: &[u8], sites: &[[usize; 2]], old: f64, new: f64) -> Result<Vec<u8>, String> {
  let mut wanted: BTreeSet<_> = sites.iter().copied().collect();
  if wanted.is_empty() || !new.is_finite() || new.abs() >= 9_007_199_254_740_992.0 || old == new {
    return Err("no representable change".into());
  }
  let mut module = Module::new();
  let mut code = CodeSection::new();
  let mut bodies = 0;
  let invalid = |e: wasmparser::BinaryReaderError| e.to_string();
  for part in Parser::new(0).parse_all(bytes) {
    let part = part.map_err(invalid)?;
    match part {
      Payload::CodeSectionStart { count, .. } => bodies = count,
      Payload::CodeSectionEntry(body) => {
        let number = code.len() as usize;
        let begin = body.range().start as usize;
        let mut start = begin;
        let mut made = Vec::new();
        let mut reader = body.get_operators_reader().map_err(invalid)?;
        while !reader.eof() {
          let (op, offset) = reader.read_with_offset().map_err(invalid)?;
          let at = offset as usize;
          if !wanted.remove(&[number, at - begin]) {
            continue;
          }
          let change = match op {
            Operator::I64Const { value } if value as f64 == old && new.fract() == 0.0 => {
              Instruction::I64Const(new as i64)
            }
            Operator::F64Const { value } if f64::from_bits(value.bits()) == old => Instruction::F64Const(new.into()),
            _ => return Err("literal does not match the module".into()),
          };
          made.extend_from_slice(&bytes[start..at]);
          change.encode(&mut made);
          start = reader.original_position() as usize;
        }
        made.extend_from_slice(&bytes[start..body.range().end as usize]);
        code.raw(&made);
        if code.len() == bodies {
          module.section(&code);
        }
      }
      // This copy has different offsets. Never offer its old locations again.
      Payload::CustomSection(ref section)
        if section.name() == "lox.literals" || section.name().starts_with(".debug") => {}
      _ => {
        if let Some((id, range)) = part.as_section() {
          module.section(&RawSection {
            id,
            data: &bytes[range.start as usize..range.end as usize],
          });
        }
      }
    }
  }
  if !wanted.is_empty() {
    return Err("missing literal site".into());
  }
  Ok(module.finish())
}
