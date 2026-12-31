//! Keep a map that is larger than the free memory in scratch files.
//!
//! Nearly all of a map lies in a few long columns. While a [`Paging`] lives,
//! [`Paged`] puts each long allocation in a mapping of a file without a name.
//! The kernel can write those pages out and read them back, where it could
//! only kill a process that holds them as ordinary memory. Nothing else
//! changes: the engine sees the same slices, so it gives the same answers.
//!
//! Many small allocations stay in memory. The general JSON reader makes one
//! or more for each row, so a map that needs it can still run out.
//!
//! Linux on 64 bits only. Elsewhere [`Paged`] is the system's allocator.

use std::alloc::{GlobalAlloc, Layout, System};
use std::path::{Path, PathBuf};

/// Reading a map and its indices took 2.2 to 2.5 times the size of its file.
const TIMES: u64 = 3;
/// The files took 3 times as much at their peak, since a column that is full
/// reserves twice its size.
const TIMES_ON_DISK: u64 = 4;

/// Install this with `#[global_allocator]`. It costs one comparison for each
/// allocation until a [`Paging`] begins.
///
/// ```
/// use loxodrome_host::judging::paged::{Paged, begin};
///
/// #[global_allocator]
/// static MEMORY: Paged = Paged;
///
/// // `None` where the folder cannot hold such files. Then all stays in memory.
/// let paging = begin(&std::env::temp_dir());
/// let long = vec![7_u8; 4 << 20];
/// drop(paging);
/// assert!(long.iter().all(|&one| one == 7));
/// ```
pub struct Paged;

/// While this lives, long allocations of the whole process go to files. Those
/// made meanwhile stay valid afterwards.
#[derive(Debug)]
pub struct Paging {
  /// Where the files are. They have no name there and vanish with the process.
  pub dir: PathBuf,
}

/// Start paging to a folder. `None` if [`Paged`] is not installed, or if the
/// folder is itself in memory or cannot reserve space for a file.
pub fn begin(dir: &Path) -> Option<Paging> {
  files::begin(dir).then(|| Paging { dir: dir.into() })
}

impl Drop for Paging {
  fn drop(&mut self) {
    files::end();
  }
}

/// Page if this file may not fit into the free memory. `LOX_PAGING` can be
/// `always` or `never`.
pub(crate) fn for_map(file: &str, spill: Option<&Path>) -> Result<Option<Paging>, String> {
  // A pipe does not say how long it is. It costs little to be ready.
  let size = std::fs::metadata(file)
    .ok()
    .filter(std::fs::Metadata::is_file)
    .map(|m| m.len());
  let asked = std::env::var_os("LOX_PAGING").unwrap_or_default();
  let wanted = match asked.to_str() {
    Some("always") => true,
    Some("never") => return Ok(None),
    Some("") => files::room().is_some_and(|room| size.is_none_or(|size| size.saturating_mul(TIMES) > room)),
    _ => return Err("LOX_PAGING is always, never or empty".into()),
  };
  if !wanted {
    return Ok(None);
  }
  let need = size.unwrap_or_default().saturating_mul(TIMES_ON_DISK);
  let usual = [std::env::temp_dir(), "/var/tmp".into()];
  let paging = spill
    .into_iter()
    .chain(usual.iter().map(PathBuf::as_path))
    .filter(|dir| files::free(dir) >= need.max(1))
    .find_map(begin);
  // Say nothing of a pipe, which is most often a small one.
  if size.is_some() || !asked.is_empty() {
    match &paging {
      Some(paging) => eprintln!(
        "The map may not fit into the free memory. Keeping it in scratch files in {}.",
        paging.dir.display()
      ),
      None => eprintln!(
        "The map may not fit into the free memory, and no scratch folder can hold {} MiB. Give one on a local disk with --spill DIR.",
        need.div_ceil(1 << 20)
      ),
    }
  }
  Ok(paging)
}

#[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
mod files {
  use std::path::Path;

  pub fn begin(_: &Path) -> bool {
    false
  }
  pub fn end() {}
  pub fn free(_: &Path) -> u64 {
    0
  }
  pub fn room() -> Option<u64> {
    None
  }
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
  use std::ffi::{CString, c_int};
  use std::os::unix::ffi::OsStrExt;
  use std::ptr::null_mut;
  use std::sync::atomic::AtomicBool;
  use std::sync::atomic::Ordering::SeqCst;
  use std::sync::{Mutex, MutexGuard, PoisonError};

  use super::{GlobalAlloc, Layout, Paged, Path, System};

  /// Shorter ones stay in memory. A column grows past this soon.
  const LONG: usize = 1 << 20;
  const PAGE: usize = 4096;

  /// One mapping, and the file that it is all of.
  #[derive(Clone, Copy)]
  struct Held {
    at: usize,
    size: usize,
    file: c_int,
  }
  const FREE: Held = Held {
    at: 0,
    size: 0,
    file: -1,
  };

  // An allocator cannot allocate its own books. A map has some dozens of
  // columns. What finds no place here stays in memory.
  struct Books {
    folder: c_int,
    /// Runs that page at the same time. They share the folder of the first.
    runs: usize,
    warned: bool,
    held: [Held; 1024],
  }
  static BOOKS: Mutex<Books> = Mutex::new(Books {
    folder: -1,
    runs: 0,
    warned: false,
    held: [FREE; 1024],
  });
  /// Whether new allocations go to files, and whether any ever did.
  static ON: AtomicBool = AtomicBool::new(false);
  static USED: AtomicBool = AtomicBool::new(false);

  fn books() -> MutexGuard<'static, Books> {
    BOOKS.lock().unwrap_or_else(PoisonError::into_inner)
  }

  impl Books {
    fn find(&mut self, at: *mut u8) -> Option<&mut Held> {
      self.held.iter_mut().find(|one| one.at == at as usize)
    }

    /// Null if the folder has no room, for the caller to use memory instead.
    fn take(&mut self, size: usize) -> *mut u8 {
      let size = size.next_multiple_of(PAGE);
      let Some(slot) = self.held.iter_mut().find(|one| one.at == 0) else {
        return null_mut();
      };
      // SAFETY: a new file and a mapping of all of it, which nobody else
      // knows. Each failure closes the file.
      let at = unsafe {
        let flags = libc::O_TMPFILE | libc::O_RDWR | libc::O_CLOEXEC;
        let file = libc::openat(self.folder, c".".as_ptr(), flags, 0o600);
        if file < 0 {
          self.warn();
          return null_mut();
        }
        // Reserve the blocks now. A write to a page without one would end the
        // process when the disk is full.
        let mut at = libc::MAP_FAILED;
        if libc::fallocate(file, 0, 0, size as i64) == 0 {
          let access = libc::PROT_READ | libc::PROT_WRITE;
          at = libc::mmap(null_mut(), size, access, libc::MAP_SHARED, file, 0);
        }
        if at == libc::MAP_FAILED {
          libc::close(file);
          self.warn();
          return null_mut();
        }
        // A forked child would write into the columns of its parent.
        libc::madvise(at, size, libc::MADV_DONTFORK);
        *slot = Held {
          at: at as usize,
          size,
          file,
        };
        at
      };
      at.cast()
    }

    /// Move page tables and no bytes. Null leaves the old mapping as it was.
    fn resize(&mut self, at: *mut u8, size: usize) -> *mut u8 {
      let size = size.next_multiple_of(PAGE);
      let Some(one) = self.find(at) else { return null_mut() };
      // SAFETY: `one` is a live mapping of all of its file. The file grows
      // before the mapping and shrinks after it.
      let new = unsafe {
        if size > one.size && libc::fallocate(one.file, 0, 0, size as i64) != 0 {
          self.warn();
          return null_mut();
        }
        let new = libc::mremap(at.cast(), one.size, size, libc::MREMAP_MAYMOVE);
        if new == libc::MAP_FAILED {
          self.warn();
          return null_mut();
        }
        if size < one.size {
          libc::ftruncate(one.file, size as i64);
        }
        new
      };
      (one.at, one.size) = (new as usize, size);
      new.cast()
    }

    /// Whether it was one of these.
    fn give_back(&mut self, at: *mut u8) -> bool {
      let Some(slot) = self.find(at) else { return false };
      let one = std::mem::replace(slot, FREE);
      // SAFETY: the caller gives up the whole mapping.
      unsafe {
        libc::munmap(at.cast(), one.size);
        libc::close(one.file);
      }
      true
    }

    /// Once, and without allocating.
    fn warn(&mut self) {
      if !std::mem::replace(&mut self.warned, true) {
        let text = b"The scratch folder is full or refused a file. Keeping the rest in memory.\n";
        // SAFETY: the pointer and the length are of one constant.
        unsafe { libc::write(2, text.as_ptr().cast(), text.len()) };
      }
    }
  }

  fn is_long(layout: Layout) -> bool {
    layout.size() >= LONG && layout.align() <= PAGE && ON.load(SeqCst)
  }

  /// Only an address at the start of a page can be a mapping.
  fn may_be_held(at: *mut u8) -> bool {
    (at as usize).is_multiple_of(PAGE) && USED.load(SeqCst)
  }

  // SAFETY: each block comes from the system or is a mapping in the books, and
  // the books decide which of the two takes it back. A mapping starts at a
  // page, is at least as long as asked and starts with zeros. No method
  // unwinds: a poisoned lock is still used.
  unsafe impl GlobalAlloc for Paged {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
      if is_long(layout) {
        let at = books().take(layout.size());
        if !at.is_null() {
          return at;
        }
      }
      unsafe { System.alloc(layout) }
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
      if is_long(layout) {
        let at = books().take(layout.size());
        if !at.is_null() {
          return at;
        }
      }
      unsafe { System.alloc_zeroed(layout) }
    }

    unsafe fn dealloc(&self, at: *mut u8, layout: Layout) {
      if !(may_be_held(at) && books().give_back(at)) {
        unsafe { System.dealloc(at, layout) }
      }
    }

    unsafe fn realloc(&self, at: *mut u8, layout: Layout, size: usize) -> *mut u8 {
      // SAFETY: the caller promises a valid layout for the new size.
      let wanted = unsafe { Layout::from_size_align_unchecked(size, layout.align()) };
      let held = may_be_held(at) && books().find(at).is_some();
      if held {
        let new = books().resize(at, size);
        if !new.is_null() {
          return new;
        }
      } else if !is_long(wanted) {
        return unsafe { System.realloc(at, layout, size) };
      }
      // Between memory and a file, in either direction.
      unsafe {
        let new = if held { System.alloc(wanted) } else { self.alloc(wanted) };
        if !new.is_null() {
          std::ptr::copy_nonoverlapping(at, new, layout.size().min(size));
          self.dealloc(at, layout);
        }
        new
      }
    }
  }

  pub fn begin(dir: &Path) -> bool {
    let Ok(name) = CString::new(dir.as_os_str().as_bytes()) else {
      return false;
    };
    let mut all = books();
    if all.runs > 0 {
      all.runs += 1;
      return true;
    }
    // SAFETY: `name` ends in zero, and `about` is as large as statfs writes.
    let (folder, in_memory) = unsafe {
      let mut about: libc::statfs = std::mem::zeroed();
      let known = libc::statfs(name.as_ptr(), &raw mut about) == 0;
      let flags = libc::O_PATH | libc::O_DIRECTORY | libc::O_CLOEXEC;
      let in_memory = !known || [0x0102_1994, 0x8584_58f6].contains(&(about.f_type as i64));
      (libc::open(name.as_ptr(), flags), in_memory)
    };
    if folder < 0 {
      return false;
    }
    (all.folder, all.warned) = (folder, true);
    drop(all);
    USED.store(true, SeqCst);
    ON.store(!in_memory, SeqCst);
    // One long allocation says whether this is the allocator of the process
    // and whether the folder takes such files.
    let trial: Vec<u8> = std::hint::black_box(Vec::with_capacity(LONG));
    let works = books().find(trial.as_ptr().cast_mut()).is_some();
    drop(trial);
    if !works {
      end();
      return false;
    }
    let mut all = books();
    (all.runs, all.warned) = (1, false);
    true
  }

  pub fn end() {
    let mut all = books();
    all.runs = all.runs.saturating_sub(1);
    if all.runs == 0 {
      ON.store(false, SeqCst);
      // SAFETY: `begin` opened it, and no run is left that uses it.
      unsafe { libc::close(all.folder) };
      all.folder = -1;
    }
  }

  /// Bytes that a folder still takes from this user.
  pub fn free(dir: &Path) -> u64 {
    let Ok(name) = CString::new(dir.as_os_str().as_bytes()) else {
      return 0;
    };
    // SAFETY: as in `begin`.
    unsafe {
      let mut about: libc::statvfs = std::mem::zeroed();
      if libc::statvfs(name.as_ptr(), &raw mut about) != 0 {
        return 0;
      }
      about.f_bavail.saturating_mul(about.f_frsize)
    }
  }

  /// Memory that this process can still take without swapping.
  pub fn room() -> Option<u64> {
    let read = |name| std::fs::read_to_string(name).ok();
    let machine = field(&read("/proc/meminfo")?, "MemAvailable:")? * 1024;
    let own = read("/proc/self/cgroup").unwrap_or_default();
    Some(machine.min(in_group(Path::new("/sys/fs/cgroup"), &own)))
  }

  fn field(text: &str, name: &str) -> Option<u64> {
    let mut words = text
      .lines()
      .find_map(|line| line.strip_prefix(name))?
      .split_whitespace();
    words.next()?.parse().ok()
  }

  /// What the limits of a container leave, in either version of cgroups. Each
  /// folder above can have a lower limit. A container often sees only the top.
  fn in_group(root: &Path, own: &str) -> u64 {
    let mut room = u64::MAX;
    for line in own.lines() {
      let mut parts = line.splitn(3, ':').skip(1);
      let (Some(which), Some(path)) = (parts.next(), parts.next()) else {
        continue;
      };
      let (base, limit, used, cached) = if which.is_empty() {
        (root.to_path_buf(), "memory.max", "memory.current", "inactive_file ")
      } else if which.split(',').any(|one| one == "memory") {
        let names = ("memory.limit_in_bytes", "memory.usage_in_bytes", "total_inactive_file ");
        (root.join("memory"), names.0, names.1, names.2)
      } else {
        continue;
      };
      for group in Path::new(path.trim_start_matches('/')).ancestors() {
        let read = |name| std::fs::read_to_string(base.join(group).join(name)).unwrap_or_default();
        let number = |name| read(name).trim().parse::<u64>().ok();
        if let (Some(limit), Some(used)) = (number(limit), number(used)) {
          // The kernel drops file pages that nobody used lately.
          let cached = field(&read("memory.stat"), cached).unwrap_or_default();
          room = room.min(limit.saturating_sub(used.saturating_sub(cached)));
        }
      }
    }
    room
  }

  #[test]
  fn the_lowest_limit_above_a_process_counts_in_both_versions() {
    let root = std::env::temp_dir().join(format!("lox-groups-{}", std::process::id()));
    let put = |group: &str, files: &[(&str, &str)]| {
      let dir = root.join(group);
      std::fs::create_dir_all(&dir).unwrap();
      for (name, text) in files {
        std::fs::write(dir.join(name), text).unwrap();
      }
    };
    put("a", &[("memory.max", "1000\n"), ("memory.current", "700\n")]);
    put("a", &[("memory.stat", "anon 5\ninactive_file 200\n")]);
    put("a/b", &[("memory.max", "max\n"), ("memory.current", "600\n")]);
    let old = [("memory.limit_in_bytes", "90"), ("memory.usage_in_bytes", "100")];
    put("memory", &old);
    assert_eq!(in_group(&root, "0::/a/b\n"), 500);
    assert_eq!(in_group(&root, "0::/not/seen/here\n"), u64::MAX);
    // More in use than allowed. The path is one from outside of a container.
    assert_eq!(in_group(&root, "5:cpu,memory:/docker/1\n1:cpu:/a\n"), 0);
    std::fs::remove_dir_all(root).unwrap();
  }
}
