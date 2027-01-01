//! How a report names a place. Findings, gaps, explanations and kept rows
//! write their pins here and read them back. Some places still name the
//! numbers of a pin themselves. The notes to P2 in `docs/flat-maps.md` list
//! them.
//!
//! ```
//! use loxodrome_engine::grid::GridPosition;
//! use loxodrome_engine::pin;
//! use loxodrome_engine::space::Space;
//!
//! let shed = GridPosition {
//!   lat_ndeg: 9_000,
//!   lon_ndeg: -4,
//! };
//! let written = pin::write(Space::WGS84, shed);
//! assert_eq!(written["lon_ndeg"], -4);
//! assert_eq!(pin::read(Space::WGS84, &written), Some(shed));
//! ```
//!
//! Some hosts keep the order of the fields, so it is part of a report.
//! [`write()`] puts the latitude first. [`from_row`] puts the longitude first
//! as the row does, and so does [`put`] in an object without a pin.

use serde_json::{Map as Object, Value};

use crate::grid::GridPosition;
use crate::space::Space;

/// What the two numbers of a pin are called, in the order of a row.
fn names(space: Space) -> [&'static str; 2] {
  match space {
    Space::WGS84 => ["lon_ndeg", "lat_ndeg"],
    Space::Flat { .. } => ["x_um", "y_um"],
  }
}

/// The two numbers, in the same order. On a flat plane `lon_ndeg` holds x and
/// `lat_ndeg` y, see [`Space::Flat`].
fn numbers(at: GridPosition) -> [i64; 2] {
  [at.lon_ndeg, at.lat_ndeg]
}

/// The pin of a position.
pub fn write(space: Space, at: GridPosition) -> Value {
  let ([x, y], [x_name, y_name]) = (numbers(at), names(space));
  object([(y_name, y.into()), (x_name, x.into())])
}

/// The pins of a path, in its order.
pub fn write_all(space: Space, path: &[GridPosition]) -> Value {
  path.iter().map(|&at| write(space, at)).collect()
}

/// The pin of a vertex in a row, such as `[-4, 9000]`. Its numbers stay as
/// they are written there, and nobody has checked them.
pub fn from_row(space: Space, vertex: &Value) -> Value {
  let [x_name, y_name] = names(space);
  object([(x_name, vertex[0].clone()), (y_name, vertex[1].clone())])
}

/// Move the pin in an object to this position, or give it one, longitude
/// first. Its other fields stay, and a pin that is there keeps its order.
///
/// # Panics
/// The value is neither an object nor null.
pub fn put(space: Space, into: &mut Value, at: GridPosition) {
  for (name, number) in names(space).into_iter().zip(numbers(at)) {
    into[name] = number.into();
  }
}

/// The position of a pin, whatever other fields it has. `None` for a value
/// without one. The position is not checked.
pub fn read(space: Space, pin: &Value) -> Option<GridPosition> {
  let [x, y] = names(space).map(|name| pin[name].as_i64());
  Some(GridPosition {
    lon_ndeg: x?,
    lat_ndeg: y?,
  })
}

fn object(fields: [(&str, Value); 2]) -> Value {
  let fields = fields.into_iter().map(|(name, number)| (name.to_owned(), number));
  Value::Object(fields.collect::<Object<_, _>>())
}

#[cfg(test)]
mod tests {
  use serde_json::json;

  use super::*;
  use crate::grid::NDEG;

  const SPACE: Space = Space::WGS84;
  const SHED: GridPosition = GridPosition {
    lat_ndeg: -9_000,
    lon_ndeg: 179 * NDEG,
  };

  /// The names in the order of this build. Without `preserve_order` a map
  /// sorts them.
  fn in_order(names: [&str; 2]) -> Vec<&str> {
    let mut names = names.to_vec();
    if json!({"b": 0, "a": 0}).to_string().starts_with(r#"{"a""#) {
      names.sort_unstable();
    }
    names
  }

  fn keys(pin: &Value) -> Vec<&str> {
    pin.as_object().unwrap().keys().map(String::as_str).collect()
  }

  #[test]
  fn a_pin_has_the_latitude_first_and_one_from_a_row_the_longitude() {
    let pin = write(SPACE, SHED);
    assert_eq!(pin, json!({"lat_ndeg": -9_000, "lon_ndeg": 179_000_000_000_i64}));
    assert_eq!(keys(&pin), in_order(["lat_ndeg", "lon_ndeg"]));
    let row = from_row(SPACE, &json!([SHED.lon_ndeg, SHED.lat_ndeg, 7]));
    assert_eq!(row, pin);
    assert_eq!(keys(&row), in_order(["lon_ndeg", "lat_ndeg"]));
  }

  #[test]
  fn a_path_keeps_its_order_and_its_repeats() {
    let mower = GridPosition {
      lat_ndeg: 1,
      lon_ndeg: 2,
    };
    let path = write_all(SPACE, &[mower, SHED, mower]);
    assert_eq!(
      path,
      json!([write(SPACE, mower), write(SPACE, SHED), write(SPACE, mower)])
    );
    assert_eq!(write_all(SPACE, &[]), json!([]));
  }

  #[test]
  fn numbers_of_a_row_stay_as_they_were_written() {
    let pin = from_row(SPACE, &json!([5.0]));
    assert_eq!(pin["lon_ndeg"].to_string(), "5.0");
    assert!(pin["lat_ndeg"].is_null());
    assert_eq!(read(SPACE, &pin), None);
  }

  #[test]
  fn a_pin_moves_and_keeps_what_else_it_says() {
    let mut pin = json!({"lat_ndeg": 1, "id": "shed", "lon_ndeg": 2});
    put(SPACE, &mut pin, SHED);
    assert_eq!(
      pin,
      json!({"lat_ndeg": -9_000, "id": "shed", "lon_ndeg": 179_000_000_000_i64})
    );
    let mut pin = json!({"id": "shed"});
    put(SPACE, &mut pin, SHED);
    assert_eq!(pin["id"], "shed");
    assert_eq!(keys(&pin)[1..], in_order(["lon_ndeg", "lat_ndeg"]));
    assert_eq!(read(SPACE, &pin), Some(SHED));
  }

  #[test]
  fn only_two_whole_numbers_are_read_as_a_pin() {
    assert_eq!(read(SPACE, &write(SPACE, SHED)), Some(SHED));
    for other in [
      Value::Null,
      json!([1, 2]),
      json!("shed"),
      json!({"lat_ndeg": 1}),
      json!({"lat_ndeg": 1, "lon_ndeg": null}),
      json!({"lat_ndeg": 1.5, "lon_ndeg": 2}),
      json!({"lat_ndeg": "1", "lon_ndeg": 2}),
    ] {
      assert_eq!(read(SPACE, &other), None, "{other}");
    }
  }

  #[test]
  fn a_pin_of_a_flat_map_never_looks_like_one_on_earth() {
    let flat = Space::Flat { resolution_um: 1_000 };
    let mower = GridPosition {
      lon_ndeg: -4_000,
      lat_ndeg: 9_000,
    };
    let pin = write(flat, mower);
    assert_eq!(pin, json!({"x_um": -4_000, "y_um": 9_000}));
    assert_eq!(read(flat, &pin), Some(mower));
    assert_eq!(read(SPACE, &pin), None);
    assert_eq!(read(flat, &write(SPACE, mower)), None);
  }
}
