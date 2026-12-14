//! Time to the end of the active flight plan.
//!
//! Garmin 190-02183-03 Rev A pp. 265, 269. Estimate ETE to the end of the
//! remaining active flight plan at present groundspeed. X-Plane's fms1_act_eta
//! and gps_dme_time_min refer only to the fix currently being flown to.

use crate::num::clamp;

/// A missing estimate.
pub const UNAVAILABLE: f64 = f64::NAN;

/// Bit mask of the usable GPS paths: 1 for GPS 1, 2 for GPS 2.
///
/// Each GIA contains its own receiver (11934-005, 7-76). A failure
/// scheduled for later is not an active fault. The pilot's integrated
/// flight plan can still be used with either receiver available.
pub const fn sources(gps1: i32, gps2: i32, gia1: i32, gia2: i32) -> i32 {
    (if gps1 != 6 && gia1 != 6 { 1 } else { 0 }) | (if gps2 != 6 && gia2 != 6 { 2 } else { 0 })
}

/// Cached destination ETE.
///
/// X-Plane can retain the target, TO flag and a changing distance during
/// a dual receiver failure. Check the sources BEFORE using a cached ETE.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Forecast {
    /// Hours to the destination, or NaN.
    pub hours: f64,
    /// Seconds until the next estimate.
    pub delay: f64,
    /// Source mask used for the current estimate.
    pub receivers: i32,
}

impl Default for Forecast {
    fn default() -> Self {
        Self {
            hours: UNAVAILABLE,
            delay: 0.0,
            receivers: 0,
        }
    }
}

impl Forecast {
    /// Advance by `dt` seconds. `estimate_hours(distance_nm, knots)` is called
    /// at most once a second, or at once when the sources change.
    #[allow(clippy::too_many_arguments)]
    pub fn update(
        &mut self,
        dt: f64,
        paths: i32,
        has_distance: bool,
        fromto: i32,
        sequencing: i32,
        distance_nm: f64,
        knots: f64,
        mut estimate_hours: impl FnMut(f64, f64) -> f64,
    ) {
        if paths <= 0
            || paths > 3
            || !has_distance
            || (fromto != 1 && fromto != 2)
            || sequencing != 0
            || !distance_nm.is_finite()
            || distance_nm < 0.0
            || !knots.is_finite()
            || knots <= 0.0
        {
            *self = Self::default();
            return;
        }
        let mut stale = self.receivers != paths;
        if !stale {
            self.delay -= dt;
            stale = self.delay <= 0.0;
        }
        if stale {
            self.receivers = paths;
            self.hours = estimate_hours(distance_nm, knots);
            self.delay = 1.0;
        }
    }
}

/// A flight plan entry.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Fix {
    /// Latitude, degrees.
    pub lat: f64,
    /// Longitude, degrees.
    pub lon: f64,
    /// -1 for user coordinates or while the SDK resolves the navaid.
    pub nav_ref: i32,
}

impl Fix {
    /// True when the coordinates are on the globe.
    pub fn valid(&self) -> bool {
        self.lat >= -90.0 && self.lat <= 90.0 && self.lon >= -180.0 && self.lon <= 180.0
    }
}

/// Great-circle distance between two fixes, nautical miles.
pub fn leg_nm(a: &Fix, b: &Fix) -> f64 {
    if !a.valid() || !b.valid() {
        return UNAVAILABLE;
    }
    const RAD: f64 = 0.017453292519943295;
    const RADIUS_NM: f64 = 6371008.8 / 1852.0;
    let dy = ((b.lat - a.lat) * RAD / 2.0).sin();
    let dx = ((b.lon - a.lon) * RAD / 2.0).sin();
    let h = dy * dy + (a.lat * RAD).cos() * (b.lat * RAD).cos() * dx * dx;
    2.0 * RADIUS_NM * clamp(h, 0.0, 1.0).sqrt().asin()
}

/// Hours to the end of the active plan. `read(i)` returns plan entry `i`.
///
/// Do not append approach entries blindly. The GPS keeps procedures in a
/// separate plan, without a leg type or missed-approach boundary in this API.
/// Negative active indexes can also indicate a loaded but inactive plan.
pub fn estimate(
    active_nm: f64,
    knots: f64,
    count: i32,
    active: i32,
    approach_count: i32,
    gps_ref: i32,
    mut read: impl FnMut(i32) -> Fix,
) -> f64 {
    if !active_nm.is_finite()
        || active_nm < 0.0
        || !knots.is_finite()
        || knots <= 0.0
        || approach_count != 0
        || count < 0
    {
        return UNAVAILABLE;
    }
    if count == 0 {
        // A standalone Direct-To can report a GPS navaid without an FPL.
        return if gps_ref >= 0 {
            active_nm / knots
        } else {
            UNAVAILABLE
        };
    }
    if active < 0 || active >= count {
        return UNAVAILABLE;
    }
    let mut from = read(active);
    if !from.valid() {
        return UNAVAILABLE;
    }
    // An off-plan Direct-To must never silently inherit the previous route.
    // Wait for the asynchronously resolved active reference to agree if
    // the GPS identifies a navaid. User-coordinate legs can have neither.
    if gps_ref != from.nav_ref {
        return UNAVAILABLE;
    }
    let mut nm = active_nm;
    for i in active + 1..count {
        let to = read(i);
        if !to.valid() {
            return UNAVAILABLE;
        }
        nm += leg_nm(&from, &to);
        from = to;
    }
    let hours = nm / knots;
    if hours.is_finite() {
        hours
    } else {
        UNAVAILABLE
    }
}

#[cfg(test)]
mod tests;
