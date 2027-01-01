use std::process::ExitCode;

// For LOX_PAGING=always.
#[global_allocator]
static MEMORY: loxodrome_host::judging::paged::Paged = loxodrome_host::judging::paged::Paged;

fn main() -> ExitCode {
  let args: Vec<_> = std::env::args().skip(1).collect();
  if args.iter().any(|a| a == "--keep") {
    eprintln!("To write a kept run, use lox judge --keep FILE without --spill.");
    return ExitCode::from(2);
  }
  if args.iter().any(|a| a == "--replay") {
    #[cfg(not(feature = "replay"))]
    let result: Result<(bool, String), String> =
      Err("Use lox replay FILE or build lox-judge with --features replay.".into());
    #[cfg(feature = "replay")]
    let result = loxodrome_host::keep::replay_command(args);
    return match result {
      Ok((same, line)) => {
        println!("{line}");
        ExitCode::from(u8::from(!same))
      }
      Err(error) => {
        eprintln!("{error}");
        ExitCode::from(2)
      }
    };
  }
  ExitCode::from(loxodrome_host::command::judge(args, Default::default(), Vec::new()))
}
