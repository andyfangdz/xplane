//! P/N 11934-005, Reissue A, pp. 5-11 and 5-12. Both tables have a
//! common 60, 70, ... KIAS scale and different KCAS stations per flap.

use crate::book_data::{AIRSPEED, AIRSPEED_ALTERNATE, AirspeedBand};

/// Installation error, knots, at station `i`.
pub fn error(band: &AirspeedBand, i: i32) -> f64 {
    60.0 + 10.0 * f64::from(i) - band.kcas[i as usize]
}

/// Shape-preserving Hermite tangents for the installation error. Flatten
/// local extrema and the ends so the extensions meet the chart smoothly.
pub fn slope(band: &AirspeedBand, i: i32) -> f64 {
    if i == 0 || i == band.count - 1 {
        return 0.0;
    }
    let i = i as usize;
    let a = band.kcas[i] - band.kcas[i - 1];
    let b = band.kcas[i + 1] - band.kcas[i];
    let left = 10.0 / a - 1.0;
    let right = 10.0 / b - 1.0;
    if left * right <= 0.0 {
        return 0.0;
    }
    3.0 * (a + b) / ((2.0 * b + a) / left + (2.0 * a + b) / right)
}

/// Installation error, knots, to add to `kcas` for one flap column.
pub fn correction(band: &AirspeedBand, kcas: f64) -> f64 {
    if kcas <= band.kcas[0] {
        let u = kcas / band.kcas[0];
        return error(band, 0) * u * u * (3.0 - 2.0 * u);
    }
    for i in 1..band.count {
        let k = i as usize;
        if kcas > band.kcas[k] {
            continue;
        }
        let span = band.kcas[k] - band.kcas[k - 1];
        let u = (kcas - band.kcas[k - 1]) / span;
        let v = 1.0 - u;
        return error(band, i - 1) * v * v * (1.0 + 2.0 * u)
            + error(band, i) * u * u * (1.0 + 2.0 * v)
            + span * u * v * (v * slope(band, i - 1) - u * slope(band, i));
    }
    error(band, band.count - 1)
}

/// Indicated airspeed for a calibrated airspeed and flap position.
///
/// The SDK adapter should release ownership on invalid sensor data. No
/// correction is applied here to negative, nonfinite or invalid inputs.
#[allow(clippy::manual_range_contains)]
pub fn indicated_kias(kcas: f64, flaps_ratio: f64, alternate_static: bool) -> f64 {
    if !(kcas > 0.0 && kcas.is_finite() && flaps_ratio >= 0.0 && flaps_ratio <= 1.0) {
        return kcas;
    }
    let bands = if alternate_static {
        &AIRSPEED_ALTERNATE
    } else {
        &AIRSPEED
    };
    let i = if flaps_ratio < 0.5 { 0 } else { 1 };
    let f = 2.0 * flaps_ratio - f64::from(i);
    let left = correction(&bands[i as usize], kcas);
    let right = correction(&bands[i as usize + 1], kcas);
    kcas + left + f * (right - left)
}

#[cfg(test)]
mod tests;
