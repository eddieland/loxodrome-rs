"""Independent surface arcs and azimuth checks. Run after sourcing env.sh."""

from array import array
import mpmath as m
from loxodrome import _loxodrome_rs as d

m.mp.dps = 65
R = m.mpf("6371008.8")


def vector(p):
    lat, lon = map(m.radians, p)
    return m.matrix([m.cos(lat) * m.cos(lon), m.cos(lat) * m.sin(lon), m.sin(lat)])


def arc(a, b):
    u, v = map(vector, (a, b))
    return 2 * R * m.atan2(m.norm(u - v), m.norm(u + v))


O = (0, 0)
for a, b in [
    (O, (0, 1)),
    (O, (0, 1e-9)),
    ((0, 179.999), (0, -179.999)),
    ((89, 0), (89, 180)),
    (O, (0, 180)),
    (O, (0, 179.999999)),
    ((0, 180), (0, -180)),
    ((90, 0), (90, 90)),
]:
    want = arc(a, b)
    got = d.geodesic_with_bearings(d.Point(*a), d.Point(*b)).to_tuple()
    print("sphere", a, b, got, "reference m", m.nstr(want, 19), "delta m", m.nstr(got[0] - want, 8))
    assert abs(got[0] - want) < (0.2 if b == (0, 179.999999) else 1e-6)
ell = d.Ellipsoid.wgs84()
p = d.Point(*O)
print("ellipsoid repeated scalar", d.geodesic_with_bearings_on_ellipsoid(p, p, ell).to_tuple())
print("ellipsoid repeated batch", d.geodesic_with_bearings_batch(*[array("d", [0])] * 4, ell))
a = m.mpf(6378137)
b = a * (1 - 1 / m.mpf("298.257223563"))
for dest, ref in [
    ((0, 1), a * m.pi / 180),
    ((0, 180), 2 * m.quad(lambda t: m.sqrt((a * m.sin(t)) ** 2 + (b * m.cos(t)) ** 2), [0, m.pi / 2])),
]:
    val = d.geodesic_distance_on_ellipsoid(p, d.Point(*dest), ell)
    print("ellipsoid", dest, val, "reference", m.nstr(ref, 19))
    assert abs(val - ref) < 1e-6
for lon in [170, 179.999999]:
    pts = [q.to_tuple() for q in d.LineString([O, (0, lon)]).densify(None, 61, 10)]
    print("61 degree cap", lon, pts, "expected longitudes", [lon * i / 3 for i in range(4)])
    print("largest interval deg", m.nstr(max(arc(x, y) for x, y in zip(pts, pts[1:])) * 180 / R / m.pi, 16))
print("duplicates", [q.to_tuple() for q in d.LineString([O, O, (0, 1)]).densify(None, 1.1, 10)])
# Equidistant candidates use the earliest index. Clip away index 0.
pair = [d.Point(0, -1), d.Point(0, 1)]
for q in [pair, pair[::-1]]:
    h = d.hausdorff_directed([p], q)
    print("tie", h.to_tuple())
    assert h.candidate_index == 0 and abs(h.distance_m - arc(O, (0, 1))) < 1e-6
outside = d.Point(3, 0)
h = d.hausdorff_directed_clipped([outside, p], [outside, *pair], d.BoundingBox(-2, 2, -2, 2))
print("clipped", h.to_tuple())
assert (h.origin_index, h.candidate_index) == (1, 1)
