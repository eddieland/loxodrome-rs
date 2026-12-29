Send a value or register a gap and return the unknown sentinel.
The generated WebAssembly export uses the module's reserved memory
for panic diagnostics.

# Panics
On native targets this panics before installing a hook or calling the
measurement. Build the module for `wasm32-unknown-unknown`.
An invalid gap reason or an invalid [`Passed::out`] value stops the module.
