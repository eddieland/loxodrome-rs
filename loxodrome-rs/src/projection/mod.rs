//! The formulas behind [`ProjectedCrs`](crate::ProjectedCrs), one file each.
//!
//! A formula takes valid degrees and gives metres, or `None` where its map
//! ends. It knows no EPSG code and no error type.

pub mod web_mercator;
