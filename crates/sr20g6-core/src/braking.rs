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

/// Brake friction coefficient by ground speed.
///
/// X-Plane models a braked wheel as a friction coefficient alone. One value
/// cannot both hold the full-power run-up the maintenance manual and the
/// short-field take-off call for and give the handbook's landing ground roll
/// with maximum braking: the run-up needs about 0.35 to 0.4, the landing roll
/// about a quarter. Disc brakes hold more torque static than sliding, and
/// the handbook rolls come from flight-test technique rather than wheel-lock
/// braking, so the coefficient is high at a standstill and fades to the
/// fitted rolling value above walking pace. A second smooth transition
/// models the observed difference in effective deceleration across rolling
/// speeds. These are simulator fits, not measured tire coefficients.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Authority {
    /// Coefficient at a standstill.
    pub hold: f64,
    /// Rolling coefficient up to 20 m/s.
    pub rolling: f64,
    /// Rolling coefficient from 34 m/s.
    pub fast: f64,
    /// Ground speed where the fade starts, m/s.
    pub fade_from_mps: f64,
    /// Ground speed where the rolling value is reached, m/s.
    pub fade_to_mps: f64,
}

impl Default for Authority {
    fn default() -> Self {
        Self {
            hold: 0.75,
            rolling: 0.269,
            fast: 0.215,
            fade_from_mps: 0.5,
            fade_to_mps: 3.0,
        }
    }
}

impl Authority {
    /// Whether the parameters can be used.
    pub fn valid(&self) -> bool {
        self.hold > 0.0
            && self.hold <= 1.5
            && self.rolling > 0.0
            && self.rolling <= self.hold
            && self.fast > 0.0
            && self.fast <= self.rolling
            && self.fade_from_mps >= 0.0
            && self.fade_to_mps > self.fade_from_mps
            && self.fade_to_mps <= 20.0
    }

    /// Coefficient at ground speed `speed_mps`, or NaN when the parameters
    /// or the speed are unusable.
    pub fn coefficient(&self, speed_mps: f64) -> f64 {
        if !self.valid() || !speed_mps.is_finite() {
            return f64::NAN;
        }
        let v = if speed_mps < 0.0 {
            -speed_mps
        } else {
            speed_mps
        };
        // No wheel switches or aircraft configuration inputs. Blend with
        // zero slopes at the endpoints and preserve the static hold law.
        if v >= 20.0 {
            let t = clamp((v - 20.0) / 14.0, 0.0, 1.0);
            return self.rolling + (self.fast - self.rolling) * t * t * (3.0 - 2.0 * t);
        }
        let u = clamp(
            (v - self.fade_from_mps) / (self.fade_to_mps - self.fade_from_mps),
            0.0,
            1.0,
        );
        self.hold + (self.rolling - self.hold) * u * u * (3.0 - 2.0 * u)
    }
}

/// Rolling brake torque proxy. The native coefficient multiplies wheel load,
/// whereas available disc torque at a given pressure is roughly independent
/// of load. Keep a bounded share of that response during symmetric braking.
/// Neither skid, aircraft configuration nor pedal commands are modified.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct MainLoad {
    /// Combined filtered main-wheel reaction in newtons, zero when unloaded.
    pub newtons: f64,
}

impl MainLoad {
    /// The two 1,115.26 lbf main strut reference loads.
    const REFERENCE_N: f64 = 2.0 * 1115.26 * 4.44822;

    /// Smooth individual tire impulses before changing a shared coefficient.
    pub fn step(&mut self, dt: f64, left_n: f64, right_n: f64) {
        if !(dt > 0.0
            && dt <= 1.0
            && left_n >= 0.0
            && right_n >= 0.0
            && left_n + right_n > 0.0
            && left_n + right_n <= 60_000.0)
        {
            self.newtons = 0.0;
            return;
        }
        let sum = left_n + right_n;
        if self.newtons == 0.0 {
            self.newtons = sum;
        } else {
            self.newtons += dt / (0.16 + dt) * (sum - self.newtons);
        }
    }

    /// Use only the pressure common to both pedals. Keep taxi, static hold
    /// and unbraked steering on the original speed law. The bounds limit the
    /// response to partial unloading and to very large touchdown loads.
    pub fn factor(&self, mps: f64, left: f64, right: f64) -> f64 {
        if !(self.newtons > 0.0
            && self.newtons <= 60_000.0
            && mps.is_finite()
            && (0.0..=1.0).contains(&left)
            && (0.0..=1.0).contains(&right))
        {
            return 1.0;
        }
        let common = if left < right { left } else { right };
        let u = clamp((mps.abs() - 3.0) / 7.0, 0.0, 1.0);
        // Approximate disk torque with the inverse main reaction, capped to
        // retain native tire limits. Let the pressure build progressively
        // on a partial squeeze. No skid, wheel speed or distance feedback.
        let load = clamp(Self::REFERENCE_N / self.newtons - 1.0, -0.25, 0.50);
        let share = common * u * u * (3.0 - 2.0 * u);
        1.0 + share * (load - 1.25 * (1.0 - common))
    }
}

#[cfg(test)]
mod tests;
