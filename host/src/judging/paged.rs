//! Keep a map that is larger than the free memory in scratch files, for
//! somebody who asks with `LOX_PAGING=always`.
//!
//! Nearly all of a map lies in a few long columns. While a thread pages,
//! [`Paged`] puts each long allocation of that thread in a mapping of a file
//! without a name. The kernel can write those pages out and read them back,
//! where it could only kill a process that holds them as ordinary memory.
//! Nothing else changes: the engine sees the same slices, so it gives the same
//! answers. At the end of the run whatever is left moves back into memory.
//!
//! Many small allocations stay in memory. The general JSON reader makes one
//! or more for each row, so a map that needs it can still run out.
//!
//! Linux on 64 bits only. Elsewhere [`Paged`] is the system's allocator.

use std::alloc::{GlobalAlloc, Layout, System};
use std::marker::PhantomData;
use std::path::{Path, PathBuf};

/// The files took 3 times the size of the map at their peak, since a column
/// that is full reserves twice its size.
const TIMES_ON_DISK: u64 = 4;

/// Install this in a program that calls [`crate::judging::command`], or
/// `LOX_PAGING=always` has no effect there. It costs a comparison for each
/// allocation as long as nothing is paged.
///
/// ```
/// use loxodrome_host::judging::paged::Paged;
///
/// #[global_allocator]
/// static MEMORY: Paged = Paged;
/// ```
pub struct Paged;

/// While this lives, long allocations of this thread go to files. It cannot
/// go to another thread. The caller sees to it that by its end no other thread
/// uses a block that this one allocated meanwhile.
pub(crate) struct Paging(PhantomData<*const ()>);

impl Paging {
  /// Whether a part had to stay in memory after all.
  pub fn is_full(&self) -> bool {
    files::is_full()
  }
}

impl Drop for Paging {
  fn drop(&mut self) {
    files::end();
  }
}

/// Whether somebody wants to page.
pub(crate) fn is_asked() -> Result<bool, String> {
  match std::env::var_os("LOX_PAGING").unwrap_or_default().to_str() {
    Some("always") => Ok(true),
    Some("" | "never") => Ok(false),
    _ => Err("LOX_PAGING is always or never".into()),
  }
}

/// Start for this map, in the folder of `--spill` or in a usual one.
///
/// # Errors
/// Says why all stays in memory. The run can go on.
pub(crate) fn begin(map: &str, spill: Option<&Path>) -> Result<Paging, String> {
  // A pipe does not say how long it is.
  let size = std::fs::metadata(map).map_or(0, |about| about.len());
  let need = size.saturating_mul(TIMES_ON_DISK).max(1);
  files::check()?;
  let usual = [std::env::temp_dir(), PathBuf::from("/var/tmp")];
  let folders = spill.into_iter().chain(usual.iter().map(PathBuf::as_path));
  let mut why = Vec::new();
  for dir in folders {
    match files::begin(dir, need) {
      Ok(()) => return Ok(Paging(PhantomData)),
      Err(error) => why.push(format!("{} {error}", dir.display())),
    }
  }
  why.dedup();
  Err(format!("{}. Set TMPDIR or --spill DIR", why.join(", ")))
}

#[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
mod files {
  use std::path::Path;

  pub fn check() -> Result<(), String> {
    Err("only Linux on 64 bits can page".into())
  }
  pub fn begin(_: &Path, _: u64) -> Result<(), String> {
    check()
  }
  pub fn is_full() -> bool {
    false
  }
  pub fn end() {}
}

#[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
// SAFETY: the system's allocator does all of it.
unsafe impl GlobalAlloc for Paged {
  unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
    unsafe { System.alloc(layout) }
  }
  unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
    unsafe { System.alloc_zeroed(layout) }
  }
  unsafe fn dealloc(&self, at: *mut u8, layout: Layout) {
    unsafe { System.dealloc(at, layout) }
  }
  unsafe fn realloc(&self, at: *mut u8, layout: Layout, size: usize) -> *mut u8 {
    unsafe { System.realloc(at, layout, size) }
  }
}

#[cfg(all(target_os = "linux", target_pointer_width = "64"))]
mod files {
  use std::cell::Cell;
  use std::ffi::{CString, c_int};
  use std::os::unix::ffi::OsStrExt;
  use std::ptr::null_mut;
  use std::sync::atomic::Ordering::{AcqRel, Acquire, Relaxed, Release};
  use std::sync::atomic::{AtomicBool, AtomicI32, AtomicUsize};

  use super::{GlobalAlloc, Layout, Paged, Path, System};

  /// Shorter ones stay in memory. A column grows past this soon.
  const LONG: usize = 1 << 20;
  const PAGE: usize = 4096;

  /// What a thread does with its long allocations.
  #[derive(Clone, Copy)]
  struct Run {
    /// Where files go, [`NOWHERE`] or [`ASKING`].
    folder: c_int,
    /// Never zero in a run that pages.
    number: usize,
    is_full: bool,
  }
  const NOWHERE: c_int = -1;
  /// The next long allocation proves that [`Paged`] is installed.
  const ASKING: c_int = -2;
  const IDLE: Run = Run {
    folder: NOWHERE,
    number: 0,
    is_full: false,
  };
  thread_local! {
    // Without a destructor, so an allocator can read it at any time.
    static RUN: Cell<Run> = const { Cell::new(IDLE) };
  }
  static RUNS: AtomicUsize = AtomicUsize::new(0);

  /// One mapping. Whoever owns the block owns its slot, so only the claim of a
  /// free slot can meet another thread. There is no lock that a forked child
  /// could find closed for ever.
  struct Slot {
    /// [`FREE`], [`TAKEN`] or the address.
    at: AtomicUsize,
    size: AtomicUsize,
    /// All of this file is the mapping. −1 after it moved into memory.
    file: AtomicI32,
    run: AtomicUsize,
  }
  const FREE: usize = 0;
  const TAKEN: usize = 1;

  // An allocator cannot allocate its own books. A map has some dozens of
  // columns. What finds no place here stays in memory.
  static SLOTS: [Slot; 1024] = [const {
    Slot {
      at: AtomicUsize::new(FREE),
      size: AtomicUsize::new(0),
      file: AtomicI32::new(-1),
      run: AtomicUsize::new(0),
    }
  }; 1024];
  /// How many are not free. Without any, a look into the books is needless.
  static HELD: AtomicUsize = AtomicUsize::new(0);

  fn slot_of(at: *mut u8) -> Option<&'static Slot> {
    // Only an address at the start of a page can be a mapping.
    if !(at as usize).is_multiple_of(PAGE) || HELD.load(Relaxed) == 0 {
      return None;
    }
    SLOTS.iter().find(|slot| slot.at.load(Acquire) == at as usize)
  }

  impl Slot {
    fn claim() -> Option<&'static Self> {
      let free = |slot: &&Self| slot.at.compare_exchange(FREE, TAKEN, AcqRel, Relaxed).is_ok();
      let slot = SLOTS.iter().find(free)?;
      HELD.fetch_add(1, Relaxed);
      Some(slot)
    }

    fn release(&self) {
      self.at.store(FREE, Release);
      HELD.fetch_sub(1, Relaxed);
    }

    /// The system can give an address to another thread as soon as it is
    /// unmapped. Withdraw it from the books before that.
    fn give_back(&self) {
      let at = self.at.swap(TAKEN, AcqRel);
      // SAFETY: the owner of the block gives up the whole mapping.
      unsafe {
        libc::munmap(at as *mut _, self.size.load(Relaxed));
        close(self.file.swap(-1, Relaxed));
      }
      self.release();
    }

    /// Move page tables and no bytes. Null leaves the old mapping as it was.
    fn resize(&self, size: usize) -> *mut u8 {
      let size = size.next_multiple_of(PAGE);
      let (old, file) = (self.size.load(Relaxed), self.file.load(Relaxed));
      // SAFETY: a live mapping, of all of its file if it has one. The file
      // grows before the mapping and shrinks after it.
      unsafe {
        if file >= 0 && size > old && libc::fallocate(file, 0, 0, size as i64) != 0 {
          return null_mut();
        }
        let at = self.at.swap(TAKEN, AcqRel);
        let new = libc::mremap(at as *mut _, old, size, libc::MREMAP_MAYMOVE);
        if new == libc::MAP_FAILED {
          self.at.store(at, Release);
          return null_mut();
        }
        if file >= 0 && size < old {
          libc::ftruncate(file, size as i64);
        }
        self.size.store(size, Relaxed);
        self.at.store(new as usize, Release);
        new.cast()
      }
    }

    /// Put ordinary memory with the same bytes at the same address. A forked
    /// child then has its own copy like of any other memory.
    fn move_home(&self) {
      let (at, size) = (self.at.load(Acquire) as *mut _, self.size.load(Relaxed));
      let file = self.file.load(Relaxed);
      self.run.store(0, Relaxed);
      let access = libc::PROT_READ | libc::PROT_WRITE;
      // SAFETY: the run is over and only this thread uses its blocks. Each
      // remapping replaces the whole old mapping at once.
      unsafe {
        let flags = libc::MAP_PRIVATE | libc::MAP_ANONYMOUS;
        let copy = libc::mmap(null_mut(), size, access, flags, -1, 0);
        if copy == libc::MAP_FAILED {
          // No memory for it now. Pages stay on the disk until a write, which
          // then copies them. Nobody else can change them there.
          let flags = libc::MAP_PRIVATE | libc::MAP_FIXED;
          if libc::mmap(at, size, access, flags, file, 0) == libc::MAP_FAILED {
            libc::abort();
          }
        } else {
          std::ptr::copy_nonoverlapping(at.cast::<u8>(), copy.cast(), size);
          let flags = libc::MREMAP_MAYMOVE | libc::MREMAP_FIXED;
          if libc::mremap(copy, size, size, flags, at) == libc::MAP_FAILED {
            libc::abort();
          }
        }
        // Only now, or a child forked meanwhile would expect the memory.
        self.file.store(-1, Relaxed);
        close(file);
      }
    }
  }

  unsafe fn close(file: c_int) {
    if file >= 0 {
      unsafe { libc::close(file) };
    }
  }

  /// A new file and all of it as memory, full of zeros. Null if there is no
  /// room, for the caller to use memory instead.
  fn take(size: usize) -> *mut u8 {
    let mut run = RUN.get();
    if run.folder < 0 {
      if run.folder == ASKING {
        RUN.set(IDLE);
      }
      return null_mut();
    }
    let size = size.next_multiple_of(PAGE);
    if let Some(slot) = Slot::claim() {
      // SAFETY: nobody else knows the file or its mapping. Each failure closes
      // the file.
      unsafe {
        let flags = libc::O_TMPFILE | libc::O_RDWR | libc::O_CLOEXEC;
        let file = libc::openat(run.folder, c".".as_ptr(), flags, 0o600);
        // Reserve the blocks now. A write to a page without one would end the
        // process when the disk is full.
        if file >= 0 && libc::fallocate(file, 0, 0, size as i64) == 0 {
          let access = libc::PROT_READ | libc::PROT_WRITE;
          let at = libc::mmap(null_mut(), size, access, libc::MAP_SHARED, file, 0);
          if at != libc::MAP_FAILED {
            // A child that another thread forks meanwhile must not write into
            // the columns of its parent. It has no use for them.
            libc::madvise(at, size, libc::MADV_DONTFORK);
            slot.size.store(size, Relaxed);
            slot.file.store(file, Relaxed);
            slot.run.store(run.number, Relaxed);
            slot.at.store(at as usize, Release);
            return at.cast();
          }
        }
        close(file);
      }
      slot.release();
    }
    run.is_full = true;
    RUN.set(run);
    null_mut()
  }

  fn is_long(layout: Layout) -> bool {
    layout.size() >= LONG && layout.align() <= PAGE && RUN.get().folder != NOWHERE
  }

  // SAFETY: each block comes from the system or is a mapping in the books, and
  // the books decide which of the two takes it back. A mapping starts at a
  // page, is at least as long as asked and starts with zeros. Nothing here
  // allocates, unwinds or waits.
  unsafe impl GlobalAlloc for Paged {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
      if is_long(layout) {
        let at = take(layout.size());
        if !at.is_null() {
          return at;
        }
      }
      unsafe { System.alloc(layout) }
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
      if is_long(layout) {
        let at = take(layout.size());
        if !at.is_null() {
          return at;
        }
      }
      unsafe { System.alloc_zeroed(layout) }
    }

    unsafe fn dealloc(&self, at: *mut u8, layout: Layout) {
      match slot_of(at) {
        Some(slot) => slot.give_back(),
        None => unsafe { System.dealloc(at, layout) },
      }
    }

    unsafe fn realloc(&self, at: *mut u8, layout: Layout, size: usize) -> *mut u8 {
      // SAFETY: the caller promises a valid layout for the new size.
      let wanted = unsafe { Layout::from_size_align_unchecked(size, layout.align()) };
      let mut fits = true;
      match slot_of(at) {
        // An earlier run left it in memory. Let it grow in a file again.
        Some(slot) if slot.file.load(Relaxed) < 0 && is_long(wanted) => {}
        Some(slot) => {
          let new = slot.resize(size);
          if !new.is_null() {
            return new;
          }
          fits = false;
          RUN.set(Run {
            is_full: true,
            ..RUN.get()
          });
        }
        None if is_long(wanted) => {}
        None => return unsafe { System.realloc(at, layout, size) },
      }
      // Between memory and a file, in either direction.
      unsafe {
        let new = if fits { self.alloc(wanted) } else { System.alloc(wanted) };
        if !new.is_null() {
          std::ptr::copy_nonoverlapping(at, new, layout.size().min(size));
          self.dealloc(at, layout);
        }
        new
      }
    }
  }

  /// What no folder can mend.
  pub fn check() -> Result<(), String> {
    RUN.set(Run { folder: ASKING, ..IDLE });
    drop(std::hint::black_box(Vec::<u8>::with_capacity(LONG)));
    if RUN.replace(IDLE).folder == ASKING {
      return Err("this program was built without the allocator for it".into());
    }
    let mut limit = libc::rlimit {
      rlim_cur: 0,
      rlim_max: 0,
    };
    // SAFETY: it writes one struct. A file past this limit ends the process.
    let known = unsafe { libc::getrlimit(libc::RLIMIT_FSIZE, &raw mut limit) } == 0;
    if !known || limit.rlim_cur != libc::RLIM_INFINITY {
      return Err("this process has a limit for the size of a file (ulimit -f)".into());
    }
    Ok(())
  }

  /// Whether a write to a reserved block always has a place. These two write
  /// in place. Btrfs and others look for a new block each time, and an overlay
  /// does not say what lies below it. There a full disk would end the process.
  fn keeps_reserved(kind: i64) -> bool {
    const EXT4: i64 = 0xEF53;
    const XFS: i64 = 0x5846_5342;
    [EXT4, XFS].contains(&kind)
  }

  pub fn begin(dir: &Path, need: u64) -> Result<(), String> {
    let name = CString::new(dir.as_os_str().as_bytes()).map_err(|_| "has no valid name")?;
    // SAFETY: `name` ends in zero, and `about` is as large as statfs writes.
    let folder = unsafe {
      let mut about: libc::statfs = std::mem::zeroed();
      if libc::statfs(name.as_ptr(), &raw mut about) != 0 {
        return Err("is not there".into());
      }
      if !keeps_reserved(about.f_type as i64) {
        return Err("is not on ext4 or xfs".into());
      }
      if about.f_bavail.saturating_mul(about.f_bsize as u64) < need {
        return Err(format!("has less than {} MiB free", need.div_ceil(1 << 20)));
      }
      libc::open(name.as_ptr(), libc::O_PATH | libc::O_DIRECTORY | libc::O_CLOEXEC)
    };
    if folder < 0 {
      return Err("is no folder".into());
    }
    watch_forks();
    RUN.set(Run {
      folder,
      number: RUNS.fetch_add(1, Relaxed) + 1,
      is_full: false,
    });
    drop(std::hint::black_box(Vec::<u8>::with_capacity(LONG)));
    if is_full() {
      end();
      return Err("takes no such files".into());
    }
    Ok(())
  }

  pub fn is_full() -> bool {
    RUN.get().is_full
  }

  /// In a child that another thread forked during a run. It did not get the
  /// mappings, so their addresses can belong to anything there. Its copies of
  /// the files would keep the disk full after the parent is done.
  extern "C" fn forget() {
    for slot in &SLOTS {
      if slot.at.load(Acquire) > TAKEN && slot.file.load(Relaxed) >= 0 {
        // SAFETY: no thread of this process uses the file.
        unsafe { close(slot.file.swap(-1, Relaxed)) };
        slot.release();
      }
    }
  }

  fn watch_forks() {
    static IS_WATCHED: AtomicBool = AtomicBool::new(false);
    // Twice does no harm, where a lock could stay closed in a child.
    if !IS_WATCHED.load(Acquire) {
      // SAFETY: `forget` only reads atomics and closes files.
      unsafe { libc::pthread_atfork(None, None, Some(forget)) };
      IS_WATCHED.store(true, Release);
    }
  }

  /// Leave no block of this run in a file. Thread-local buffers of the engine
  /// live on for the next run, or for a child that the process forks.
  pub fn end() {
    let run = RUN.replace(IDLE);
    for slot in &SLOTS {
      if slot.at.load(Acquire) > TAKEN && slot.run.load(Relaxed) == run.number {
        slot.move_home();
      }
    }
    // SAFETY: `begin` opened it for this run.
    unsafe { close(run.folder) };
  }

  #[cfg(test)]
  mod tests;
}
