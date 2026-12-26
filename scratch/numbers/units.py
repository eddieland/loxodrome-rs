from probes import *
from decimal import Decimal, ROUND_HALF_UP

for value, unit, factor in [(500.5, "um", 1), (0.5005, "mm", 1000), (0.0005005, "m", 1000000)]:
    rows = {"units": {"rail": {"width": unit}}, "rail": [dict(id="R", at=[[0, 0], [0, 1]], counted=1, width=value)]}
    print(
        "input",
        value,
        unit,
        "exact um",
        Decimal(str(value)) * factor,
        "nearest",
        (Decimal(str(value)) * factor).to_integral_value(rounding=ROUND_HALF_UP),
    )
    p, x = probe("unit", 'return Measured(round(rail.width.count("um")) - 500)', rows=rows)
    assert p == x
