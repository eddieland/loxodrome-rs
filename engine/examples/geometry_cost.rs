//! Cost of opening simple lines and measuring all of them. Run with the
//! printed old and new layouts as arguments, one per invocation.
use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::map::Map;
use loxodrome_engine::measure::length_um;
use loxodrome_engine::rows;
use loxodrome_engine::schema::Schema;

fn main() -> Result<(), String> {
  let text = std::fs::read_to_string(std::env::args().nth(1).ok_or("give a layout")?).map_err(|e| e.to_string())?;
  let schema = Schema::read(&text)?;
  let named = !schema.properties.is_empty();
  let key = if named { "geometry" } else { "at" };
  let rows = (0..50_000)
    .map(|i| {
      let segment = if named {
        format!("[[0,{i}],[10000,{i}]]")
      } else {
        format!("[[{i},0],[{i},10000]]")
      };
      format!(r#"{{"id":"p{i}","{key}":{segment}}}"#)
    })
    .collect::<Vec<_>>();
  let crs = if named { r#""crs":"OGC:CRS84","# } else { "" };
  let data = format!(r#"{{{crs}"rail":[{}]}}"#, rows.join(","));
  for _ in 0..10 {
    let mut map = Map::new(schema.clone())?;
    let start = Instant::now();
    rows::edit(&mut map, &data)?;
    let opened = start.elapsed().as_secs_f64() * 1e3;
    assert_eq!(map.things(0).count(), rows.len());
    let start = Instant::now();
    let mut total = 0.0;
    for _ in 0..20 {
      for thing in map.things(0) {
        let handle = if named { map.number(thing, 0) as u32 } else { thing };
        total += black_box(length_um(&map, handle).ok_or("missing line")?);
      }
    }
    println!("{opened:.3} {:.3} {total:.2}", start.elapsed().as_secs_f64() * 1e3);
  }
  Ok(())
}
