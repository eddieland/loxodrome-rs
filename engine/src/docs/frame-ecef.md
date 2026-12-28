horizontal distance and height difference are separate questions.
Pass **latitude, longitude** in nanodegrees, in the [`GridPosition`]
domain. Returns WGS84 x, y, z in metres. The poles have zero horizontal
radius. Nearby points across the date line remain close.

# Panics
Out-of-domain `i64::MIN` latitude overflows absolute value in checked
builds.
