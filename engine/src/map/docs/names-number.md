Intern exact UTF-8 bytes. Numbers start at zero. Repeated text,
including the empty string, keeps its first number. Growth can rehash
all entries. Reserve the high sentinel values when using this for a map.

```
use loxodrome_engine::map::Names;
let mut gates = Names::default();
assert_eq!(gates.find("west"), None);
assert_eq!(gates.number("west"), 0);
assert_eq!(gates.number("west"), 0);
assert_eq!(gates.count(), 1);
```
