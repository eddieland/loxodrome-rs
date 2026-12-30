//! Tiny arithmetic kernel. NaN marks a checked gap only in this test harness.
#![cfg_attr(target_arch = "wasm32", no_std)]

#[cfg(target_arch = "wasm32")]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    core::arch::wasm32::unreachable()
}

#[cfg(not(raw))]
mod typed {
    #[derive(Clone, Copy)]
    pub struct Length(pub f64);
    pub struct Slope(pub f64);

    impl core::ops::Add for Length {
        type Output = Self;
        fn add(self, rhs: Self) -> Self {
            Self(self.0 + rhs.0)
        }
    }

    pub fn slope(fall: Length, run: Length) -> Option<Slope> {
        if run.0 == 0.0 {
            return None;
        }
        Some(Slope((fall.0 * 1000.0) / run.0))
    }
}

#[cfg(not(raw))]
#[no_mangle]
pub extern "C" fn grade(fall: f64, run: f64) -> f64 {
    use typed::{slope, Length};
    slope(Length(fall), Length(run)).map_or(f64::NAN, |q| q.0)
}

#[cfg(raw)]
#[no_mangle]
pub extern "C" fn grade(fall: f64, run: f64) -> f64 {
    if run == 0.0 { f64::NAN } else { (fall * 1000.0) / run }
}

#[no_mangle]
pub extern "C" fn nearest(value: f64) -> f64 {
    let whole = value as i64;
    let rest = value - whole as f64;
    (whole + i64::from(rest >= 0.5) - i64::from(rest <= -0.5)) as f64
}

#[cfg(bad)]
fn mistakes(x: typed::Length, y: typed::Slope, z: Option<typed::Length>) {
    let _ = x + y;
    let _ = x + z;
}
