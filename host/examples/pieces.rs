//! Run one native sample per process so peak resident memory includes the
//! planner and every worker. See bench/pieces for the commands.
use std::fmt::Write;
use std::fs;
use std::time::Instant;

use loxodrome_host::pieces::Pieces;
use loxodrome_host::{Host, Rule, report};

fn main() -> Result<(), Box<dyn std::error::Error>> {
  let mut args = std::env::args().skip(1);
  let n: usize = args.next().ok_or("number of posts")?.parse()?;
  let positions: usize = args.next().ok_or("positions per side, zero for points")?.parse()?;
  let workers: usize = args.next().ok_or("worker count, zero for whole")?.parse()?;
  let layout = fs::read_to_string("target/park.json")?;
  let file = args.next().unwrap_or_else(|| {
    if positions > 0 {
      "post_passage.py"
    } else {
      "post_clear.py"
    }
    .to_owned()
  });
  let module = fs::read(format!("target/{file}.wasm"))?;
  let sides = args.next().map_or(Ok(2), |v| v.parse())?;
  let data = draw(n, positions, sides);
  let start = Instant::now();
  let mut plan_ms = 0;
  let mut copies = 0;
  let result = if workers == 0 {
    let mut rule = Rule::new(&Host::new()?, &layout, &module, &[])?;
    assert!(rule.check()?.is_empty());
    report(&layout, &data, &mut [rule], "")?
  } else {
    let build = || Pieces::new(&layout, &[&module], "", &Default::default(), &Default::default());
    let source = build()?;
    let cuts = [(1..16).map(|i| i * 64 * 50000).collect(), vec![]];
    let cut = source.cut(&data, &cuts, 4096)?;
    copies = cut.rows.iter().map(Vec::len).sum::<usize>();
    plan_ms = start.elapsed().as_millis();
    let replies = std::thread::scope(|scope| {
      let run = |offset| {
        let mut worker = build().unwrap();
        cut
          .plan
          .pieces
          .iter()
          .zip(&cut.rows)
          .skip(offset)
          .step_by(workers)
          .map(|(piece, rows)| worker.work(piece, rows).unwrap())
          .collect::<Vec<_>>()
      };
      let handles: Vec<_> = (0..workers).map(|offset| scope.spawn(move || run(offset))).collect();
      handles.into_iter().flat_map(|handle| handle.join().unwrap()).collect()
    });
    let workers_ms = start.elapsed().as_millis() - plan_ms;
    let joined = source.join(&cut.plan, replies)?;
    if std::env::var_os("PIECE_TIMES").is_some() {
      let join_ms = start.elapsed().as_millis() - plan_ms - workers_ms;
      eprintln!("plan {plan_ms} ms, workers {workers_ms} ms, join {join_ms} ms");
    }
    assert!(!joined.jobs.is_empty());
    joined.report
  };
  let ms = start.elapsed().as_secs_f64() * 1e3;
  for said in [&result, &result["tried"]] {
    assert_eq!(said["stopped"].as_array().unwrap().len(), 0);
    assert_eq!(said["gaps"].as_array().unwrap().len(), 0);
  }
  let rss = fs::read_to_string("/proc/self/status")?
    .lines()
    .find(|s| s.starts_with("VmHWM:"))
    .and_then(|s| s.split_whitespace().nth(1))
    .unwrap_or("0")
    .parse::<u64>()?;
  println!(
    "{ms:.2} {rss} {copies} {plan_ms} {}",
    loxodrome_digest::digest(result.to_string())
  );
  Ok(())
}

fn draw(n: usize, positions: usize, sides: usize) -> String {
  let mut data = String::from(r#"{"crs":"OGC:CRS84","post":["#);
  for i in 0..n {
    if i > 0 {
      data.push(',');
    }
    let mut x = i % 1024 * 50000;
    if i % 10001 == 1 && x > 0 {
      x -= 48000;
    }
    let y = i / 1024 * 50000;
    write!(data, r#"{{"id":"p{i}","geometry":[{x},{y}]}}"#).unwrap();
  }
  data.push_str(r#"],"net":[],"slide":["#);
  if positions > 0 {
    for i in 0..n {
      for j in 0..sides {
        if i > 0 || j > 0 {
          data.push(',');
        }
        write!(data, r#"{{"id":"s{i}-{j}","geometry":["#).unwrap();
        for k in 0..positions {
          if k > 0 {
            data.push(',');
          }
          let x = i % 1024 * 50000 + k * 2000;
          let y = i / 1024 * 50000 + j * if i % 10 == 0 { 8000 } else { 14000 } + ((i + k * 31) * 13929 % 65537) % 500;
          write!(data, "[{x},{y}]").unwrap();
        }
        write!(data, r#"],"posts":["p{i}"]}}"#).unwrap();
      }
    }
  }
  data.push_str("]}");
  data
}
