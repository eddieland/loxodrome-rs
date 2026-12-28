Entry point for [`rules!`](crate::rules). Return 0 after writing a
reading, 1 for no reading or 2 after writing a gap. Use the generated
WebAssembly module, which reserves low memory for the answer and
runs on one thread. It installs a panic hook on first use. The host
must copy any shown places before reuse.

# Panics
On native targets this panics before installing a hook or calling the
judge. Build the rule for `wasm32-unknown-unknown`.
An undeclared label, invalid bound or panic in the rule stops the module.
