//! Handbook references for the simulator panel. These functions consume
//! measured conditions. They do not drive the aircraft or its instruments.

pub use crate::book_data::*;
use crate::num::{clamp, min};

/// A cruise-table lookup.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Cruise {
    pub valid: bool,
    pub power_pct: f64,
    pub ktas: f64,
    pub gph: f64,
    pub flow_valid: bool,
}

/// A climb-table lookup.
#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct Climb {
    pub valid: bool,
    pub kias: f64,
    pub fpm: f64,
}

/// Standard-day temperature, C, at a pressure altitude.
pub fn isa_c(pa_ft: f64) -> f64 {
    15.0 - 0.00198 * pa_ft
}

/// Linear interpolation from `a` to `b`.
pub fn mix(a: f64, b: f64, f: f64) -> f64 {
    a + f * (b - a)
}

/// Interpolation between two cruise settings.
pub fn mix_setting(a: Setting, b: Setting, f: f64) -> Setting {
    // Keep round-off at a published knot from pulling in a different mixture
    // technique with a numerically tiny weight. Zero marks unavailable flow.
    if f <= 1e-6 {
        return a;
    }
    if f >= 1.0 - 1e-6 {
        return b;
    }
    let flow_ok = a.gph > 0.0 && b.gph > 0.0 && (a.power_pct > 75.0) == (b.power_pct > 75.0);
    Setting {
        power_pct: mix(a.power_pct, b.power_pct, f),
        ktas: mix(a.ktas, b.ktas, f),
        gph: if flow_ok { mix(a.gph, b.gph, f) } else { 0.0 },
    }
}

/// Split a bounded zero-based grid coordinate. At an exact knot, use only
/// that row, including when the next row has a different operating envelope.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Axis {
    pub lo: i32,
    pub hi: i32,
    pub fraction: f64,
}

impl Axis {
    /// The rows either side of `x` and the weight of the upper one.
    pub fn new(x: f64) -> Self {
        let lo = x as i32;
        Self {
            lo,
            hi: x.ceil() as i32,
            fraction: x - f64::from(lo),
        }
    }
}

/// POH 5-31..32, at 2600 lb. 2700 RPM is tabulated only at maximum MAP.
#[allow(clippy::manual_range_contains)]
pub fn cruise(pa_ft: f64, oat_c: f64, rpm: f64, map_inhg: f64) -> Cruise {
    let delta = oat_c - isa_c(pa_ft);
    let high = (rpm - 2700.0).abs() <= 25.0;
    if !(pa_ft >= 2000.0
        && pa_ft <= 14000.0
        && delta.abs() <= 30.0 + 1e-9
        && (high || (rpm - 2500.0).abs() <= 25.0)
        && map_inhg.is_finite())
    {
        return Cruise::default();
    }

    let h = Axis::new((pa_ft - 2000.0) / 2000.0);
    let a = &CRUISE_BANDS[h.lo as usize];
    let b = &CRUISE_BANDS[h.hi as usize];
    // Align corresponding rows by MAP below WOT. Do not invent the
    // missing low-power cells where the altitude bands have different sizes.
    let drop = mix(a.wot, b.wot, h.fraction) - map_inhg;
    let last = if high {
        0
    } else {
        min(a.last_step, b.last_step)
    };
    if drop < -0.05 || drop > 1.1 * f64::from(last) + 0.05 {
        return Cruise::default();
    }
    let m = Axis::new(clamp(drop / 1.1, 0.0, f64::from(last)));
    let t = Axis::new(1.0 + clamp(delta / 30.0, -1.0, 1.0));
    let at_altitude = |band: &CruiseBand| {
        let at_map = |i: i32| {
            let cells = if high {
                &band.high
            } else {
                &band.normal[i as usize]
            };
            mix_setting(cells[t.lo as usize], cells[t.hi as usize], t.fraction)
        };
        mix_setting(at_map(m.lo), at_map(m.hi), m.fraction)
    };
    let row = mix_setting(at_altitude(a), at_altitude(b), h.fraction);
    Cruise {
        valid: true,
        power_pct: row.power_pct,
        ktas: row.ktas,
        gph: row.gph,
        flow_valid: row.gph > 0.0,
    }
}

/// Temporary Change 21-01, pp. 19-20, 23-24 and 29-30. The flap tables
/// describe separate procedures at full power, not a continuous flap surface.
#[allow(clippy::manual_range_contains)]
pub fn climb(pa_ft: f64, oat_c: f64, weight_lb: f64, flaps_pct: f64) -> Climb {
    if !(weight_lb >= 2600.0
        && weight_lb <= 3150.0
        && oat_c >= -20.0
        && oat_c <= 50.0
        && flaps_pct >= 0.0
        && flaps_pct <= 100.0)
    {
        return Climb::default();
    }
    let detent = (flaps_pct / 50.0).round() as i32;
    if (flaps_pct - 50.0 * f64::from(detent)).abs() > 0.5
        || !(pa_ft >= 0.0 && pa_ft <= if detent == 0 { 14000.0 } else { 10000.0 })
    {
        return Climb::default();
    }

    let h = Axis::new(pa_ft / 2000.0);
    let a = &CLIMB_BANDS[detent as usize][h.lo as usize];
    let b = &CLIMB_BANDS[detent as usize][h.hi as usize];
    let w = (weight_lb - 2600.0) / 550.0;
    let rate = |i: usize| {
        mix(
            mix(a.fpm[0][i], a.fpm[1][i], w),
            mix(b.fpm[0][i], b.fpm[1][i], w),
            h.fraction,
        )
    };

    // The printed standard-day column is an additional moving temperature
    // knot. Preserve it, including where ISA falls below 0 C.
    let t = [-20.0, 0.0, 20.0, 40.0, 50.0, isa_c(pa_ft)];
    let (mut lo, mut hi) = (0, 4);
    for i in 1..=5 {
        if t[i] <= oat_c && t[i] >= t[lo] {
            lo = i;
        }
        if t[i] >= oat_c && t[i] <= t[hi] {
            hi = i;
        }
    }
    let f = if lo == hi {
        0.0
    } else {
        (oat_c - t[lo]) / (t[hi] - t[lo])
    };
    Climb {
        valid: true,
        kias: mix(a.kias, b.kias, h.fraction),
        fpm: mix(rate(lo), rate(hi), f),
    }
}

/// Temporary Change 21-01, p. 5. ISA reference, not a computed EIS arc.
#[allow(clippy::manual_range_contains)]
pub fn max_power_gph(pa_ft: f64) -> f64 {
    if !(pa_ft >= 0.0 && pa_ft <= 16000.0) {
        return 0.0;
    }
    let h = Axis::new(pa_ft / 4000.0);
    mix(MAX_GPH[h.lo as usize], MAX_GPH[h.hi as usize], h.fraction)
}

#[cfg(test)]
mod tests;
