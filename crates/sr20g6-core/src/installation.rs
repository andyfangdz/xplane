//! Propeller installation loss at low advance ratio.
//!
//! X-Plane's blade-element propeller on this airframe gives about 4,240 N of
//! static thrust at 200 shaft hp, a figure of merit near 0.71. With a paved,
//! dry rolling coefficient the handbook's take-off ground rolls then come out
//! about a fifth short, while the climb tables, flown at advance ratios above
//! about 0.55, already match. Cowled light-aircraft installations usually
//! reach a static figure of merit nearer 0.5: blockage and the blade roots
//! inside the spinner cost thrust mostly when the inflow is slow.
//!
//! The model removes a fixed share of the simulator's propeller thrust up to
//! a first advance ratio and fades it out smoothly by a second one. The share
//! and the two ratios are fitted to the handbook take-off distances; see
//! `tools/sr20g6/takeoff.md`.

use crate::num::clamp;

/// Propeller diameter, m (74 in, type certificate maximum).
pub const DIAMETER_M: f64 = 1.8796;

/// Static thrust is about 4 kN; anything above this is a bad reading.
pub const MAX_THRUST_N: f64 = 20_000.0;

/// The fitted share and the advance ratios where its fade starts and ends.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Loss {
    /// Share of the propeller thrust removed at low advance ratio, 0 to 0.3.
    pub share: f64,
    /// Advance ratio where the fade starts.
    pub fade_from: f64,
    /// Advance ratio where the loss has gone.
    pub fade_to: f64,
}

impl Default for Loss {
    fn default() -> Self {
        Self {
            share: 0.21,
            fade_from: 0.35,
            fade_to: 0.48,
        }
    }
}

impl Loss {
    /// Whether the parameters can be used.
    pub fn valid(&self) -> bool {
        self.share >= 0.0
            && self.share <= 0.3
            && self.fade_from >= 0.0
            && self.fade_to > self.fade_from
            && self.fade_to <= 1.0
    }

    /// Share removed at advance ratio `j`: flat, then a smoothstep to zero.
    /// Invalid parameters or inputs remove nothing.
    pub fn share_at(&self, j: f64) -> f64 {
        if !self.valid() || !(j.is_finite()) {
            return 0.0;
        }
        let u = clamp(
            (j - self.fade_from) / (self.fade_to - self.fade_from),
            0.0,
            1.0,
        );
        self.share * (1.0 - u * u * (3.0 - 2.0 * u))
    }

    /// Force, N, to subtract from the propeller thrust: positive, opposing
    /// thrust. Zero when the propeller is not producing forward thrust or the
    /// inputs are unusable.
    pub fn force_n(&self, thrust_n: f64, airspeed_mps: f64, rpm: f64) -> f64 {
        // Thrust beyond MAX_THRUST_N is not this engine: a bad reading.
        if !(thrust_n > 0.0
            && thrust_n < MAX_THRUST_N
            && rpm > 300.0
            && rpm < 4000.0
            && airspeed_mps.is_finite())
        {
            return 0.0;
        }
        let j = advance_ratio(airspeed_mps, rpm);
        thrust_n * self.share_at(j)
    }
}

/// Advance ratio V / (n D), with `n` in revolutions per second. Negative
/// airspeed counts as zero.
pub fn advance_ratio(airspeed_mps: f64, rpm: f64) -> f64 {
    let v = if airspeed_mps > 0.0 {
        airspeed_mps
    } else {
        0.0
    };
    v / (rpm / 60.0 * DIAMETER_M)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn flat_then_faded() {
        let loss = Loss::default();
        assert_eq!(loss.share_at(0.0), 0.21);
        assert_eq!(loss.share_at(0.35), 0.21);
        assert!((loss.share_at(0.415) - 0.105).abs() < 1e-9);
        assert_eq!(loss.share_at(0.48), 0.0);
        assert_eq!(loss.share_at(0.9), 0.0);
        assert_eq!(loss.share_at(f64::NAN), 0.0);
    }

    #[test]
    fn force_follows_thrust_and_advance_ratio() {
        let loss = Loss::default();
        assert!((loss.force_n(4000.0, 0.0, 2700.0) - 840.0).abs() < 1e-9);
        // 96 KIAS climb at sea level and 2700 rpm: J about 0.58.
        assert_eq!(loss.force_n(2500.0, 49.4, 2700.0), 0.0);
        assert_eq!(loss.force_n(-300.0, 20.0, 2700.0), 0.0);
        assert_eq!(loss.force_n(3000.0, 20.0, 0.0), 0.0);
        assert_eq!(loss.force_n(f64::NAN, 20.0, 2700.0), 0.0);
        assert_eq!(loss.force_n(3000.0, f64::NAN, 2700.0), 0.0);
        assert_eq!(loss.force_n(1e30, 0.0, 2700.0), 0.0);
        assert_eq!(loss.force_n(f64::INFINITY, 0.0, 2700.0), 0.0);
    }

    #[test]
    fn invalid_parameters_remove_nothing() {
        let wide = Loss {
            share: 0.5,
            ..Loss::default()
        };
        assert_eq!(wide.share_at(0.0), 0.0);
        let reversed = Loss {
            fade_from: 0.6,
            fade_to: 0.5,
            ..Loss::default()
        };
        assert_eq!(reversed.force_n(3000.0, 0.0, 2700.0), 0.0);
    }

    #[test]
    fn advance_ratio_at_lift_off() {
        // 75 KIAS at sea level, 2700 rpm.
        let j = advance_ratio(38.6, 2700.0);
        assert!((j - 0.456).abs() < 0.002);
        assert_eq!(advance_ratio(-5.0, 2700.0), 0.0);
    }
}
