//! Crew alert conditions.
//!
//! POH 3-35/36, 3A-9 and 3A-18..22. Inputs are measured simulator
//! quantities unless explicitly selected as test inputs in Systems.

use crate::num::{clamp, max, min};

/// Alert levels (0 off, 2 caution, 3 warning) with their timers and the
/// brake temperature estimate.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Alerts {
    /// Seconds of cold air without pitot heat.
    pub cold_s: f64,
    /// Seconds above the flap speed limit.
    pub fast_s: f64,
    /// Seconds with the brakes at or above 270 F.
    pub hot_s: f64,
    /// Pitot heat selected but not heating.
    pub heat: f64,
    /// Pitot heat required.
    pub required: f64,
    /// Flap overspeed.
    pub overspeed: f64,
    /// Starter engaged.
    pub starter: f64,
    /// Parking brake set.
    pub park: f64,
    /// Oil pressure out of range.
    pub oil: f64,
    /// Brake temperature.
    pub brake: f64,
    /// Carbon monoxide.
    pub co: f64,
    /// Brake temperature estimate in degrees F, NaN when unknown.
    pub brake_f: f64,
}

impl Default for Alerts {
    fn default() -> Self {
        Self {
            cold_s: 0.0,
            fast_s: 0.0,
            hot_s: 0.0,
            heat: 0.0,
            required: 0.0,
            overspeed: 0.0,
            starter: 0.0,
            park: 0.0,
            oil: 0.0,
            brake: 0.0,
            co: 0.0,
            brake_f: f64::NAN,
        }
    }
}

impl Alerts {
    /// Advance the brake temperature estimate by `seconds`.
    #[allow(clippy::too_many_arguments)]
    pub fn wheel(
        &mut self,
        seconds: f64,
        air_f: f64,
        speed: f64,
        drag: f64,
        left: f64,
        right: f64,
        contact: bool,
    ) {
        if !(air_f + speed + drag + left + right).is_finite() {
            self.brake_f = f64::NAN;
            return;
        }
        if !self.brake_f.is_finite() {
            self.brake_f = air_f;
        }
        // Single thermal mass for the pair. Approximate rolling resistance
        // and exclude unbraked deceleration, reverse taxi and airborne loads.
        let watts = if contact && speed > 0.0 && max(left, right) > 0.01 {
            clamp(drag - 180.0, 0.0, 14000.0) * speed
        } else {
            0.0
        };
        self.brake_f = air_f
            + (self.brake_f - air_f) * (-seconds / 600.0).exp()
            + 1.8 * watts * seconds / 9000.0;
    }

    /// Re-evaluate every alert after `seconds`. Offline clears all alerts
    /// and timers but keeps the brake temperature estimate.
    #[allow(clippy::too_many_arguments)]
    pub fn update(
        &mut self,
        seconds: f64,
        online: bool,
        heat_on: bool,
        heat_power: bool,
        oat_c: f64,
        kias: f64,
        flap_pct: f64,
        starter_s: f64,
        parked: bool,
        pressure: f64,
        temp_f: f64,
        ppm: f64,
    ) {
        if !online {
            let residual = self.brake_f;
            *self = Alerts::default();
            self.brake_f = residual;
            return;
        }
        let timed = |trigger: bool, timer: &mut f64, limit: f64| {
            *timer = if trigger {
                min(*timer + seconds, limit)
            } else {
                0.0
            };
            *timer >= limit - 1.0e-6
        };
        let level = |on: bool, value: f64| if on { value } else { 0.0 };
        self.heat = level(heat_on && !heat_power, 2.0);
        self.required = level(timed(!heat_on && oat_c < 5.0, &mut self.cold_s, 15.0), 2.0);
        self.overspeed = level(
            timed(
                (flap_pct >= 99.0 && kias > 115.0)
                    || ((flap_pct - 50.0).abs() < 1.0 && kias > 155.0),
                &mut self.fast_s,
                5.0,
            ),
            2.0,
        );
        self.starter = if starter_s > 30.0 + 1.0e-6 {
            3.0
        } else if starter_s > 15.0 + 1.0e-6 {
            2.0
        } else {
            0.0
        };
        self.park = level(parked, 2.0);
        self.oil = level(pressure < 25.0 || pressure > 115.0, 3.0);
        let warm = timed(temp_f >= 270.0, &mut self.hot_s, 5.0);
        self.brake = if temp_f > 293.0 {
            3.0
        } else if warm {
            2.0
        } else {
            0.0
        };
        self.co = level(ppm > 50.0, 3.0);
    }
}

#[cfg(test)]
mod tests;
