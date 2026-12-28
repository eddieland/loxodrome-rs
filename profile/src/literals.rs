//! Change a single source number in a disposable copy. A count can grow
//! across a signed LEB boundary, so rebuild body sizes and the code section.

use std::collections::BTreeSet;

use wasm_encoder::{CodeSection, Encode, Instruction, Module, RawSection};
use wasmparser::{Operator, Parser, Payload};

/// Make one disposable copy. Sites use zero-based function body numbers
/// and offsets in bytes from each body start. Duplicate sites count once.
/// The replacement must
/// be finite and strictly below 2⁵³ in magnitude. Integer instructions
/// need a whole replacement. Old debug and literal sections are removed
/// because byte lengths can change.
///
/// ```
/// use loxodrome_profile::literals::shifted;
/// # let park = wat::parse_str("(module (func (result i64) i64.const 2))").unwrap();
/// // The local declaration count occupies byte zero of this body.
/// let three_steps = shifted(&park, &[[0, 1]], 2., 3.).unwrap();
/// assert_ne!(park, three_steps);
/// assert!(shifted(&park, &[], 2., 3.).is_err());
/// ```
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
