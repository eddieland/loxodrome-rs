Project onto every candidate edge in plan. At equal distances
the first drawn edge wins. The pin rounds to nanodegrees.
Use [`Place::distance_to`] for the distance before pinning.

# Errors
`TooShort` if the first vertex is over 20 km away by chord or
no projection can be made.

# Panics
A native call has no map.
