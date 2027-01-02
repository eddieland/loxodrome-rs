"""Plan examples in metres. Python 3.11+, SymPy 1.14. Run directly."""
from bisect import bisect_right
from fractions import Fraction as F
from math import cos, sin, pi, hypot, sqrt, lcm
from sympy import Poly, Rational, symbols

T = symbols('t')


def cross(a, b):
    return a.real*b.imag - a.imag*b.real


# Rational vectors as pairs. Freeze each input and edge length once.
def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def lerp(a, b, t):
    return tuple(x+(y-x)*t for x, y in zip(a, b))


def product(a, b, det=False):
    x, y = a
    u, v = b
    return x*v-y*u if det else x*u+y*v


def quadratic(a, da, b, db, det=False):
    def p(x, y):
        return product(x, y, det)
    return p(a, b), p(a, db)+p(da, b), p(da, db)


def roots(n, q):
    # 2 N' Q - N Q', ascending powers
    c = [F(0)]*4
    for i, x in enumerate(n):
        for j, y in enumerate(q):
            if i+j:
                c[i+j-1] += (2*i-j)*x*y
    if not any(c):
        return []
    d = lcm(*(x.denominator for x in c))
    poly = Poly.from_list([int(x*d) for x in reversed(c)], T, domain='ZZ')
    out = []
    for (a, b), mult in poly.intervals(inf=0, sup=1, eps=Rational(1, 10**16)):
        if b > 0 and a < 1:
            out.append(F((a+b)/2))
    return out


def profile(points, w=5):
    p = [(F(x), F(y)) for x, y in points]
    s = [F(0)]
    for a, b in zip(p, p[1:]):
        length = F(hypot(*sub(a, b)))
        assert length > 0
        s.append(s[-1]+length)
    if w > s[-1]+F(1, 10**6):
        raise ValueError("too_short")
    h = min(F(w), s[-1])/2
    cuts = sorted({x+d for x in s for d in (-h, 0, h) if h <= x+d <= s[-1]-h})

    def at(x):
        i = min(len(p)-2, bisect_right(s, x)-1)
        return lerp(p[i], p[i+1], (x-s[i])/(s[i+1]-s[i]))

    def vectors(x):
        a, b = at(x-h), at(x+h)
        return sub(b, a), sub(at(x), lerp(a, b, F(1, 2)))

    rows = []
    for lo, hi in zip(cuts, cuts[1:] or cuts):
        d, r = vectors(lo)
        e, u = vectors(hi)
        dd, dr = sub(e, d), sub(u, r)
        q = quadratic(d, dd, d, dd)
        t = max(0, min(1, -q[1]/(2*q[2]))) if q[2] else 0
        if q[0]+t*(q[1]+t*q[2]) <= F(1, 10**12):
            raise ValueError("arithmetic")
        mid = complex(*lerp(d, e, F(1, 2)))
        ts = roots(quadratic(d, dd, r, dr, True), q)
        for t in ([0] if not rows and lo != hi else []) + ts + [1]:
            chord = complex(*lerp(d, e, t))
            v = complex(*lerp(r, u, t))
            f = cross(chord, v)/abs(chord)
            fixed = cross(mid, v)/abs(mid)
            size = abs(v) * ((f > 0)-(f < 0))
            rows.append((float(lo+t*(hi-lo)), f, 0 < t < 1, fixed, size))
    return rows


def swings(rows, limit):
    # Only magnitudes needed. The last visit to a tie changes no magnitude.
    low = high = rows[0][1]
    direction = 0
    result = []
    for _, y, *_ in rows[1:]:
        if direction <= 0 and y-low >= limit:
            if direction:
                result.append(high-low)
            direction, high = 1, y
        elif direction >= 0 and high-y >= limit:
            if direction:
                result.append(high-low)
            direction, low = -1, y
        else:
            if direction <= 0:
                low = min(low, y)
            if direction >= 0:
                high = max(high, y)
    if direction:
        result.append(high-low)
    return result


def report(label, points, w=5):
    rows = profile(points, w)
    y = [r[1] for r in rows]
    ends = [r[1] for r in rows if not r[2]]
    print(label, 'pieces, roots', len(ends)-1, len(rows)-len(ends),
          'range mm', round(min(y)*1000, 5), round(max(y)*1000, 5),
          'swings 10/30/50 mm', [len(swings(rows, k/1000)) for k in (10, 30, 50)],
          'max swing mm', round(max(swings(rows, 1e-15), default=0)*1000, 5))
    print('ends only', min(ends), max(ends), 'fixed and signed norm max errors at readings',
          *(max(abs(r[1]-r[i]) for r in rows) for i in (3, 4)))
    return rows


if __name__ == '__main__':
    assert profile([(0, 0), (3, 0), (3, 3)], 6)[0][1] == -9/sqrt(18)
    assert profile([(0, 0), (10, 0)])[0][1] == 0
    assert swings(list(enumerate([0, 0, 60, 60, 10])), 50) == [60, 50]
    try:
        profile([(0, 0), (4, 0), (0, 0)])
    except ValueError as error:
        assert str(error) == 'arithmetic'
    else:
        raise AssertionError
    for step in (F(1, 10), 5):
        for name in ('noise', 'jog'):
            report((step, name), [(i*step, F((-1)**i, 100) if name == 'noise'
                                    else F(i*step == 15, 10)) for i in range(int(30/step)+1)])
    for count in (300, 6):
        report(('arc', count), [(20*cos(1.5*i/count), 20*sin(1.5*i/count))
                                for i in range(count+1)])
    print('ideal circle mm', -20000*(1-cos(2.5/20)))
    for wave in (20, 10, 5, 2.5, 5/3, 1.25, .5):
        print(wave, [round(1-cos(pi*w/wave), 4) for w in (5, 3)])
    report('triangle', [(1.25*i, .9375*(i%2)) for i in range(12)])
    fold = [(0, 0), (3, 0), (3, 1), (1, 1), (1, -1), (5, -1)]
    folded = report('fold', fold)
    peak = max(r[1] for r in folded if 4 <= r[0] <= 5.5)
    assert abs(peak + .965693414) < 1e-9
    print(folded)
    for wave in (5, 2.5):
        # Each half period is a 3:4:5 triangle's hypotenuse.
        points = [(wave*.4*i, wave*.3*(i%2)) for i in range(16)]
        for w in (5, 3):
            ys = [r[1] for r in profile(points, w)]
            print('triangle period, window, gain', wave, w, max(ys)/(.15*wave))
            if w == 5:
                assert abs(max(ys)/(.15*wave) - (2 if wave == 5 else 0)) < 1e-12
    assert roots((F(1), F(-1), F(1)), (F(1), F(0), F(0))) == [F(1, 2)]
    assert len(profile([(0, 0), (5, 0)], F(5000001, 1000000))) == 1
    for n in (10, 100, 1000):
        rows = report(n, [(i, (i%2)*.1) for i in range(n)])
        pieces = len(rows)-1-sum(r[2] for r in rows)
        base = 16+128*n+80*pieces
        print('base, model steps, packed bytes', base, base+160*pieces+10000*len(rows),
              24*n+80*pieces+24*len(rows))
