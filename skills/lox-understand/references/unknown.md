# Can the missing fact change the answer?

An open bin may hold 700 mm, a closed one 800 mm. Nobody recorded
whether the lid was on. At 650 mm both settings pass. At 750 mm the
flag could change the verdict, so there is a gap. At 850 mm the rule
finds a fault either way. The same reasoning applies to bounds. A count
of at least nine already breaks a maximum of eight.

- A missing field is unknown. Explicit null means a known absence
  where allowed. Zero is a known value.
- An empty link list means no entries. An omitted list can give `missing_link` and leave a
  reverse read uncertain even if nobody else names this thing.
  Forward lists keep written order and repeats. In reverse each source
  appears once in ascending map ID byte order. Renaming can change the first.
  `incoming` gives each occurrence in layout kind number, live row and
  list order. Both reads need the same evidence.
- An empty table means the table was supplied and had no rows.
  An absent starting table leaves no subjects for a rule to judge.
  Look in `missing_tables`, even when the exit code is zero.
  Reading an absent destination table can give a `missing_table` gap.
- A row outside survey coverage need not be absent in the world.
  A search that runs off the map can give `outside_coverage`.

Passing keys are opt-in. An absent `passed` field means no record was
requested. An empty array means zero passing comparisons. A skip
leaves no pass. Neither does a search with no candidates.
