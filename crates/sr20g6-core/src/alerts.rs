//! Crew alert conditions measured by the plugin itself: pitot heat, flap
//! overspeed, starter, parking brake, oil pressure, brake temperature and
//! carbon monoxide.
//!
//! POH 2-9, 3-21, 3-35/36, 3A-8/9 and 3A-18..22. Inputs are measured
//! simulator quantities unless explicitly selected as test inputs in
//! Systems. Each alert depends only on its own inputs: a lost input (NaN)
//! clears that alert and its timer and leaves the others alone. The crew
//! alerting system in [`crate::cas`] reads these levels.

use crate::eis::limits::{self, Band};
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
    /// Oil pressure out of range: 3 below 25 or above 115 psi, 2 from 25 to
    /// 55 psi above 1000 RPM.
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

/// One frame of inputs. NaN marks a lost measurement.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sample {
    /// Pitot heat switch on.
    pub heat_on: bool,
    /// Pitot heater drawing current.
    pub heat_power: bool,
    /// Outside air temperature, C.
    pub oat_c: f64,
    /// Indicated airspeed, kt.
    pub kias: f64,
    /// Flap position, percent.
    pub flap_pct: f64,
    /// Seconds the starter has been engaged, 0 when it is not.
    pub starter_s: f64,
    /// Parking brake: 1 set, 0 released.
    pub parked: f64,
    /// Indicated oil pressure, psi.
    pub oil_psi: f64,
    /// Engine speed, RPM.
    pub rpm: f64,
    /// Brake temperature, F.
    pub brake_f: f64,
    /// Carbon monoxide, ppm.
    pub co_ppm: f64,
}

impl Default for Sample {
    fn default() -> Self {
        Self {
            heat_on: false,
            heat_power: false,
            oat_c: f64::NAN,
            kias: f64::NAN,
            flap_pct: f64::NAN,
            starter_s: 0.0,
            parked: f64::NAN,
            oil_psi: f64::NAN,
            rpm: f64::NAN,
            brake_f: f64::NAN,
            co_ppm: f64::NAN,
        }
    }
}

/// Oil pressure alert level for a pressure and engine speed: 3 below 25 or
/// above 115 psi whatever the speed, so the warning shows before start; 2
/// from 25 to 55 psi above 1000 RPM (POH 2-9 note b, 3-21, 3A-8). A lost
/// pressure is 0; a lost speed only drops the caution.
pub fn oil_level(psi: f64, rpm: f64) -> f64 {
    if !psi.is_finite() {
        return 0.0;
    }
    match limits::oil_pressure(max(psi, 0.0), rpm) {
        Band::Red => 3.0,
        // The high yellow arc is a gauge colour only, not a caution.
        Band::Yellow if psi < limits::OIL_PRESSURE_SCALE.green_low => 2.0,
        _ => 0.0,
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

    /// Re-evaluate every alert after `seconds`. An alert whose input is lost
    /// is off and its timer restarts; the others carry on.
    pub fn update(&mut self, seconds: f64, s: &Sample) {
        let timed = |trigger: bool, timer: &mut f64, limit: f64| {
            *timer = if trigger {
                min(*timer + seconds, limit)
            } else {
                0.0
            };
            *timer >= limit - 1.0e-6
        };
        let level = |on: bool, value: f64| if on { value } else { 0.0 };
        self.heat = level(s.heat_on && !s.heat_power, 2.0);
        // NaN compares false, so a lost temperature never counts as cold.
        self.required = level(
            timed(!s.heat_on && s.oat_c < 5.0, &mut self.cold_s, 15.0),
            2.0,
        );
        let flaps = s.flap_pct;
        self.overspeed = level(
            timed(
                (flaps >= 99.0 && s.kias > 115.0) || ((flaps - 50.0).abs() < 1.0 && s.kias > 155.0),
                &mut self.fast_s,
                5.0,
            ),
            2.0,
        );
        self.starter = if s.starter_s > 30.0 + 1.0e-6 {
            3.0
        } else if s.starter_s > 15.0 + 1.0e-6 {
            2.0
        } else {
            0.0
        };
        self.park = level(s.parked >= 0.5, 2.0);
        self.oil = oil_level(s.oil_psi, s.rpm);
        let warm = timed(s.brake_f >= 270.0, &mut self.hot_s, 5.0);
        self.brake = if s.brake_f > 293.0 {
            3.0
        } else if warm {
            2.0
        } else {
            0.0
        };
        self.co = level(s.co_ppm > 50.0, 3.0);
    }
}

#[cfg(test)]
mod tests;
