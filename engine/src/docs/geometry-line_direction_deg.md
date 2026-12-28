Clockwise degrees in [0, 360) along the next distinct edge, or the
previous one at the end. Project the whole line, using the nearest
place if the input lies off it.

# Errors
No usable projection or no distinct pair.

# Panics
If a place naming the line has a stale or out-of-range vertex index.
