import unittest
from fractions import Fraction as Q

import plane as m


class Mower(unittest.TestCase):
    def test_distance(self):
        self.assertEqual(m.root(m.distance2((1, 1), (4, 5))), (5, 5))
        lo, hi = m.length([(0, 0), (1, 1), (2, 2)])
        self.assertLess(lo**2, 8)
        self.assertGreater(hi**2, 8)
        self.assertEqual(m.root(Q(4, 9)), (Q(2, 3),) * 2)

    def test_foot(self):
        line = [(0, 0), (2, 1)]
        self.assertEqual(m.nearest(line, (0, 1)), (Q(4, 5), 0, Q(1, 5), (Q(2, 5), Q(1, 5))))
        self.assertEqual(m.side(line, (0, 1)), 1)
        self.assertEqual(m.nearest(line, (5, 5)).point, (2, 1))
        arms = [(0, 0), (0, 8), (6, 8), (6, 0)]
        self.assertEqual(m.nearest(arms, (3, 0)).edge, 0)
        self.assertEqual(m.nearest(arms, (4, 0), 1).edge, 2)
        self.assertEqual(m.nearest(arms, (4, 0), 2).edge, 0)

    def test_contacts(self):
        line = [(0, 0), (3, 0)]
        self.assertEqual(m.crossings(line, [(2, 0), (1, 0)]), [(Q(1, 3), (1, 0)), (Q(2, 3), (2, 0))])
        self.assertEqual(m.crossings(line, [(0, -1), (1, 1)]), [(Q(1, 6), (Q(1, 2), 0))])
        self.assertEqual(m.own([(0, 0), (1, 0), (0, 0)]), [(1, 0)])
        self.assertTrue(m.retraces((0, 0), (5, 0), (3, 1), 1))
        self.assertFalse(m.retraces((0, 0), (5, 0), (4, 1), 1))

    def test_walk(self):
        line = [(0, 0), (3, 0), (3, 0), (3, 4)]
        self.assertEqual(list(m.turns(line)), [((3, 0), (-12, 0))])
        self.assertEqual(m.length(m.between(line, (3, 2), (1, 0))), (4, 4))
        self.assertEqual(m.stretch(line, 3, 0), line[::-1])

    def test_shed(self):
        rings = [[(0, 0), (6, 0), (6, 6), (0, 6)], [(2, 2), (4, 2), (4, 4), (2, 4)]]
        for p in [(0, 0), (1, 2), (4, 3)]:
            self.assertTrue(m.inside(rings, p))
        for p in [(3, 3), (7, 4)]:
            self.assertFalse(m.inside(rings, p))


class Drawings(unittest.TestCase):
    def test_range(self):
        import drawings as g

        seen = set()
        for row in g.drawings():
            self.assertNotIn(row["id"], seen)
            seen.add(row["id"])
            points = []
            for line in [row.get("line", []), row.get("other", []), *row.get("rings", [])]:
                points.extend(line)
                for p in line:
                    self.assertLessEqual(m.distance2(p, line[0]), g.REACH**2)
            for key in ("p", "q"):
                if key in row:
                    points.append(row[key])
            for p in points:
                self.assertLessEqual(max(map(abs, p)), g.EDGE)
            self.assertEqual(row["counted"], all(x % row["resolution"] == 0 for p in points for x in p))
