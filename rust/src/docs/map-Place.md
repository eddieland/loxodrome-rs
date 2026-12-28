A vertex or a station between vertices, valid for one judgement.
Map rows use longitude in [−180°, 180°) then latitude in [−90°, 90°],
both times 10⁹. Use zero longitude at either pole. The short way
across the date line stays short. A pin rounds to this grid.
Two different stations can land on the same pin.

The local plane rounds east and north to whole micrometres. Grid
spacing is not a bound on geodesic error. The [frame tests](https://github.com/eddieland/loxodrome-rs/blob/main/engine/src/frame.rs)
find less than 0.01 mm difference on seven short journeys of about
200 m. There is no such guarantee over the full 20 km.
