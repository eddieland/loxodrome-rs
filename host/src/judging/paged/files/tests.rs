//! The allocator of the test program itself, on a real disk.

use std::path::PathBuf;

use super::super::Paging;
use super::{LONG, Paged, is_full, keeps_reserved};

#[global_allocator]
static MEMORY: Paged = Paged;

/// Exercise the allocator independently of the choice of scratch folder.
/// These bounded fixtures reserve real files even on a checkout on overlayfs.
fn page(name: &str) -> (PathBuf, Paging) {
  let dir = std::env::current_exe().unwrap().with_file_name(format!("paged-{name}"));
  std::fs::create_dir_all(&dir).unwrap();
  super::check().unwrap();
  super::open(&dir, 64 << 20, |_| true).unwrap();
  (dir, Paging(std::marker::PhantomData))
}

/// How many nameless files in this folder the process writes to. A private
/// view does not count.
fn mapped(dir: &std::path::Path) -> usize {
  let maps = std::fs::read_to_string("/proc/self/maps").unwrap();
  let there = |line: &&str| line.contains(dir.to_str().unwrap()) && line.contains(" rw-s ");
  maps.lines().filter(there).count()
}

fn counted(all: &[u64]) -> bool {
  all.iter().zip(0..).all(|(&a, b)| a == b)
}

#[test]
fn long_columns_keep_their_values_in_files_and_after_them() {
  // Before, across and after the time in which allocations go to files.
  let mut early: Vec<u64> = (0..200_000).collect();
  let (dir, paging) = page("columns");
  assert_eq!(mapped(&dir), 0);
  let zeros = vec![0_u8; 3 * LONG + 1];
  assert_eq!(mapped(&dir), 1);
  assert!(zeros.iter().all(|&one| one == 0));
  early.extend(200_000..400_000);
  let mut grown = Vec::new();
  for i in 0..1_000_000_u64 {
    grown.push(i);
  }
  assert_eq!(mapped(&dir), 3);
  // What does not fit goes to memory, and the old block stays as it was.
  assert!(!is_full());
  assert!(grown.try_reserve_exact(1 << 50).is_err());
  assert!(is_full() && counted(&grown));
  grown.truncate(300_000);
  grown.shrink_to_fit();
  let address = grown.as_ptr();

  drop(paging);
  assert_eq!(mapped(&dir), 0);
  assert_eq!(grown.as_ptr(), address);
  assert!(counted(&grown) && counted(&early) && zeros.iter().all(|&one| one == 0));
  // A forked child has its own copy. It must not allocate or unwind.
  // SAFETY: the child reads and writes one block and ends.
  let status = unsafe {
    let child = libc::fork();
    if child == 0 {
      let good = counted(&grown);
      grown[7] = 0;
      libc::_exit(i32::from(!good));
    }
    let mut status = -1;
    libc::waitpid(child, &raw mut status, 0);
    status
  };
  assert_eq!(status, 0);
  assert!(counted(&grown));
  // The next run can take them again.
  let (dir, paging) = page("columns");
  grown.extend(300_000..1_000_000);
  assert_eq!(mapped(&dir), 1);
  drop(paging);
  early.extend(400_000..600_000);
  assert!(counted(&grown) && counted(&early));
  drop((early, grown, zeros));
  assert_eq!(mapped(&dir), 0);
  assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 0);
}

/// Bytes of this process that need memory of their own.
fn private(at: *const u64) -> u64 {
  let maps = std::fs::read_to_string("/proc/self/smaps").unwrap();
  let from = maps.split_once(&format!("{:x}-", at as usize)).expect("a mapping").1;
  let (_, rest) = from.split_once("\nAnonymous:").unwrap();
  rest.trim_start().split(' ').next().unwrap().parse::<u64>().unwrap() * 1024
}

#[test]
fn the_end_of_a_run_copies_nothing() {
  let (_, paging) = page("uncopied");
  let mut all: Vec<u64> = (0..1_000_000).collect();
  let at = all.as_ptr();
  drop(paging);
  assert_eq!((all.as_ptr(), private(at)), (at, 0));
  assert!(counted(&all));
  // Only what somebody writes to afterwards.
  all[7] = 7;
  assert!(private(at) <= 1 << 16);
  // It cannot grow in place, since its file has an end.
  all.extend(1_000_000..3_000_000);
  assert!(counted(&all));
  all.truncate(200_000);
  all.shrink_to_fit();
  assert!(counted(&all));
}

/// As under `ulimit -d`, where the system refuses every mapping of its own.
#[test]
fn a_limit_for_memory_does_not_end_a_finished_run() {
  let (_, paging) = page("refused");
  drop(paging);
  // SAFETY: the limit holds for the child alone, which has one thread.
  let status = unsafe {
    let child = libc::fork();
    if child == 0 {
      let (_, paging) = page("refused");
      let all: Vec<u64> = (0..300_000).collect();
      let none = libc::rlimit {
        rlim_cur: 0,
        rlim_max: 0,
      };
      libc::setrlimit(libc::RLIMIT_DATA, &raw const none);
      drop(paging);
      libc::_exit(i32::from(!counted(&all)));
    }
    let mut status = -1;
    libc::waitpid(child, &raw mut status, 0);
    status
  };
  assert_eq!(status, 0);
}

#[test]
fn threads_that_start_together_page_alone() {
  let start = std::sync::Barrier::new(8);
  std::thread::scope(|scope| {
    for n in 0..8 {
      let start = &start;
      scope.spawn(move || {
        for _ in 0..10 {
          start.wait();
          let (dir, paging) = page(&format!("thread{n}"));
          let all: Vec<u64> = (0..200_000).collect();
          assert_eq!(mapped(&dir), 1);
          // Another thread frees one, and does not page itself.
          let copy = all.clone();
          std::thread::scope(|scope| {
            scope.spawn(|| {
              assert!(counted(&copy));
              drop(copy);
              let own: Vec<u64> = (0..200_000).collect();
              assert!(counted(&own) && mapped(&dir) == 1);
            });
          });
          drop(paging);
          assert!(counted(&all) && mapped(&dir) == 0);
        }
      });
    }
  });
}

/// As a server does that starts workers while a request is judged.
#[test]
fn a_child_forked_in_the_middle_holds_no_files() {
  let (dir, paging) = page("middle");
  drop(paging);
  let is_done = std::sync::atomic::AtomicBool::new(false);
  std::thread::scope(|scope| {
    scope.spawn(|| {
      while !is_done.load(super::Relaxed) {
        let (_, paging) = page("middle");
        let all: Vec<u64> = (0..300_000).collect();
        drop(paging);
        assert!(counted(&all));
      }
    });
    for _ in 0..12 {
      // SAFETY: the child only allocates, looks and ends. A child that hangs
      // is ended by its alarm.
      let status = unsafe {
        let child = libc::fork();
        if child == 0 {
          libc::alarm(20);
          let all: Vec<u64> = (0..300_000).collect();
          let is_held =
            |slot: &super::Slot| slot.at.load(super::Relaxed) > super::TAKEN && slot.file.load(super::Relaxed) >= 0;
          let code = if !counted(&all) {
            1
          } else if super::SLOTS.iter().any(is_held) {
            2
          } else if mapped(&dir) > 1 {
            // One can be too new for `MADV_DONTFORK`. The child never uses it.
            3
          } else {
            0
          };
          libc::_exit(code);
        }
        let mut status = -1;
        libc::waitpid(child, &raw mut status, 0);
        status
      };
      if status != 0 {
        is_done.store(true, super::Relaxed);
      }
      assert_eq!(status, 0);
    }
    is_done.store(true, super::Relaxed);
  });
}

#[test]
fn only_a_disk_that_writes_in_place_keeps_what_it_reserved() {
  assert!(keeps_reserved(0xEF53) && keeps_reserved(0x5846_5342));
  // Btrfs, overlay, f2fs, ZFS, bcachefs, NFS, tmpfs and ramfs.
  for kind in [
    0x9123_683E,
    0x794C_7630,
    0xF2F5_2010,
    0x2FC1_2FC1,
    0xCA45_1A4E,
    0x6969,
    0x0102_1994,
    0x8584_58F6,
  ] {
    assert!(!keeps_reserved(kind));
  }
}

mod map {
  include!(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/paging/map.rs"));
}

/// Keep the real memory ceiling even when the CLI must refuse to page to
/// this checkout. Set the limit only in a fresh copy of this test process.
#[test]
fn the_paged_map_fits_under_the_data_limit() {
  use std::process::Command;

  const CHILD: &str = "LOX_TEST_LIMITED_MAP";
  let child = std::env::var_os(CHILD);
  let dir = child.as_ref().map(PathBuf::from).unwrap_or_else(|| {
    std::env::current_exe()
      .unwrap()
      .with_file_name(format!("paged-map-{}", std::process::id()))
  });
  let judge = || {
    let [schema, map] = ["schema.json", "map.json"].map(|name| dir.join(name).to_str().unwrap().to_owned());
    let request = crate::judging::Request {
      schema,
      map,
      ..Default::default()
    };
    crate::judging::outcome(request).unwrap().into_report()
  };
  if child.is_some() {
    let (_, paging) = page("limited");
    let answer = judge();
    assert_eq!(paging.finish(), None);
    std::fs::write(dir.join("answer"), answer.to_string()).unwrap();
    return;
  }
  std::fs::create_dir_all(&dir).unwrap();
  map::write(&dir);
  let expected = judge();
  assert!(expected.to_string().contains("schema.missing"));
  let test = format!(
    "{}::the_paged_map_fits_under_the_data_limit",
    module_path!().split_once("::").unwrap().1
  );
  let result = Command::new("sh")
    .args(["-c", r#"ulimit -d 24576 && exec "$0" --exact "$1" --test-threads=1"#])
    .arg(std::env::current_exe().unwrap())
    .arg(test)
    .env(CHILD, &dir)
    .env_remove("LOX_PAGING")
    .output()
    .unwrap();
  assert!(result.status.success(), "{result:?}");
  let answer = dir.join("answer");
  assert_eq!(std::fs::read_to_string(&answer).unwrap(), expected.to_string());
  for file in ["answer", "map.json", "schema.json"] {
    std::fs::remove_file(dir.join(file)).unwrap();
  }
  std::fs::remove_dir(dir).unwrap();
}
