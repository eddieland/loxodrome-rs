# Rust reference review

## Findings to settle before release

These checks describe the current code. The documentation branch leaves
its behaviour and public surface alone. Coordinates below are invented
`Point::new(latitude, longitude)` pairs in degrees.

| Previous claim or assumption | Small check and result |
| --- | --- |
| [A hole outside its exterior is rejected](../loxodrome-rs/src/polygon.rs) | Close the exterior `[(0,0),(0,1),(1,1),(1,0),(0,0)]`. Give the clockwise hole `[(0.2,0.2),(0.8,0.2),(0.8,2),(0.2,0.2)]`. Construction succeeds. Only the first vertex is tested. Zero signed area also passes the clockwise test. |
| [A sample cap always limits the output](wiki/Distances.md#lines) | With default steps and cap 0, `densify_polyline` on `[(90,0),(90,10)]` returns one point. These distinct coordinates describe a single position. The empty segment list takes an early return. |
| Spacing bounds the distance between samples | Set the metre step to `Some(0.0)` and the angular step to `None`. From `(0,0)` to `(0,1)` the sampler emits only the two endpoints. NaN and negative steps are also ignored. |
| The [cap is checked before a request can grow too large](../loxodrome-rs/src/polyline.rs) | The same line with metre step `1e-300` and cap 2 panics in a checked build. The split count saturates at `usize::MAX`, then adding the endpoint overflows before the comparison. |
| [Bearings are below 360°](../loxodrome-rs/src/distance.rs) | From `(0,0)` to `(1,-1e-16)`, `geodesic_with_bearings` returned an initial 360°. Adding a turn to a tiny negative angle rounds up. Compare modulo 360. |
| [Maximum Chamfer equals Hausdorff](wiki/Distances.md#lines) | Use one equatorial part per side. Give the first longitudes `[0,1e-18]` and the second `[0,-0.00001]`. With default sampling, directed Chamfer Max gives 0 m and directed Hausdorff about 1.112 × 10⁻¹³ m. Chamfer treats maxima within 10⁻¹² m as tied. |
| [An empty rule answer passes](../rust/src/answer.rs) | A beam with zero seats returns `nothing()`. With no emissions there is no passing comparison key. A bare example cannot distinguish this case from a pass. |
| [Only a module can reach the low-memory writer](../rust/src/answer.rs) | A native caller can supply `run` a judge returning `Ok(measured(1_i64))`. The safe entry point then writes to address 16. `printed::made` also installs a hook that writes to module memory on panic. This finding follows from the call paths. Do not execute these cases natively. |

Two further numerical limits matter at the edges. The 3D chord from
`(90,0,0)` to `(90,180,0)` was about 7.84 × 10⁻¹⁰ m. The two surface
positions coincide. And `Ellipsoid::new(f64::MAX, f64::MAX)` passes
validation but `mean_radius()` returns positive infinity. It checks the
axes before adding them.

## Candidates for a smaller public surface

* Keep `run` and `printed::made` out of ordinary native callers' reach.
  Review the panic hook and memory contract first. A hidden doc page
  cannot make a safe entry point safe to call.
* `is`, `stamp`, `Native::new`, `Judge`, `imports!` and the `printed`
  helpers support macro expansion or generated kinds. Move them behind
  an explicit support interface when changing the generator. For
  example, `Thing::at(0)` can fabricate a row without checking its kind.
  Downstream expansions still need access today.
* Keep the Python classes in the extension when the bindings can move
  together. A distance caller needs `Point::new`, not two types called
  `Point` with different validation. Review the unchecked constructors
  before exposing them as long-term shortcuts. For example,
  `Distance::from_meters_unchecked(-1.0)` breaks the checked invariant.

## What readers could do

Fresh readers received only a crate's built pages. A second reader
tried the same task after each change.

* **Rules.** The first reader inferred that `Swing` implements `Line`
  and had to guess the pin tolerance. The pages now give the trait,
  import, comparison unit, 2 mm tolerance and difference between a
  skipped comparison and a pass. The next reader used `nothing()` for
  zero seats and `?` for a missing count. In a separate checkout
  `make try` passed all five reader examples and the three from the
  crate page, including the failure one unit past each limit.
* **Distances.** Both readers chose WGS84 for gates at latitude 0°
  and longitudes ±179.9995°. Neither claimed a global error bound.
  The first wanted a pasteable program and help separating survey error
  from calculation error. The next explained why four decimal places
  can lose about 11.1 m. The computed 111.31949079064123 m differed
  from the ideal decimal equatorial arc by about 2.63 nm. The default
  sphere gave 111.19508023090353 m.
