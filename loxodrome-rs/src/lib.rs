//! Measure between park gates, compare surveys or sample a path.
//! Use [`Point`] for a surface position, [`Point3D`] for a measured height,
//! [`Distance`] for the answer and [`Ellipsoid`] to choose the surface.
//! This crate knows nothing about map rules, data coverage or routes
//! around obstacles.
//!
//! ```
//! use loxodrome_rs::{Ellipsoid, Point, geodesic_distance_on_ellipsoid};
//! fn main() -> Result<(), loxodrome_rs::GeodistError> {
//!   let west_gate = Point::new(0.0, 179.999)?;
//!   let east_gate = Point::new(0.0, -179.999)?;
//!   let metres = geodesic_distance_on_ellipsoid(Ellipsoid::wgs84(), west_gate, east_gate)?.meters();
//!   // Each gate is 0.001° from the date line, on opposite sides.
//!   let along_equator = 6_378_137.0 * 0.002_f64.to_radians();
//!   assert!((metres - along_equator).abs() < 1e-6);
//!   println!("{metres:.6} m"); // 222.638982 m
//!   Ok(())
//! }
//! ```
//!
//! ## Pick the measurement
//!
//! Give **latitude first**, in degrees from −90 to 90, then longitude
//! from −180 to 180. Both ends count. [`Point::new`] checks them.
//! The surface routines treat both date-line longitudes as the same
//! meridian and all longitudes at one pole as the same point.
//!
//! | Question | Call |
//! | --- | --- |
//! | Shorter great-circle arc on a sphere of radius 6,371,008.8 m | [`geodesic_distance`] |
//! | Shortest surface distance on WGS84 | [`geodesic_distance_on_ellipsoid`] |
//! | Direction at either end | [`geodesic_with_bearings`] or [`geodesic_with_bearings_on_ellipsoid`] |
//! | Straight chord between two surveyed positions | [`geodesic_distance_3d`] |
//! | Worst miss between two sets of observations | [`hausdorff`] |
//! | Worst or typical miss between paths | [`hausdorff_polyline`] or [`chamfer_polyline`] |
//! | Compare outlines including holes | [`hausdorff_boundary`] |
//! | Metres on a Web Mercator map (EPSG:3857) and back to degrees | [`web_mercator_project`] and [`web_mercator_unproject`] |
//!
//! ## What accuracy can I quote?
//!
//! Keep the `f64` metres until display. There is **no uniform absolute
//! error guarantee**. Distinguish three sources of difference.
//!
//! * The model matters. Over one equatorial degree the default sphere gives
//!   about 111,195 m and WGS84 about 111,319 m. The difference is real even for
//!   exact input.
//! * The example checks one arc against its known length. The four
//!   WGS84 cases in [`ellipsoidal_geodesic_matches_geographiclib_references`](https://github.com/eddieland/loxodrome-rs/blob/main/loxodrome-rs/src/distance.rs)
//!   check errors below 0.000001 m and 0.00000005° in each bearing.
//!   These are test tolerances. They say nothing about survey error.
//!   For instance, rounding each longitude to four decimal places can
//!   change this equatorial separation by up to 0.0001°, about 11.1 m.
//!   To claim 1 mm you need an input uncertainty and a calculation
//!   bound that together fit within that budget.
//! * Line comparisons measure **samples**. [`DensificationOptions`] controls
//!   their spacing. Changing the distance algorithm leaves the samples on
//!   great-circle arcs. Each part counts towards the sample cap, even when all
//!   its arcs have zero length. See [`densify_polyline`].
//!   [`ChamferReduction::Max`] treats a distance within 10⁻¹² m of the current
//!   winner as tied. It can differ slightly from Hausdorff.
//!
//! See [models and search](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Distances.md) and
//! [how map coordinates differ](https://github.com/eddieland/loxodrome-rs/blob/main/docs/wiki/Exact-positions.md).
//! The default build needs no Python. `bindings` supplies the wheel's
//! adapters. `python` also selects extension-module linking. `bench`
//! enables the two benchmarks.

#![deny(
  missing_docs,
  rustdoc::broken_intra_doc_links,
  rustdoc::private_intra_doc_links,
  rustdoc::invalid_codeblock_attributes
)]
// Enable Clippy lints.
#![warn(
    // --- Panic & unwrap safety ---
    clippy::unwrap_used,
    clippy::panic,
    clippy::panic_in_result_fn,
    clippy::todo,
    clippy::unimplemented,

    // --- Result / Option correctness ---
    clippy::map_err_ignore,
    clippy::bind_instead_of_map,
    clippy::map_flatten,

    // --- Logging & debugging hygiene ---
    clippy::print_stdout,
    clippy::print_stderr,
    clippy::dbg_macro,

    // --- Correctness & readability ---
    clippy::inefficient_to_string,
    clippy::shadow_unrelated,
    clippy::match_bool,
    clippy::needless_borrow,
    clippy::needless_lifetimes,
    clippy::useless_conversion,
    clippy::undocumented_unsafe_blocks,

    // --- API Hygiene ---
    clippy::missing_const_for_fn,
    clippy::redundant_pub_crate,
    clippy::pub_underscore_fields,
    clippy::pub_without_shorthand
)]

#[cfg(feature = "bindings")]
pub mod python;

mod algorithms;
mod chamfer;
mod constants;
mod distance;
mod hausdorff;
mod polygon;
mod polyline;
mod surface;
mod types;
mod web_mercator;

pub use algorithms::{GeodesicAlgorithm, Geographiclib, Spherical};
pub use chamfer::{
  ChamferDirectedResult, ChamferReduction, ChamferResult, chamfer_directed_polyline, chamfer_directed_polyline_clipped,
  chamfer_directed_polyline_clipped_with, chamfer_directed_polyline_with, chamfer_polyline, chamfer_polyline_clipped,
  chamfer_polyline_clipped_with, chamfer_polyline_with,
};
pub use constants::EARTH_RADIUS_METERS;
pub use distance::{
  GeodesicSolution, geodesic_distance, geodesic_distance_3d, geodesic_distance_3d_on_ellipsoid,
  geodesic_distance_on_ellipsoid, geodesic_distance_on_radius, geodesic_distances, geodesic_with_bearings,
  geodesic_with_bearings_on_ellipsoid, geodesic_with_bearings_on_radius,
};
pub use hausdorff::{
  HausdorffDirectedWitness, HausdorffWitness, PolylineDirectedWitness, PolylineHausdorffWitness, hausdorff,
  hausdorff_3d, hausdorff_3d_on_ellipsoid, hausdorff_clipped, hausdorff_clipped_3d, hausdorff_clipped_3d_on_ellipsoid,
  hausdorff_directed, hausdorff_directed_3d, hausdorff_directed_3d_on_ellipsoid, hausdorff_directed_clipped,
  hausdorff_directed_clipped_3d, hausdorff_directed_clipped_3d_on_ellipsoid, hausdorff_directed_polyline,
  hausdorff_directed_polyline_clipped, hausdorff_directed_polyline_clipped_with, hausdorff_directed_polyline_with,
  hausdorff_polyline, hausdorff_polyline_clipped, hausdorff_polyline_clipped_with, hausdorff_polyline_with,
};
pub use polygon::{
  BoundaryDirectedWitness, BoundaryHausdorffWitness, Polygon, hausdorff_boundary, hausdorff_boundary_directed,
};
pub use polyline::{DensificationOptions, FlattenedPolyline, densify_multiline, densify_polyline};
pub use types::{
  BoundingBox, Distance, Ellipsoid, GeodistError, Point, Point3D, RingOrientation, VertexValidationError,
};
pub use web_mercator::{
  WEB_MERCATOR_MAX_LATITUDE_DEGREES, WebMercatorPoint, web_mercator_project, web_mercator_unproject,
};
