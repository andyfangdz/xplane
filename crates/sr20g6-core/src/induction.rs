//! The induction air path: the filter, impact ice on it and the alternate
//! air door. See condition.md.
//!
//! POH 7-32 and 7-36: induction air passes a dry paper filter; pulling ALT
//! AIR opens a door on the induction manifold that bypasses the filter and
//! admits warm, unfiltered air. POH 3-19: a gradual loss of manifold pressure
//! and eventual roughness may come from intake ice, and alternate air
//! provides air if the normal source is blocked or the filter is iced over.
//! The handbook gives no figures for either. The growth, melt and pressure
//! loss below are estimates.

use crate::num::{clamp, max};

/// Filter ice gathered per unit of airframe ice ratio. The inlet is a
/// stagnation point and the paper element holds what it catches, so it
/// blocks well before the wing carries a serious load. Estimate.
pub const ICE_GAIN: f64 = 6.0;
/// Below this outside air temperature ice can form, deg C.
pub const FREEZING_C: f64 = 2.0;
/// Blockage melted per second per degree above freezing. Estimate.
pub const MELT_PER_C_S: f64 = 1.0 / 600.0;
/// Share of the throttle opening a fully blocked filter takes away.
pub const BLOCKED_LOSS: f64 = 0.85;
/// Warming of air drawn through the alternate door from inside the cowling,
/// deg C. Estimate, applied to the engine deck's temperature correction.
pub const ALT_WARMING_C: f64 = 15.0;
/// Blockage of the selectable "restricted intake" fault.
pub const RESTRICTED: f64 = 0.3;

/// One reading for [`Induction::step`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct InductionSample {
    /// Airframe ice ratio as the simulator reports it, 0..1.
    pub airframe_ice: f64,
    /// Outside air temperature, deg C.
    pub oat_c: f64,
    /// The alternate air door is open.
    pub alternate: bool,
    /// A blockage selected as a fault, 0..1.
    pub fault: f64,
}

/// Filter ice through a flight.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Induction {
    /// Ice on the filter, 0..1.
    pub ice: f64,
    /// Airframe ice on the previous step, None before the first.
    pub last_airframe: Option<f64>,
    /// Blockage of the normal path, 0..1.
    pub blockage: f64,
    /// Multiplier on the throttle opening this step.
    pub opening: f64,
}

impl Induction {
    /// Advance by `dt` seconds and return the multiplier on the throttle
    /// opening. With the alternate door open the filter is bypassed, so the
    /// blockage no longer matters; the simulator applies its own pressure
    /// loss for the unrammed alternate path.
    pub fn step(&mut self, s: &InductionSample, dt: f64) -> f64 {
        if dt > 0.0 && dt <= 1.0 && s.airframe_ice.is_finite() && s.oat_c.is_finite() {
            let grown = match self.last_airframe {
                Some(last) => max(0.0, s.airframe_ice - last),
                None => 0.0,
            };
            self.last_airframe = Some(s.airframe_ice);
            if s.oat_c < FREEZING_C {
                self.ice += ICE_GAIN * grown;
            } else {
                self.ice -= dt * (s.oat_c - FREEZING_C) * MELT_PER_C_S;
            }
            self.ice = clamp(self.ice, 0.0, 1.0);
        }
        self.blockage = max(self.ice, clamp(s.fault, 0.0, 1.0));
        self.opening = if s.alternate {
            1.0
        } else {
            1.0 - BLOCKED_LOSS * self.blockage
        };
        self.opening
    }

    /// Temperature the engine deck should use for its induction air.
    pub fn intake_oat(oat_c: f64, alternate: bool) -> f64 {
        if alternate {
            oat_c + ALT_WARMING_C
        } else {
            oat_c
        }
    }
}

#[cfg(test)]
mod tests;
