//! Passive ground-roll braking observations.

use crate::num::{clamp, max};

/// Recorder state. The discriminants are the published phase numbers.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(i32)]
pub enum Phase {
    /// Waiting for a sustained airborne run above 50 kt.
    #[default]
    Standby = 0,
    /// Airborne fast enough; waiting for touchdown.
    Armed = 1,
    /// Measuring a ground roll.
    Rolling = 2,
    /// The roll ended at a stop.
    Stopped = 3,
    /// The roll was interrupted or a sample was unusable.
    Invalid = 4,
}

const HIGH: f64 = 50.0 * 1852.0 / 3600.0;
const LOW: f64 = 10.0 * 1852.0 / 3600.0;

/// Passive ground-roll observations. Feed one sample per simulated time step.
/// Pass the larger main-wheel skid ratio and the two final wheel brake ratios.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Recorder {
    /// Current state.
    pub phase: Phase,
    /// Ground roll distance in feet.
    pub roll_ft: f64,
    /// Mean deceleration from 50 to 10 kt, 0 until measured.
    pub decel_mps2: f64,
    /// Largest brake ratio during the roll.
    pub peak_brake: f64,
    /// Largest main-wheel skid ratio while braking.
    pub peak_skid: f64,
    contact: bool,
    air: f64,
    prev: f64,
    elapsed: f64,
    at50: f64,
    still: f64,
}

impl Default for Recorder {
    fn default() -> Self {
        Self {
            phase: Phase::Standby,
            roll_ft: 0.0,
            decel_mps2: 0.0,
            peak_brake: 0.0,
            peak_skid: 0.0,
            contact: false,
            air: 0.0,
            prev: 0.0,
            elapsed: 0.0,
            at50: -1.0,
            still: 0.0,
        }
    }
}

impl Recorder {
    /// Return to standby and clear every measurement.
    pub fn reset(&mut self) {
        *self = Recorder::default();
    }

    /// Record one sample of `dt` seconds.
    pub fn step(
        &mut self,
        dt: f64,
        speed_mps: f64,
        main_contact: bool,
        left_ratio: f64,
        right_ratio: f64,
        skid_ratio: f64,
    ) {
        if dt == 0.0 {
            return;
        }
        let v = speed_mps;
        if !(dt > 0.0
            && dt <= 0.5
            && v >= 0.0
            && v.is_finite()
            && left_ratio.is_finite()
            && right_ratio.is_finite()
            && skid_ratio.is_finite())
        {
            self.air = 0.0;
            if self.phase == Phase::Armed || self.phase == Phase::Rolling {
                self.reject();
            }
            return;
        }
        if self.phase == Phase::Rolling && !main_contact {
            self.reject();
        }
        if self.phase != Phase::Armed && self.phase != Phase::Rolling {
            self.air = if !main_contact && v > HIGH {
                self.air + dt
            } else {
                0.0
            };
            if self.air + 1e-9 >= 3.0 {
                self.reset();
                self.phase = Phase::Armed;
            }
            return;
        }
        if !main_contact {
            // Discard an isolated contact flag before sustained touchdown.
            if self.contact || v <= HIGH {
                self.reset();
                if v > HIGH {
                    self.phase = Phase::Armed;
                }
            }
            return;
        }
        let brake = clamp(max(left_ratio, right_ratio), 0.0, 1.0);
        if !self.contact {
            if v <= HIGH {
                self.reset();
                return;
            }
            self.contact = true;
            self.prev = v;
            self.peak_brake = brake;
            return;
        }
        // Integrate from the first contact sample, including the confirmation
        // interval. Interpolate speed crossings inside a frame in sim time.
        let crossing =
            |r: &Recorder, speed: f64| r.elapsed + dt * ((r.prev - speed) / (r.prev - v));
        if self.at50 < 0.0 && self.prev > HIGH && v <= HIGH {
            self.at50 = crossing(self, HIGH);
        }
        if self.at50 >= 0.0 && self.decel_mps2 == 0.0 && self.prev > LOW && v <= LOW {
            self.decel_mps2 = (HIGH - LOW) / (crossing(self, LOW) - self.at50);
        }
        self.elapsed += dt;
        if self.elapsed >= 0.12 {
            self.phase = Phase::Rolling;
        }
        self.roll_ft += 0.5 * (self.prev + v) * dt / 0.3048;
        self.peak_brake = max(self.peak_brake, brake);
        if self.elapsed >= 0.25 && brake > 0.01 {
            self.peak_skid = max(self.peak_skid, clamp(skid_ratio, 0.0, 1.0));
        }
        self.still = if v <= 0.25 && self.prev <= 0.25 {
            self.still + dt
        } else {
            0.0
        };
        self.prev = v;
        if self.still + 1e-9 >= 1.0 {
            self.phase = Phase::Stopped;
        }
    }

    fn reject(&mut self) {
        self.reset();
        self.phase = Phase::Invalid;
    }
}

#[cfg(test)]
mod tests;
