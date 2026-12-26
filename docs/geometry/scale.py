"""Check local curvature at three possible park sites, offline."""

from math import cos, radians, sin

from pyproj import Geod, Transformer

geod = Geod(ellps="WGS84")
xyz = Transformer.from_crs("EPSG:4979", "EPSG:4978", always_xy=True).transform
for lat in (0, 45, 80):
    origin = xyz(3, lat, 0)
    up = (cos(radians(lat)) * cos(radians(3)), cos(radians(lat)) * sin(radians(3)), sin(radians(lat)))
    for bearing in (0, 90):
        lon2, lat2, _ = geod.fwd(3, lat, bearing, 1000)
        end = xyz(lon2, lat2, 0)
        offset = sum((b - a) * n for a, b, n in zip(origin, end, up, strict=True))
        print(f"latitude {lat}, bearing {bearing}, up {offset * 100:.4f} cm")
