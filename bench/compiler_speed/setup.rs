//! What the native host does before it reads a map, part by part and for each
//! way to set up Wasmtime. No Python and no files between the clocks.
//!
//! `setup SCHEMA.json ROUNDS MODULE.wasm…`, measurements included.

use std::fs;
use std::time::Instant;

use loxodrome_host::{Host, Measures, Rule};
use wasmtime::{Config, Engine, Module, OptLevel, Strategy};

fn median(mut all: Vec<f64>) -> (f64, f64) {
  all.sort_by(f64::total_cmp);
  let middle = all[all.len() / 2];
  let mut off: Vec<_> = all.iter().map(|one| (one - middle).abs()).collect();
  off.sort_by(f64::total_cmp);
  (middle, off[off.len() / 2])
}

fn timed<T>(rounds: usize, mut work: impl FnMut() -> T) -> (f64, f64) {
  std::hint::black_box(work());
  median(
    (0..rounds)
      .map(|_| {
        let start = Instant::now();
        std::hint::black_box(work());
        start.elapsed().as_secs_f64() * 1000.0
      })
      .collect(),
  )
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
  let mut args = std::env::args().skip(1);
  let schema = fs::read_to_string(args.next().ok_or("SCHEMA.json")?)?;
  let rounds: usize = args.next().ok_or("ROUNDS")?.parse()?;
  let files: Vec<Vec<u8>> = args.map(fs::read).collect::<Result<_, _>>()?;
  let bytes: usize = files.iter().map(Vec::len).sum();
  println!("{} modules, {bytes} bytes", files.len());

  let mut settings = Vec::new();
  for (name, strategy, level) in [
    ("cranelift, speed (today)", Strategy::Cranelift, OptLevel::Speed),
    ("cranelift, speed and size", Strategy::Cranelift, OptLevel::SpeedAndSize),
    ("cranelift, no optimisation", Strategy::Cranelift, OptLevel::None),
    ("winch", Strategy::Winch, OptLevel::None),
  ] {
    let mut config = Config::new();
    config
      .consume_fuel(true)
      .wasm_backtrace_max_frames(None)
      .strategy(strategy);
    if strategy != Strategy::Winch {
      config.cranelift_opt_level(level);
    }
    settings.push((name, Engine::new(&config)));
  }
  for (name, engine) in settings {
    let engine = match engine {
      Ok(engine) => engine,
      Err(why) => {
        println!("{name}: {why:#}");
        continue;
      }
    };
    let made: Result<Vec<_>, _> = files.iter().map(|one| Module::new(&engine, one)).collect();
    let made = match made {
      Ok(made) => made,
      Err(why) => {
        println!("{name}: {why:#}");
        continue;
      }
    };
    let (ms, off) = timed(rounds, || {
      files
        .iter()
        .map(|one| Module::new(&engine, one).unwrap())
        .collect::<Vec<_>>()
    });
    let kept: Vec<_> = made.iter().map(|one| one.serialize().unwrap()).collect();
    // SAFETY: these bytes came out of `serialize` two lines above.
    let (load, load_off) = timed(rounds, || {
      kept
        .iter()
        .map(|one| unsafe { Module::deserialize(&engine, one).unwrap() })
        .collect::<Vec<_>>()
    });
    println!(
      "{name}: compile {ms:.2} ± {off:.2} ms, {} bytes kept, load those {load:.2} ± {load_off:.2} ms",
      kept.iter().map(Vec::len).sum::<usize>()
    );
  }

  let host = Host::new()?;
  let engine = host.engine();
  let two = timed(rounds, || {
    std::thread::scope(|scope| {
      let halves = [0, 1].map(|half| {
        let files = &files;
        scope.spawn(move || {
          let mine = files.iter().skip(half).step_by(2);
          mine.map(|one| Module::new(engine, one).unwrap()).collect::<Vec<_>>()
        })
      });
      halves.map(|one| one.join().unwrap())
    })
  });
  println!("cranelift, speed, two threads: {:.2} ± {:.2} ms", two.0, two.1);

  let (measures, rules): (Vec<_>, Vec<_>) = files.iter().partition(|one| Measures::are_in(one));
  let measures: Vec<_> = measures
    .iter()
    .map(|one| Measures::new(&host, &schema, one))
    .collect::<Result<_, _>>()?;
  let open = timed(rounds, || {
    let all = rules
      .iter()
      .map(|one| Rule::new(&host, &schema, one, &measures).unwrap());
    all.collect::<Vec<_>>()
  });
  println!("Rule::new, compile included: {:.2} ± {:.2} ms", open.0, open.1);
  let mut open: Vec<_> = rules
    .iter()
    .map(|one| Rule::new(&host, &schema, one, &measures).unwrap())
    .collect();
  let lay = timed(rounds, || {
    for rule in &mut open {
      let _ = rule.lay(&schema, "", "");
    }
  });
  println!("Rule::lay: {:.2} ± {:.2} ms", lay.0, lay.1);
  let mut slow = Vec::new();
  for rule in &mut open {
    let one = timed(rounds, || rule.check().map(|wrong| wrong.len()));
    slow.push((one.0, rule.id().to_owned()));
  }
  slow.sort_by(|a, b| b.0.total_cmp(&a.0));
  let all: f64 = slow.iter().map(|one| one.0).sum();
  println!(
    "Rule::check, the examples: {all:.2} ms, slowest {:?}",
    &slow[..slow.len().min(3)]
  );
  Ok(())
}
