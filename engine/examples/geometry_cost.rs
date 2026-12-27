//! Cost of opening simple lines and measuring all of them. Run with the
//! printed park rail layout as its argument.
use std::hint::black_box;
use std::time::Instant;

use loxodrome_engine::map::Map;
use loxodrome_engine::rows;
use loxodrome_engine::schema::Schema;

fn main() -> Result<(), String> {
  let text = std::fs::read_to_string(std::env::args().nth(1).ok_or("give a layout")?).map_err(|e| e.to_string())?;
  let schema = Schema::read(&text)?;
  let surveyed = std::env::args().nth(2).as_deref() == Some("survey");
  let rows = (0..100_000)
    .map(|i| {
      if surveyed {
        format!(r#"{{"id":"p{i}","geometry":[[0,{i},800],[10000,{i},-1]]}}"#)
      } else {
        format!(r#"{{"id":"p{i}","geometry":[[0,{i}],[10000,{i}]]}}"#)
      }
    })
    .collect::<Vec<_>>();
  let data = format!(r#"{{"crs":"OGC:CRS84","rail":[{}]}}"#, rows.join(","));
  for _ in 0..12 {
    let mut map = Map::new(schema.clone())?;
    let start = Instant::now();
    rows::edit(&mut map, &data)?;
    let opened = start.elapsed().as_secs_f64() * 1e3;
    assert_eq!(map.things(0).count(), rows.len());
    let start = Instant::now();
    let mut total = 0.0;
    for _ in 0..20 {
      for thing in map.things(0) {
        let line = map.geometry(thing, 0).ok_or("missing plan")?;
        total += black_box(line.length_um());
        if surveyed {
          total += black_box(line.height_um(0).ok_or("missing sample")? as f64);
        }
      }
    }
    println!("{opened:.3} {:.3} {total:.2}", start.elapsed().as_secs_f64() * 1e3);
  }
  Ok(())
}
