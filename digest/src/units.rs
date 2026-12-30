//! Default scales for map readings. An explicit schema table takes precedence.

/// A symbol and how many base units it counts.
pub type Scale = (&'static str, f64);

/// Quantity names and their units, smallest first. Length keeps its original
/// index.
pub const QUANTITIES: [(&str, &[Scale]); 6] = [
  (
    "Length",
    &[
      ("um", 1.),
      ("mm", 1e3),
      ("cm", 1e4),
      ("m", 1e6),
      ("km", 1e9),
      ("in", 25400.),
      ("ft", 304800.),
    ],
  ),
  ("Duration", &[("ms", 1.), ("s", 1000.)]),
  ("AreaSize", &[("dm2", 1.), ("m2", 100.)]),
  ("Speed", &[("mm/s", 1.), ("m/s", 1000.)]),
  ("Slope", &[("mm/m", 1.), ("pct", 10.)]),
  ("Angle", &[("mdeg", 1.), ("deg", 1000.)]),
];

/// The default scales when the layout has no table for this name.
pub fn scales(name: &str) -> Option<&'static [Scale]> {
  QUANTITIES.iter().find(|q| q.0 == name).map(|q| q.1)
}
