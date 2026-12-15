//! Feed from the selected tank as it runs dry, and air in the lines after
//! it has. See condition.md.
//!
//! POH 3-10 and 3-19: on a power loss switch tanks and turn the fuel pump
//! on; switching tanks may cure starvation in one tank. The simulator stops
//! the engine when the selected tank is empty and starts drawing again when
//! another tank is selected. Before a tank is empty its outlet uncovers in
//! turns and gusts, so the engine surges and fuel flow fluctuates. After it
//! has run dry the lines hold air until a pump pushes it through. Neither
//! handbook gives figures; the quantities and times here are estimates.

use crate::num::clamp;

/// Fuel left in the selected tank when surging starts, US gal. Estimate.
pub const SURGE_GAL: f64 = 0.4;
/// Seconds of air in the lines after the engine has run a tank dry.
pub const AIR_S: f64 = 8.0;
/// How much faster the electric boost pump clears the lines than the
/// engine-driven pump alone.
pub const BOOST_GAIN: f64 = 4.0;

/// One reading for [`FuelFeed::step`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct FeedSample {
    /// Fuel in the selected tank, US gal, or NaN with no tank selected.
    pub selected_gal: f64,
    /// The simulator reports its engine running.
    pub running: bool,
    /// Engine speed.
    pub rpm: f64,
    /// The electric boost pump runs.
    pub boost: bool,
}

/// Feed state through a flight.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct FuelFeed {
    /// Seconds of air left in the lines.
    pub air_s: f64,
    /// Surging from an uncovering outlet, 0..1.
    pub surge: f64,
    /// The selected tank ran dry while the engine ran.
    pub starved: bool,
    /// Phase of the surge, radians.
    pub phase: f64,
    /// Running on the previous step.
    pub was_running: bool,
}

impl FuelFeed {
    /// Advance by `dt` seconds. Returns the fraction of power lost.
    pub fn step(&mut self, s: &FeedSample, dt: f64) -> f64 {
        if !(dt > 0.0 && dt <= 1.0 && s.rpm.is_finite()) {
            return 0.0;
        }
        let gal = if s.selected_gal.is_finite() {
            s.selected_gal
        } else {
            0.0
        };
        // An engine that stops with a dry tank selected has starved.
        if self.was_running && !s.running && gal < 0.01 {
            self.starved = true;
            self.air_s = AIR_S;
        }
        self.was_running = s.running;
        self.surge = clamp((SURGE_GAL - gal) / SURGE_GAL, 0.0, 1.0);
        if gal >= 0.01 && self.air_s > 0.0 {
            // Fuel available again: a turning pump pushes the air through.
            let pumping = if s.rpm > 500.0 { 1.0 } else { 0.0 };
            let rate = pumping + if s.boost { BOOST_GAIN } else { 0.0 };
            self.air_s = (self.air_s - dt * rate).max(0.0);
            if self.air_s == 0.0 {
                self.starved = false;
            }
        }
        if !s.running {
            return 0.0;
        }
        self.phase = (self.phase + dt * 4.4) % std::f64::consts::TAU;
        let wave = 0.5 + 0.5 * self.phase.sin();
        let surging = self.surge * self.surge * 0.8 * wave * wave;
        let lines = 0.9 * clamp(self.air_s / AIR_S, 0.0, 1.0);
        clamp(surging.max(lines), 0.0, 0.96)
    }
}

#[cfg(test)]
mod tests;
