Scan the allowed values starting at schema text index `first`.
An explicit null gives `Ok(None)`.

# Errors
The field is absent.

# Panics
A value has no match in `all` or there is no WebAssembly host.
