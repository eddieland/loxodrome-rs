Entry point for [`rules!`](crate::rules). Return 0 after writing a
reading, 1 for no reading or 2 after writing a gap. Installs a panic
hook on first use. The host must copy any shown places before reuse.

# Safety
Only call through the generated WebAssembly entry point. The module
must reserve low memory for the answer and run on one thread.
This safe signature cannot enforce that requirement. A native call
can write to an invalid address.

# Panics
An undeclared label, invalid bound or panic in the rule stops the module.
