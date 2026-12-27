use std::process::ExitCode;

fn main() -> ExitCode {
  let args: Vec<_> = std::env::args().skip(1).collect();
  #[cfg(feature = "replay")]
  if let [command, path] = args.as_slice()
    && command == "--replay"
  {
    return match loxodrome_host::keep::replay_file(path) {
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
  ExitCode::from(loxodrome_host::judging::command(args))
}
