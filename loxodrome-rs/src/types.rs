//! Core types and validation helpers for loxodrome.
//!
//! - Angles are expressed in **degrees**.
//! - Distances are expressed in **meters**.
//! - Public constructors validate inputs and return [`GeodistError`] on
//!   failure.
//!
//! Layouts stay simple (`#[repr(C)]`) to ease future FFI bindings.

use std::fmt;

use crate::constants::{MAX_LAT_DEGREES, MAX_LON_DEGREES, MIN_LAT_DEGREES, MIN_LON_DEGREES};
use crate::{ProjectedCrs, ProjectedPoint};

/// Inspect the variant before displaying the value. Coordinates are
/// degrees and lengths are metres. Polyline validation preserves the
/// original vertex index, even when sampling would remove duplicates.
#[derive(Debug, Clone, PartialEq)]
pub enum GeodistError {
  /// Latitude must be within `[-90.0, 90.0]` degrees and finite.
  InvalidLatitude(f64),
  /// Longitude must be within `[-180.0, 180.0]` degrees and finite.
  InvalidLongitude(f64),
  /// Altitude must be finite (meters above/below reference ellipsoid surface).
  InvalidAltitude(f64),
  /// No projected CRS with this EPSG code is built.
  UnsupportedEpsg(u32),
  /// Valid degrees where the map of this CRS has no place.
  PointOutsideCrs {
    /// The CRS that refused.
    crs: ProjectedCrs,
    /// The degrees supplied.
    point: Point,
  },
  /// Projected metres that are not finite or lie off the map of this CRS.
  PositionOutsideCrs {
    /// The CRS that refused.
    crs: ProjectedCrs,
    /// The metres supplied.
    position: ProjectedPoint,
  },
  /// An invalid metre result, or a bad flat index from
  /// [`part_and_index`](crate::FlattenedPolyline::part_and_index).
  InvalidDistance(f64),
  /// Radii must be finite and strictly positive.
  InvalidRadius(f64),
  /// Ellipsoid axes must be finite, positive, and ordered (semi-major >=
  /// semi-minor).
  InvalidEllipsoid {
    /// Equatorial radius supplied in metres.
    semi_major: f64,
    /// Polar radius supplied in metres.
    semi_minor: f64,
  },
  /// Bounding boxes must have ordered latitudes within valid ranges. Longitudes
  /// may wrap the antimeridian (`min_lon > max_lon`).
  InvalidBoundingBox {
    /// Southern latitude in degrees.
    min_lat: f64,
    /// Northern latitude in degrees.
    max_lat: f64,
    /// Western longitude in degrees. Wrapping is allowed.
    min_lon: f64,
    /// Eastern longitude in degrees.
    max_lon: f64,
  },
  /// A hole touches, crosses or lies outside the exterior.
  HoleOutsideExterior {
    /// One for the first hole, then two and so on.
    part_index: usize,
  },
  /// Too few vertices to enclose a region or a missing closing vertex.
  IncompleteRing {
    /// None for the exterior, one for the first hole, then two and so on.
    part_index: Option<usize>,
  },
  /// A ring with zero signed area has no orientation.
  ZeroAreaRing {
    /// None for the exterior, one for the first hole, then two and so on.
    part_index: Option<usize>,
  },
  /// Polygon rings must follow orientation conventions (CCW exterior, CW
  /// holes).
  InvalidRingOrientation {
    /// None for the exterior, 1 for the first hole, then 2 and so on.
    part_index: Option<usize>,
    /// Required direction for this ring's role.
    expected: RingOrientation,
    /// Direction from the signed area of the coordinate pairs.
    got: RingOrientation,
  },
  /// One side has no points, possibly after clipping both sets.
  EmptyPointSet,
  /// Both spacing fields are absent.
  MissingDensificationKnob {
    /// Maximum number of samples for one input.
    cap: usize,
  },
  /// One or both steps are nonpositive or non-finite.
  InvalidDensificationStep {
    /// Names of all invalid steps.
    fields: &'static str,
    /// Maximum number of samples for one input.
    cap: usize,
  },
  /// The sample count exceeds vector capacity or allocation failed.
  SampleStorageExceeded {
    /// Zero-based comparison input, or none when sampling a path alone.
    input_index: Option<usize>,
    /// Samples needed even without any subdivisions.
    minimum: usize,
  },
  /// Too few coordinates after removing repeats or no parts.
  DegeneratePolyline {
    /// Zero-based part, or none for a single line or absent list.
    part_index: Option<usize>,
  },
  /// Vertex validation failed with part/vertex index context.
  InvalidVertex {
    /// Zero-based part or ring. None for a single line or exterior.
    part_index: Option<usize>,
    /// Zero-based position in the input before collapsing repeats.
    vertex_index: usize,
    /// First invalid axis. Latitude is tested first.
    error: VertexValidationError,
  },
  /// The requested spacing exceeds the per-input sample cap.
  /// A comparison stops at the first failing input.
  SampleCapExceeded {
    /// Zero-based comparison input, or none when sampling a path alone.
    input_index: Option<usize>,
    /// Samples at the requested spacing, including endpoints.
    expected: usize,
    /// Samples needed even without any subdivisions.
    minimum: usize,
    /// Maximum number allowed for one side, including all parts.
    cap: usize,
    /// First zero-based part over the cap, or none for one line.
    part_index: Option<usize>,
  },
}

/// Vertex-level validation errors used by polyline validators.
#[derive(Debug, Clone, PartialEq)]
pub enum VertexValidationError {
  /// Latitude must lie within `[-90.0, 90.0]` and be finite.
  Latitude(f64),
  /// Longitude must lie within `[-180.0, 180.0]` and be finite.
  Longitude(f64),
}

const fn sampling_input(input_index: Option<usize>) -> &'static str {
  match input_index {
    Some(0) => " for the first input",
    Some(_) => " for the second input",
    None => "",
  }
}

fn finish_sample_error(f: &mut fmt::Formatter<'_>, input_index: Option<usize>) -> fmt::Result {
  if input_index == Some(0) {
    write!(f, ". The other input may need more.")?;
  }
  Ok(())
}

impl fmt::Display for GeodistError {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self {
      Self::InvalidLatitude(value) => {
        write!(f, "invalid latitude {value}; expected finite degrees in [-90, 90]")
      }
      Self::InvalidLongitude(value) => {
        write!(f, "invalid longitude {value}; expected finite degrees in [-180, 180]")
      }
      Self::InvalidAltitude(value) => write!(f, "invalid altitude {value}; expected finite meters"),
      Self::UnsupportedEpsg(code) => write!(
        f,
        "EPSG:{code} is not a projected CRS that loxodrome knows; expected 3857"
      ),
      Self::PointOutsideCrs { crs, point } => write!(
        f,
        "latitude {}, longitude {} is off the map of {crs}; expected {}",
        point.lat,
        point.lon,
        crs.area()
      ),
      Self::PositionOutsideCrs { crs, position } => write!(
        f,
        "x_m={}, y_m={} is off the map of {crs}; expected {}",
        position.x_m,
        position.y_m,
        crs.area()
      ),
      Self::InvalidDistance(value) => write!(f, "invalid distance {value}; expected finite meters >= 0"),
      Self::InvalidRadius(value) => write!(f, "invalid radius {value}; expected finite meters > 0"),
      Self::InvalidEllipsoid { semi_major, semi_minor } => write!(
        f,
        "invalid ellipsoid axes a={semi_major}, b={semi_minor}; expected finite meters with a >= b > 0"
      ),
      Self::InvalidBoundingBox {
        min_lat,
        max_lat,
        min_lon,
        max_lon,
      } => write!(
        f,
        "invalid bounding box [{min_lat}, {max_lat}] x [{min_lon}, {max_lon}]; expected finite degrees with min_lat <= max_lat and longitudes in [{MIN_LON_DEGREES}, {MAX_LON_DEGREES}]"
      ),
      Self::HoleOutsideExterior { part_index } => {
        write!(
          f,
          "keep hole {part_index} strictly inside the exterior without touching or crossing it"
        )
      }
      Self::IncompleteRing { part_index } => {
        match part_index {
          Some(index) => write!(f, "close hole {index}")?,
          None => write!(f, "close the exterior ring")?,
        }
        write!(
          f,
          " by repeating the first vertex after at least three distinct vertices"
        )
      }
      Self::ZeroAreaRing { part_index } => match part_index {
        Some(index) => write!(f, "draw ring {index} with nonzero area"),
        None => write!(f, "draw the exterior ring with nonzero area"),
      },
      Self::InvalidRingOrientation {
        part_index,
        expected,
        got,
      } => {
        let ring_label = match part_index {
          Some(index) => format!("ring {index}"),
          None => "exterior ring".to_string(),
        };
        write!(
          f,
          "{ring_label} has wrong orientation; expected {expected} but got {got}"
        )
      }
      Self::EmptyPointSet => write!(f, "point sets must be non-empty"),
      Self::MissingDensificationKnob { cap } => write!(
        f,
        "at least one finite positive step is required (max_segment_length_m or max_segment_angle_deg). Samples must fit sample_cap={cap}"
      ),
      Self::InvalidDensificationStep { fields, cap } => write!(
        f,
        "invalid {fields}. Each step must be finite and positive. Samples must fit sample_cap={cap}"
      ),
      Self::SampleStorageExceeded { minimum, input_index } => {
        let input = sampling_input(*input_index);
        write!(
          f,
          "too many samples to store at this spacing{input}. Any spacing needs at least {minimum} samples"
        )?;
        finish_sample_error(f, *input_index)
      }
      Self::DegeneratePolyline { part_index } => match part_index {
        Some(index) => write!(f, "polyline part {index} must contain at least two distinct vertices"),
        None => write!(f, "polyline must contain at least two distinct vertices"),
      },
      Self::InvalidVertex {
        part_index,
        vertex_index,
        error,
      } => {
        let prefix = match part_index {
          Some(part) => format!("vertex {vertex_index} in part {part}"),
          None => format!("vertex {vertex_index}"),
        };

        match error {
          VertexValidationError::Latitude(value) => write!(
            f,
            "{prefix} has invalid latitude {value}; expected finite degrees in [{MIN_LAT_DEGREES}, {MAX_LAT_DEGREES}]"
          ),
          VertexValidationError::Longitude(value) => write!(
            f,
            "{prefix} has invalid longitude {value}; expected finite degrees in [{MIN_LON_DEGREES}, {MAX_LON_DEGREES}]"
          ),
        }
      }
      Self::SampleCapExceeded {
        input_index,
        expected,
        minimum,
        cap,
        part_index,
      } => {
        write!(f, "sample_cap={cap} cannot hold ")?;
        if expected == minimum {
          let unit = if *expected == 1 { "sample" } else { "samples" };
          write!(f, "the minimum of {expected} {unit}")?;
        } else {
          write!(f, "{expected} samples at this spacing")?;
        }
        f.write_str(sampling_input(*input_index))?;
        if let Some(index) = part_index {
          write!(f, " (part {index} exceeds the cap first)")?;
        }
        if expected != minimum {
          write!(f, ". Any spacing needs at least {minimum} samples")?;
        }
        finish_sample_error(f, *input_index)
      }
    }
  }
}

/// Sign of the shoelace sum in the raw longitude, latitude plane.
/// There is no unwrapping at the date line.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RingOrientation {
  /// Negative signed area, required for holes.
  Clockwise,
  /// Positive signed area, required for the outer ring.
  CounterClockwise,
}

impl fmt::Display for RingOrientation {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self {
      Self::Clockwise => write!(f, "clockwise"),
      Self::CounterClockwise => write!(f, "counterclockwise"),
    }
  }
}

impl std::error::Error for GeodistError {}

/// Surface coordinates, latitude then longitude in degrees.
/// Equality compares the fields exactly. Equal positions at a pole
/// or on the date line can compare unequal. Use the distance to check
/// physical separation.
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct Point {
  /// Latitude in degrees, expected in `[-90.0, 90.0]`.
  pub lat: f64,
  /// Longitude in degrees, expected in `[-180.0, 180.0]`.
  pub lon: f64,
}

impl Point {
  /// Check both inclusive ranges, latitude first. Keep the supplied
  /// longitude even at a pole.
  ///
  /// ```
  /// use loxodrome_rs::{GeodistError, Point};
  /// assert_eq!(Point::new(90.0, 180.0)?.lon, 180.0);
  /// assert_eq!(
  ///   Point::new(91.0, 0.0),
  ///   Err(GeodistError::InvalidLatitude(91.0))
  /// );
  /// # Ok::<(), GeodistError>(())
  /// ```
  ///
  /// # Errors
  /// Non-finite coordinates, latitude outside ±90° or longitude outside ±180°.
  pub fn new(lat: f64, lon: f64) -> Result<Self, GeodistError> {
    validate_latitude(lat)?;
    validate_longitude(lon)?;
    Ok(Self { lat, lon })
  }

  /// Construct a point without performing validation.
  ///
  /// Caller is responsible for ensuring `lat` is in `[-90.0, 90.0]`,
  /// `lon` is in `[-180.0, 180.0]`, and both are finite. Invalid inputs
  /// skip validation and may yield incorrect downstream calculations.
  pub const fn new_unchecked(lat: f64, lon: f64) -> Self {
    Self { lat, lon }
  }

  /// Check a literal or foreign point without changing its coordinates.
  ///
  /// # Errors
  /// Same ranges and first error as [`Self::new`].
  pub fn validate(&self) -> Result<(), GeodistError> {
    validate_latitude(self.lat)?;
    validate_longitude(self.lon)?;
    Ok(())
  }
}

/// Geodetic latitude, longitude and signed height in metres above the
/// reference ellipsoid. Zero denotes its surface. If height is unavailable
/// use [`Point`] and a surface calculation.
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct Point3D {
  /// Latitude in degrees, expected in `[-90.0, 90.0]`.
  pub lat: f64,
  /// Longitude in degrees, expected in `[-180.0, 180.0]`.
  pub lon: f64,
  /// Altitude in meters relative to the reference ellipsoid; must be finite.
  pub altitude_m: f64,
}

impl Point3D {
  /// Construct a validated 3D point from latitude/longitude (degrees) and
  /// altitude (meters).
  ///
  /// # Errors
  ///
  /// Returns [`GeodistError`] when any component is out of range or non-finite.
  pub fn new(lat: f64, lon: f64, altitude_m: f64) -> Result<Self, GeodistError> {
    validate_latitude(lat)?;
    validate_longitude(lon)?;
    validate_altitude(altitude_m)?;
    Ok(Self { lat, lon, altitude_m })
  }

  /// Construct a 3D point without performing validation.
  ///
  /// Caller must ensure latitude/longitude follow the same constraints as
  /// [`Point`] and altitude is finite. Invalid inputs skip validation and may
  /// lead to incorrect downstream calculations.
  pub const fn new_unchecked(lat: f64, lon: f64, altitude_m: f64) -> Self {
    Self { lat, lon, altitude_m }
  }

  /// Check latitude, longitude and then ellipsoidal height.
  ///
  /// # Errors
  /// As for [`Self::new`], including a non-finite height.
  pub fn validate(&self) -> Result<(), GeodistError> {
    validate_latitude(self.lat)?;
    validate_longitude(self.lon)?;
    validate_altitude(self.altitude_m)?;
    Ok(())
  }
}

/// An `f64` in metres. Checked constructors reject negative and
/// non-finite values. Zero is valid. No rounding to display precision
/// or estimate of uncertainty is applied.
#[derive(Debug, Clone, Copy, PartialEq, PartialOrd)]
#[repr(C)]
pub struct Distance {
  /// Stored meter value (kept private to enforce invariants).
  meters: f64,
}

impl Distance {
  /// Construct a distance from meters, validating that the value is finite
  /// and non-negative.
  ///
  /// # Errors
  ///
  /// Returns [`GeodistError::InvalidDistance`] when the value is NaN, infinite,
  /// or negative.
  pub fn from_meters(meters: f64) -> Result<Self, GeodistError> {
    validate_distance(meters)?;
    Ok(Self { meters })
  }

  /// Return the stored value unchanged. Scale by 1,000 for millimetres.
  pub const fn meters(&self) -> f64 {
    self.meters
  }

  /// Store the bits unchanged, even for NaN.
  ///
  /// # Safety
  /// This safe function has no memory safety precondition. For a meaningful
  /// comparison the caller must supply finite, nonnegative metres.
  pub const fn from_meters_unchecked(meters: f64) -> Self {
    Self { meters }
  }
}

/// Equatorial and polar radii in metres, in that order.
/// Equal axes give a sphere. The distance algorithms assume an
/// Earth-like model. Passing validation alone says nothing about
/// accuracy for extreme flattening.
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct Ellipsoid {
  /// Semi-major axis (equatorial radius) in meters, must be >= semi-minor.
  pub semi_major_axis_m: f64,
  /// Semi-minor axis (polar radius) in meters.
  pub semi_minor_axis_m: f64,
}

impl Ellipsoid {
  /// Use finite axes in metres with `0 < b ≤ a`.
  ///
  /// # Errors
  /// [`GeodistError::InvalidRadius`] for nonpositive or non-finite axes.
  /// [`GeodistError::InvalidEllipsoid`] for reversed axes.
  pub fn new(semi_major_axis_m: f64, semi_minor_axis_m: f64) -> Result<Self, GeodistError> {
    validate_ellipsoid(semi_major_axis_m, semi_minor_axis_m)?;
    Ok(Self {
      semi_major_axis_m,
      semi_minor_axis_m,
    })
  }

  /// Equatorial radius 6,378,137 m and polar radius 6,356,752.314245 m.
  pub const fn wgs84() -> Self {
    Self {
      semi_major_axis_m: crate::constants::WGS84_SEMI_MAJOR_METERS,
      semi_minor_axis_m: crate::constants::WGS84_SEMI_MINOR_METERS,
    }
  }

  /// Arithmetic mean of the three radii, `(2a + b) / 3` metres.
  /// This differs from the rounded [`crate::EARTH_RADIUS_METERS`].
  /// The mean stays finite even when the sum exceeds `f64::MAX`.
  ///
  /// # Errors
  /// As for [`Self::new`].
  pub fn mean_radius(&self) -> Result<f64, GeodistError> {
    validate_ellipsoid(self.semi_major_axis_m, self.semi_minor_axis_m)?;
    let (a, b) = (self.semi_major_axis_m, self.semi_minor_axis_m);
    let sum = 2.0 * a + b;
    if sum.is_finite() {
      Ok(sum / 3.0)
    } else {
      // Preserve ordinary rounding above. Here 0 < b <= a bounds the
      // difference.
      Ok(a - (a - b) / 3.0)
    }
  }

  /// Check an externally supplied pair before using it as radii.
  ///
  /// # Errors
  /// As for [`Self::new`].
  pub fn validate(&self) -> Result<(), GeodistError> {
    validate_ellipsoid(self.semi_major_axis_m, self.semi_minor_axis_m)
  }
}

/// Inclusive coordinate filter. Longitudes are compared as written,
/// even at the poles. A box ending at +180° need not contain −180°.
/// A west edge above the east edge selects the strip across the date line.
#[derive(Debug, Clone, Copy, PartialEq)]
#[repr(C)]
pub struct BoundingBox {
  /// Southern edge in degrees, −90 through the northern edge.
  pub min_lat: f64,
  /// Northern edge in degrees, up to 90. Equal edges select one parallel.
  pub max_lat: f64,
  /// Western edge in degrees from −180 through 180.
  pub min_lon: f64,
  /// Eastern edge in degrees from −180 through 180. Equal edges
  /// select one numeric longitude.
  pub max_lon: f64,
}

impl BoundingBox {
  /// Give south, north, west and east in degrees. For the full globe
  /// use `(-90.0, 90.0, -180.0, 180.0)`.
  ///
  /// ```
  /// use loxodrome_rs::{BoundingBox, Point};
  /// let park = BoundingBox::new(-1.0, 1.0, 179.0, -179.0)?;
  /// assert!(park.wraps_antimeridian());
  /// assert!(park.contains(&Point::new(1.0, -179.0)?));
  /// assert!(!park.contains(&Point::new(0.0, 0.0)?));
  /// # Ok::<(), loxodrome_rs::GeodistError>(())
  /// ```
  ///
  /// # Errors
  /// Invalid angles as for [`Point::new`], or south greater than north.
  pub fn new(min_lat: f64, max_lat: f64, min_lon: f64, max_lon: f64) -> Result<Self, GeodistError> {
    validate_latitude(min_lat)?;
    validate_latitude(max_lat)?;
    validate_longitude(min_lon)?;
    validate_longitude(max_lon)?;

    if min_lat > max_lat {
      return Err(GeodistError::InvalidBoundingBox {
        min_lat,
        max_lat,
        min_lon,
        max_lon,
      });
    }

    Ok(Self {
      min_lat,
      max_lat,
      min_lon,
      max_lon,
    })
  }

  /// Compare raw degrees including the four edges. No validation or wrapping
  /// of the point is performed.
  pub fn contains(&self, point: &Point) -> bool {
    self.contains_lat(point.lat) && self.contains_lon(point.lon)
  }

  /// As [`Self::contains`]. Ignore height entirely, even if non-finite.
  pub fn contains_3d(&self, point: &Point3D) -> bool {
    self.contains_lat(point.lat) && self.contains_lon(point.lon)
  }

  /// True exactly when the western longitude exceeds the eastern one.
  pub const fn wraps_antimeridian(&self) -> bool {
    self.min_lon > self.max_lon
  }

  fn contains_lat(&self, lat: f64) -> bool {
    lat >= self.min_lat && lat <= self.max_lat
  }

  fn contains_lon(&self, lon: f64) -> bool {
    if !self.wraps_antimeridian() {
      lon >= self.min_lon && lon <= self.max_lon
    } else {
      lon >= self.min_lon || lon <= self.max_lon
    }
  }
}

/// Validate that latitude is finite and inside `[-90, 90]` degrees.
fn validate_latitude(value: f64) -> Result<(), GeodistError> {
  if !value.is_finite() || !(MIN_LAT_DEGREES..=MAX_LAT_DEGREES).contains(&value) {
    return Err(GeodistError::InvalidLatitude(value));
  }
  Ok(())
}

/// Validate that longitude is finite and inside `[-180, 180]` degrees.
fn validate_longitude(value: f64) -> Result<(), GeodistError> {
  if !value.is_finite() || !(MIN_LON_DEGREES..=MAX_LON_DEGREES).contains(&value) {
    return Err(GeodistError::InvalidLongitude(value));
  }
  Ok(())
}

/// Validate that altitude is finite (meters).
const fn validate_altitude(value: f64) -> Result<(), GeodistError> {
  if !value.is_finite() {
    return Err(GeodistError::InvalidAltitude(value));
  }
  Ok(())
}

/// Validate that a distance is finite and non-negative.
fn validate_distance(value: f64) -> Result<(), GeodistError> {
  if !value.is_finite() || value < 0.0 {
    return Err(GeodistError::InvalidDistance(value));
  }
  Ok(())
}

/// Validate a radius used for spherical approximations.
fn validate_radius(value: f64) -> Result<(), GeodistError> {
  if !value.is_finite() || value <= 0.0 {
    return Err(GeodistError::InvalidRadius(value));
  }
  Ok(())
}

/// Validate ellipsoid axes ordering and positivity.
fn validate_ellipsoid(semi_major: f64, semi_minor: f64) -> Result<(), GeodistError> {
  validate_radius(semi_major)?;
  validate_radius(semi_minor)?;
  if semi_major < semi_minor {
    return Err(GeodistError::InvalidEllipsoid { semi_major, semi_minor });
  }
  Ok(())
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn point_new_accepts_valid_bounds() {
    let p = Point::new(45.0, 120.0).unwrap();
    assert_eq!(p.lat, 45.0);
    assert_eq!(p.lon, 120.0);
  }

  #[test]
  fn point_new_rejects_invalid_latitude() {
    assert!(matches!(
      Point::new(100.0, 0.0),
      Err(GeodistError::InvalidLatitude(100.0))
    ));
    assert!(matches!(
        Point::new(f64::NAN, 0.0),
        Err(GeodistError::InvalidLatitude(v)) if v.is_nan()
    ));
  }

  #[test]
  fn point_new_rejects_invalid_longitude() {
    assert!(matches!(
      Point::new(0.0, 200.0),
      Err(GeodistError::InvalidLongitude(200.0))
    ));
    assert!(matches!(
        Point::new(0.0, f64::INFINITY),
        Err(GeodistError::InvalidLongitude(v)) if v.is_infinite()
    ));
  }

  #[test]
  fn point_new_unchecked_skips_validation() {
    let p = Point::new_unchecked(120.0, 200.0);
    assert_eq!(p.lat, 120.0);
    assert_eq!(p.lon, 200.0);
    assert!(p.validate().is_err());
  }

  #[test]
  fn point3d_accepts_finite_altitude() {
    let p = Point3D::new(10.0, 20.0, 500.0).unwrap();
    assert_eq!(p.altitude_m, 500.0);
  }

  #[test]
  fn point3d_rejects_non_finite_altitude() {
    let result = Point3D::new(0.0, 0.0, f64::NAN);
    assert!(matches!(
        result,
        Err(GeodistError::InvalidAltitude(v)) if v.is_nan()
    ));
  }

  #[test]
  fn distance_validation_accepts_non_negative_finite() {
    let d = Distance::from_meters(1.5).unwrap();
    assert_eq!(d.meters(), 1.5);
  }

  #[test]
  fn distance_validation_rejects_negative_or_non_finite() {
    assert!(matches!(
      Distance::from_meters(-1.0),
      Err(GeodistError::InvalidDistance(-1.0))
    ));
    assert!(matches!(
        Distance::from_meters(f64::NAN),
        Err(GeodistError::InvalidDistance(v)) if v.is_nan()
    ));
  }

  #[test]
  fn distance_unchecked_skips_validation() {
    let d = Distance::from_meters_unchecked(f64::NAN);
    assert!(d.meters().is_nan());
  }

  #[test]
  fn ellipsoid_mean_radius_is_positive() {
    let ellipsoid = Ellipsoid::wgs84();
    let radius = ellipsoid.mean_radius().unwrap();
    assert!(radius > 6_300_000.0);
  }

  #[test]
  fn large_finite_axes_have_a_finite_mean() {
    for radius in [6e307, f64::MAX, f64::from_bits(1)] {
      let model = Ellipsoid::new(radius, radius).unwrap();
      assert!(model.validate().is_ok());
      assert_eq!(model.mean_radius().unwrap(), radius);
    }
    let unequal = Ellipsoid::new(9e307, 3e307).unwrap();
    assert!((unequal.mean_radius().unwrap() / 7e307 - 1.).abs() < 1e-15);
    let sphere = Ellipsoid::new(6e307, 6e307).unwrap();
    let d =
      crate::geodesic_distance_on_ellipsoid(sphere, Point::new(0., 0.).unwrap(), Point::new(0., 1.).unwrap()).unwrap();
    assert_eq!(d.meters(), 1.0471975511965977e306);
  }

  #[test]
  fn reject_nonfinite_distances_from_extreme_models() {
    let origin = Point::new(0., 0.).unwrap();
    for (a, b, lat, lon) in [(1., 1e-20, 1., 1.), (5.9e307, 5.9e307, 0., 180.)] {
      let model = Ellipsoid::new(a, b).unwrap();
      let dest = Point::new(lat, lon).unwrap();
      let error = crate::geodesic_distance_on_ellipsoid(model, origin, dest).unwrap_err();
      assert!(matches!(error, GeodistError::InvalidDistance(d) if !d.is_finite()));
    }
  }

  #[test]
  fn ellipsoid_rejects_inverted_axes() {
    let result = Ellipsoid::new(6_300_000.0, 7_000_000.0);
    assert!(matches!(
      result,
      Err(GeodistError::InvalidEllipsoid {
        semi_major: 6_300_000.0,
        semi_minor: 7_000_000.0
      })
    ));
  }

  #[test]
  fn bounding_box_accepts_ordered_ranges() {
    let bbox = BoundingBox::new(-1.0, 1.0, -2.0, 2.0).unwrap();
    let inside = Point::new(0.0, 0.0).unwrap();
    let outside = Point::new(10.0, 0.0).unwrap();
    assert!(bbox.contains(&inside));
    assert!(!bbox.contains(&outside));
  }

  #[test]
  fn bounding_box_accepts_antimeridian_wrap() {
    let bbox = BoundingBox::new(-10.0, 10.0, 170.0, -170.0).unwrap();
    assert!(bbox.wraps_antimeridian());
    assert!(bbox.contains(&Point::new(0.0, 175.0).unwrap()));
    assert!(bbox.contains(&Point::new(0.0, -175.0).unwrap()));
    assert!(!bbox.contains(&Point::new(0.0, -90.0).unwrap()));
  }

  #[test]
  fn bounding_box_checks_point3d_coordinates() {
    let bbox = BoundingBox::new(-1.0, 1.0, -2.0, 2.0).unwrap();
    let inside = Point3D::new(0.0, 0.0, 250.0).unwrap();
    let outside = Point3D::new(10.0, 0.0, 0.0).unwrap();

    assert!(bbox.contains_3d(&inside));
    assert!(!bbox.contains_3d(&outside));
  }

  #[test]
  fn bounding_box_rejects_unordered_ranges() {
    let result = BoundingBox::new(1.0, -1.0, 0.0, 1.0);
    assert!(matches!(
      result,
      Err(GeodistError::InvalidBoundingBox {
        min_lat: 1.0,
        max_lat: -1.0,
        min_lon: 0.0,
        max_lon: 1.0,
      })
    ));
  }
}
