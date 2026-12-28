//! Optional native diagnostics. Keep clocks and process data out of reports.

use std::time::Instant;

use serde_json::json;

pub(crate) struct Clock {
  start: Instant,
  thread: bool,
  cpu: Option<f64>,
}

impl Clock {
  pub(crate) fn start(thread: bool) -> Self {
    Self {
      start: Instant::now(),
      thread,
      cpu: cpu(thread),
    }
  }

  pub(crate) fn end(&self, stage: &str, rule: Option<&crate::Rule>) {
    let wall = self.start.elapsed().as_secs_f64();
    let processor = self.cpu.zip(cpu(self.thread)).map(|(a, b)| b - a);
    let peak = std::fs::read_to_string("/proc/self/status").ok().and_then(|s| {
      s.lines()
        .find(|line| line.starts_with("VmHWM:"))?
        .split_whitespace()
        .nth(1)?
        .parse::<u64>()
        .ok()
    });
    let mut line = json!({"stage":stage,"rule":null,"wall_s":wall,"cpu_s":processor,"peak_kib":peak});
    if let Some(rule) = rule {
      line["rule"] = rule.id().into();
      line["calls"] = rule.asked().judged.into();
      line["steps"] = rule.running.charged(rule.step_limit).into();
    }
    eprintln!("{line}");
  }
}

#[cfg(all(target_os = "linux", target_pointer_width = "64"))]
fn cpu(thread: bool) -> Option<f64> {
  use std::ffi::{c_int, c_long};
  #[repr(C)]
  struct Timespec {
    sec: c_long,
    nsec: c_long,
  }
  unsafe extern "C" {
    fn clock_gettime(clock: c_int, result: *mut Timespec) -> c_int;
  }
  let mut t = Timespec { sec: 0, nsec: 0 };
  // SAFETY: on 64-bit Linux timespec has two longs. Supply writable storage
  // for CLOCK_THREAD_CPUTIME_ID (3) or CLOCK_PROCESS_CPUTIME_ID (2).
  let status = unsafe { clock_gettime(if thread { 3 } else { 2 }, &mut t) };
  (status == 0).then_some(t.sec as f64 + t.nsec as f64 * 1e-9)
}

#[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
fn cpu(_: bool) -> Option<f64> {
  None
}
