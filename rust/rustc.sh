#!/bin/sh
# Cargo runs this in place of rustc when the Makefile builds rules and measurements for WebAssembly. Cargo's name for a
# crate has its version in it, and rustc sorts what it builds by that name. With one name for all versions, a release
# leaves the bytes of a module alone.
case " $* " in
*" wasm32-unknown-unknown "*)
  for arg; do
    shift
    case $arg in metadata=*) arg=metadata=rule ;; esac
    set -- "$@" "$arg"
  done
  ;;
esac
exec "$@"
