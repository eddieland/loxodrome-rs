//! How much of judging a map is spent in the code of the rules, and how much in the engine and between the two.
//!
//! `inside SCHEMA.json MAP.json ROUNDS MODULE.wasm…`, or `-` for the map to
//! look at the examples instead. Linux on x86-64. Every
//! millisecond of processor time a signal notes which instruction runs. Code
//! that Wasmtime made lies outside of this program, so the address says whose
//! it is. The names of the rest come from `nm`.

use std::ffi::{c_int, c_long, c_void};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;
use std::{fs, process::Command};

use loxodrome_host::{Host, Measures, Rule, open_map, report_open};

const MOST: usize = 1 << 20;
static SEEN: [AtomicUsize; MOST] = [const { AtomicUsize::new(0) }; MOST];
static COUNT: AtomicUsize = AtomicUsize::new(0);

#[repr(C)]
struct Action {
  handler: extern "C" fn(c_int, *mut c_void, *mut c_void),
  mask: [u64; 16],
  flags: c_int,
  restorer: usize,
}
unsafe extern "C" {
  fn sigaction(signal: c_int, new: *const Action, old: *mut c_void) -> c_int;
  fn setitimer(which: c_int, new: *const [c_long; 4], old: *mut c_void) -> c_int;
}

extern "C" fn note(_: c_int, _: *mut c_void, context: *mut c_void) {
  // `ucontext_t` of glibc on x86-64: flags, link and stack, then the registers, of which the 17th is RIP.
  let rip = unsafe { *context.cast::<usize>().add(5 + 16) };
  let at = COUNT.fetch_add(1, Ordering::Relaxed);
  if at < MOST {
    SEEN[at].store(rip, Ordering::Relaxed);
  }
}

fn clock(every_us: c_long) {
  // SAFETY: ITIMER_PROF with two valid timevals.
  assert_eq!(
    unsafe { setitimer(2, &[0, every_us, 0, every_us], std::ptr::null_mut()) },
    0
  );
}

/// Where this program lies in memory, and its functions by address.
fn functions() -> (usize, usize, Vec<(usize, String)>) {
  let exe = std::env::current_exe().unwrap();
  let maps = fs::read_to_string("/proc/self/maps").unwrap();
  let mine = maps.lines().filter(|line| line.ends_with(&*exe.to_string_lossy()));
  let ends: Vec<_> = mine
    .map(|line| {
      let (from, to) = line.split_once(' ').unwrap().0.split_once('-').unwrap();
      [from, to].map(|one| usize::from_str_radix(one, 16).unwrap())
    })
    .collect();
  let base = ends[0][0];
  let nm = Command::new("nm").args(["-C", "-n"]).arg(&exe).output().unwrap();
  let names = String::from_utf8_lossy(&nm.stdout)
    .lines()
    .filter_map(|line| {
      let mut parts = line.splitn(3, ' ');
      let at = usize::from_str_radix(parts.next()?, 16).ok()?;
      let kind = parts.next()?;
      "tTwW"
        .contains(kind)
        .then(|| (at, parts.next().unwrap_or("?").to_owned()))
    })
    .collect();
  (base, ends.last().unwrap()[1], names)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
  let mut args = std::env::args().skip(1);
  let schema = fs::read_to_string(args.next().ok_or("SCHEMA.json")?)?;
  let map = args.next().ok_or("MAP.json")?;
  let examples = map == "-";
  let rounds: usize = args.next().ok_or("ROUNDS")?.parse()?;
  let files: Vec<_> = args.collect();
  let host = Host::new()?;
  let mut measures = Vec::new();
  let mut rules = Vec::new();
  for file in &files {
    let bytes = fs::read(file)?;
    if Measures::are_in(&bytes) {
      measures.push(Measures::new(&host, &schema, &bytes)?);
    } else {
      rules.push((file, bytes));
    }
  }
  let (from, to, names) = functions();
  let action = Action {
    handler: note,
    mask: [0; 16],
    flags: 4 | 0x1000_0000 | 0x0800_0000, // SA_SIGINFO, SA_RESTART, SA_ONSTACK
    restorer: 0,
  };
  // SAFETY: the handler only reads its context and stores into statics.
  assert_eq!(unsafe { sigaction(27, &action, std::ptr::null_mut()) }, 0);
  if !examples {
    open_map(&schema, &fs::read_to_string(map)?)?;
  }
  println!(
    "rule, ms for the map, calls, words of the engine per call, own steps per call, % rule code, % crossing, % engine and report"
  );
  let mut total = [0.0; 4];
  let mut hot = std::collections::BTreeMap::<String, usize>::new();
  for (file, bytes) in rules {
    let mut one = [Rule::new(&host, &schema, &bytes, &measures)?];
    let work = |one: &mut [Rule; 1]| {
      if examples {
        one[0].check().map(|wrong| assert!(wrong.is_empty(), "{wrong:?}"))
      } else {
        report_open(one, "").map(|said| drop(std::hint::black_box(said)))
      }
    };
    work(&mut one)?;
    COUNT.store(0, Ordering::Relaxed);
    let mut times = Vec::new();
    clock(997);
    for _ in 0..rounds {
      let start = Instant::now();
      work(&mut one)?;
      times.push(start.elapsed().as_secs_f64() * 1000.0);
    }
    clock(0);
    times.sort_by(f64::total_cmp);
    let count = COUNT.load(Ordering::Relaxed).min(MOST);
    let (mut own, mut between) = (0, 0);
    for seen in &SEEN[..count] {
      let rip = seen.load(Ordering::Relaxed);
      if !(from..to).contains(&rip) {
        // The C library lies elsewhere too: high addresses that `maps` names.
        if named(rip) {
          *hot.entry("C library".into()).or_default() += 1;
        } else {
          own += 1;
        }
        continue;
      }
      let at = names
        .partition_point(|(start, _)| *start <= rip - from)
        .saturating_sub(1);
      let name = &names[at].1;
      if name.contains("wasmtime") || name.contains("loxodrome_host::running") {
        between += 1;
      }
      *hot.entry(name.clone()).or_default() += 1;
    }
    let asked = one[0].asked();
    let calls = asked.judged.max(1);
    let share = |part: usize| 100.0 * part as f64 / count.max(1) as f64;
    let ms = times[times.len() / 2];
    println!(
      "{file}: {ms:.1} ms, {calls}, {:.1}, {:.0}, {:.1} %, {:.1} %, {:.1} %  ({count} samples)",
      asked.words as f64 / calls as f64,
      asked.own_steps() as f64 / calls as f64,
      share(own),
      share(between),
      share(count - own - between)
    );
    total[0] += ms;
    total[1] += ms * share(own) / 100.0;
    total[2] += ms * share(between) / 100.0;
    total[3] += ms * share(count - own - between) / 100.0;
  }
  println!(
    "all: {:.1} ms, rule code {:.1} %, crossing {:.1} %, engine and report {:.1} %",
    total[0],
    100.0 * total[1] / total[0],
    100.0 * total[2] / total[0],
    100.0 * total[3] / total[0]
  );
  let mut hot: Vec<_> = hot.into_iter().collect();
  hot.sort_by_key(|(_, count)| std::cmp::Reverse(*count));
  for (name, count) in hot.iter().take(40) {
    println!("{count:7} {}", name.chars().take(130).collect::<String>());
  }
  Ok(())
}

/// Whether a file lies at this address: code that Wasmtime made has none.
fn named(rip: usize) -> bool {
  use std::sync::OnceLock;
  static FILES: OnceLock<Vec<[usize; 2]>> = OnceLock::new();
  let files = FILES.get_or_init(|| {
    let maps = fs::read_to_string("/proc/self/maps").unwrap();
    let with_file = maps
      .lines()
      .filter(|line| line.contains('/') || line.contains("[vdso]"));
    with_file
      .map(|line| {
        let (from, to) = line.split_once(' ').unwrap().0.split_once('-').unwrap();
        [from, to].map(|one| usize::from_str_radix(one, 16).unwrap())
      })
      .collect()
  });
  files.iter().any(|[from, to]| (*from..*to).contains(&rip))
}
