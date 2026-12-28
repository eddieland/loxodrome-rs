How far a place lies to the left of the straight line through two others, in
micrometers, and below 0 to the right. `None` if those two are the same.
Coincident projected endpoints also give `Ok(None)`.

# Errors
If either other place is more than 20 km by chord from `begin`.
