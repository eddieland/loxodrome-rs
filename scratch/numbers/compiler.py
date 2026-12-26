"""Exercise accepted Python programs with checked examples, then judge other rows."""

from probes import *


def comparison(name, body, helper="", rows=None):
    p, x = probe(name, body, helper, rows)
    assert not p["stopped"] and not x["stopped"]
    return p == x


data = {"rail": [dict(id=f"R{i}", at=[[0, 0], [0, 10000]], counted=i) for i in (-7, -1, 0, 1, 2, 3, 4, 5, 6, 7)]}
for name, body in {
    "signed": "return Measured(10 + rail.counted // 3 + rail.counted % 3)",
    "halves": "return Measured(10 + round(rail.counted / 2))",
    "missing": "return Measured(int(rail.counted > 0 and rail.width > mm(0)))",
    "gen": "return Measured(int(any(i == 0 or rail.width > mm(0) for i in range(2))))",
    "eager": "return Measured(int(any([i == 0 or rail.width > mm(0) for i in range(2)])))",
    "filt": "v = [i for i in range(-8,9) if i >= rail.counted]\nreturn Measured(sum(v[::-1][:3]))",
    "pairs": "return Measured(sum(i * j for i,j in zip(range(3),range(rail.counted,10))))",
    "pick": "return Measured(10 + min([1,-1,rail.counted], key=lambda n: abs(n)))",
    "whiletest": "n = rail.counted\nv = 0\nwhile n > 0:\n    n -= 1\n    if n == 1:\n        continue\n    v += n\nreturn Measured(v + 1)",
    "aliasing": "v = [rail.counted, 2]\nother = v\nother.append(4)\nv[0] += 3\nreturn Measured(sum(other))",
    "length": 'return Measured(round(rail.length().count("mm") / 2))',
}.items():
    assert comparison(name, body, rows=data), name
