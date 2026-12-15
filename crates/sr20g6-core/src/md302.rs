//! The MD302 standby attitude module on the left bolster.
//!
//! Sources, by document and section (figures in our own words):
//! * POH 11934-005 7-19 and 7-20: powered through STDBY ATTD A (ESS BUS 1)
//!   and STDBY ATTD B (MAIN BUS 1), paralleled through diodes; a red X
//!   replaces attitude it cannot show; its barometric setting follows the
//!   Garmin setting and can be turned by hand.
//! * Mid-Continent MD302 pilot's guide 9017846: about five seconds of
//!   power-up test before flight mode (p. 2); on loss of aircraft power it
//!   runs at once from its internal battery (p. 30), at least 60 minutes
//!   when charged (pp. 30 and 39); a low-battery symbol below 20 % (p. 31);
//!   on the ground with no airspeed sensed it counts 60 seconds down and
//!   switches off unless told to stay on (p. 32); power off by hand only on
//!   its battery (p. 28); it recharges from aircraft power (p. 37).
//!
//! Estimates: the recharge rate (two hours from empty), and "no airspeed
//! sensed" as below 20 KIAS, the bottom of its airspeed tape. The guide gives
//! no separate attitude alignment time, so the five-second test is all the
//! start-up there is. Its own failure is a training input.

use crate::num::{clamp, max};

/// Seconds of power-up test before the module shows anything.
pub const START_S: f64 = 5.0;
/// Seconds the ground shutdown counts down.
pub const COUNTDOWN_S: f64 = 60.0;
/// Minutes of battery a charged module guarantees.
pub const CAPACITY_MIN: f64 = 60.0;
/// Minutes to recharge from empty. An estimate.
pub const RECHARGE_MIN: f64 = 120.0;
/// Charge below which the low-battery symbol shows.
pub const LOW_CHARGE: f64 = 0.2;
/// Indicated airspeed below which it senses none, knots. An estimate.
pub const NO_AIRSPEED_KT: f64 = 20.0;

/// What the module is doing. The discriminants are the published numbers.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(i32)]
pub enum Mode {
    /// Dark.
    #[default]
    Off = 0,
    /// Power-up test, nothing shown yet.
    Starting = 1,
    /// Running on aircraft power.
    Aircraft = 2,
    /// Running on its own battery.
    Battery = 3,
    /// On its battery on the ground with no airspeed: counting down to off.
    Countdown = 4,
}

/// One step's inputs.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Inputs {
    /// Either breaker feed has power.
    pub powered: bool,
    /// On the ground.
    pub on_ground: bool,
    /// Its own indicated airspeed, knots. NaN when unknown.
    pub airspeed_kt: f64,
}

/// The module's state.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Md302 {
    /// What it is doing.
    pub mode: Mode,
    /// Battery charge, 0..1.
    pub charge: f64,
    /// Minutes a full battery lasts. A test may shorten it.
    pub capacity_min: f64,
    /// Seconds into the power-up test.
    pub start_s: f64,
    /// Seconds left before the ground shutdown.
    pub countdown_s: f64,
    /// The pilot chose to keep it on at the ground shutdown prompt.
    pub keep_on: bool,
    /// The module itself has failed (training).
    pub failed: bool,
    /// No step has run yet this flight.
    pub fresh: bool,
}

impl Default for Md302 {
    fn default() -> Self {
        Self {
            mode: Mode::Off,
            charge: 1.0,
            capacity_min: CAPACITY_MIN,
            start_s: 0.0,
            countdown_s: COUNTDOWN_S,
            keep_on: false,
            failed: false,
            fresh: true,
        }
    }
}

impl Md302 {
    /// Advance by `dt` seconds.
    pub fn step(&mut self, dt: f64, inputs: &Inputs) {
        let dt = if dt > 0.0 { dt } else { 0.0 };
        let fresh = self.fresh;
        self.fresh = false;
        if inputs.powered {
            self.charge = clamp(self.charge + dt / (RECHARGE_MIN * 60.0), 0.0, 1.0);
            self.countdown_s = COUNTDOWN_S;
            self.keep_on = false;
            self.mode = match self.mode {
                // A flight that begins powered starts with the module running.
                Mode::Off if fresh => Mode::Aircraft,
                Mode::Off => {
                    self.start_s = 0.0;
                    Mode::Starting
                }
                Mode::Starting => {
                    self.start_s += dt;
                    if self.start_s >= START_S {
                        Mode::Aircraft
                    } else {
                        Mode::Starting
                    }
                }
                _ => Mode::Aircraft,
            };
            return;
        }
        if self.mode == Mode::Off {
            return;
        }
        // On its own battery, at once.
        if self.mode == Mode::Starting {
            self.start_s += dt;
            if self.start_s >= START_S {
                self.mode = Mode::Battery;
            }
        } else if self.mode == Mode::Aircraft {
            self.mode = Mode::Battery;
        }
        let capacity = max(self.capacity_min, 0.01);
        self.charge = clamp(self.charge - dt / (capacity * 60.0), 0.0, 1.0);
        if self.charge <= 0.0 {
            self.off();
            return;
        }
        let no_airspeed = inputs.airspeed_kt.is_nan() || inputs.airspeed_kt < NO_AIRSPEED_KT;
        if inputs.on_ground && no_airspeed && !self.keep_on && self.mode != Mode::Starting {
            if self.mode != Mode::Countdown {
                self.mode = Mode::Countdown;
                self.countdown_s = COUNTDOWN_S;
            }
            self.countdown_s -= dt;
            if self.countdown_s <= 0.0 {
                self.off();
            }
        } else if self.mode == Mode::Countdown {
            self.mode = Mode::Battery;
            self.countdown_s = COUNTDOWN_S;
        }
    }

    fn off(&mut self) {
        self.mode = Mode::Off;
        self.start_s = 0.0;
        self.countdown_s = COUNTDOWN_S;
        self.keep_on = false;
    }

    /// The pilot answers the ground shutdown prompt with ON.
    pub fn stay_on(&mut self) {
        if self.mode == Mode::Countdown {
            self.keep_on = true;
            self.mode = Mode::Battery;
            self.countdown_s = COUNTDOWN_S;
        }
    }

    /// The pilot switches it off. Only possible on its own battery.
    pub fn power_off(&mut self) {
        if matches!(self.mode, Mode::Battery | Mode::Countdown) {
            self.off();
        }
    }

    /// Attitude, altitude and airspeed are shown.
    pub fn showing(&self) -> bool {
        !self.failed && matches!(self.mode, Mode::Aircraft | Mode::Battery | Mode::Countdown)
    }

    /// Running from its own battery.
    pub fn on_battery(&self) -> bool {
        matches!(self.mode, Mode::Battery | Mode::Countdown)
    }

    /// The low-battery symbol.
    pub fn low_battery(&self) -> bool {
        self.mode != Mode::Off && self.charge < LOW_CHARGE
    }

    /// Minutes of battery left at the full rate.
    pub fn minutes(&self) -> f64 {
        self.charge * self.capacity_min
    }
}

#[cfg(test)]
mod tests;
