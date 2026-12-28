Numbered layout for a whole map. Construct it with [`Schema::read`].
Deserialization alone leaves the lookup tables empty. Keep them in sync
by loading a new layout when declarations change.
