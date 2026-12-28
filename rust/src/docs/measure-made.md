Send a value or register a gap and return the unknown sentinel.

# Safety
Only for generated WebAssembly exports with the contract's reserved
memory. The panic hook writes diagnostics there.

# Panics
An invalid gap reason or an invalid [`Passed::out`] value.
