//! For a program that looks on while rules run, such as a profiler. Whoever
//! judges has none, and then nothing of this is in the way of a rule.

use wasmtime::{Instance, Linker, Store};

use crate::running::State;

type Done = wasmtime::Result<()>;
pub(crate) type Replay = fn([i32; 2], &mut Store<State>, Instance);

/// What to call, and when. All on the thread of the rule.
#[derive(Clone, Copy)]
pub struct Watch {
  /// Before a module starts, of the rule or of measurements. What it can ask is
  /// in the linker, and another function can take the place of a word: one that
  /// calls [`asked`](crate::asked) first, as the host does.
  pub link: fn(&mut Store<State>, &mut Linker<State>) -> Done,
  /// The rule has started, for a map or an example.
  pub started: fn(&mut Store<State>, Instance) -> Done,
  /// First and second thing numbers before the guest call. The second is
  /// −1 for a single subject.
  pub begin: fn([i32; 2]),
  /// After it: the same two, and what `judge` gave if it did not stop.
  /// Inspect the guest memory before the next call can overwrite it.
  pub end: fn([i32; 2], Option<i32>, &[u8]),
  /// Replay just the failed call in a fresh instance, before its map is closed.
  pub replay: Option<Replay>,
  /// Zero-based declaration index, even when one example has several drawings.
  pub failed_example: fn(usize),
}
