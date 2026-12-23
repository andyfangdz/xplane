//! Friction and pumping loss of the engine when the airflow drives it.
//!
//! X-Plane scales the loss with one ratio, where 1.0 is a Continental IO-550.
//! Left there, the idling engine of this aircraft held the propeller back
//! harder than a dead one and glided worse (8.2 against 8.9 to 1 at 100 KIAS,
//! session `SR20FE_SQ2`). See `tools/sr20g6/trial.md`.

use crate::{installation::advance_ratio, num::clamp};

/// Effective unpowered loss in the simulator, fitted to POH Figure 3-1.
/// The original 0.38 was fitted with the donor's 2,000 RPM demand.
/// The native lever now requests 2,500 RPM at idle. The propeller reaches
/// its fine stop at both handbook points.
pub const DEAD: f64 = 0.28;

/// A constant ratio of 0.28 gave about 62 to 77 Nm of resisting
/// torque from 1,810 to 2,223 RPM near the test altitude. In that
/// range X-Plane's torque scales nearly as loss ratio times RPM.
/// Approximate a constant pumping torque up to the point where the
/// native friction term dominates. The scale 0.30 at 2,000 RPM is
/// a fit to simulated power absorption, not a measured engine curve.
/// Bound the low-speed extrapolation at the original coefficient.
pub fn windmilling(rpm: f64) -> f64 {
    if !rpm.is_finite() || rpm <= 0.0 {
        return 1.0;
    }
    clamp(0.30 * 2000.0 / rpm, DEAD, 0.38)
}

/// The ratio of a seized engine. The simulator's own seizure only cuts the
/// power; with the engine failed, three already stopped the propeller at 70
/// KIAS (session `SR20FE_SQ6`), and this leaves a margin for higher speeds.
pub const SEIZED: f64 = 10.0;

/// The ratio at idle: the displacement of the IO-390 over that of the IO-550,
/// since the loss at a given speed goes with displacement. No measurement of
/// this engine's idle drag is available.
pub const IDLE: f64 = 390.0 / 552.0;

/// Power lever travel over which the idle ratio gives way to the simulator's
/// own. Wide enough that opening the throttle always adds power.
pub const LEVER: (f64, f64) = (0.10, 0.40);

/// Advance ratios over which the airflow takes over the propeller. The idle
/// setting in the aircraft file was matched to the handbook's 700 to 750 RPM
/// at a standstill with a ratio of 1, so ground running is left alone.
pub const ADVANCE: (f64, f64) = (0.40, 0.60);

fn rise(value: f64, (from, to): (f64, f64)) -> f64 {
    clamp((value - from) / (to - from), 0.0, 1.0)
}

/// The ratio for a firing engine, 1 where the simulator's own loss applies.
pub fn firing(lever: f64, airspeed_mps: f64, rpm: f64) -> f64 {
    if !(lever.is_finite() && airspeed_mps.is_finite() && rpm > 0.0 && rpm.is_finite()) {
        return 1.0;
    }
    let driven = rise(advance_ratio(airspeed_mps, rpm), ADVANCE);
    1.0 - (1.0 - IDLE) * (1.0 - rise(lever, LEVER)) * driven
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn windmill_resistance_is_bounded_through_the_governor_range() {
        for bad in [f64::NAN, f64::INFINITY, -100., 0.] {
            assert_eq!(windmilling(bad), 1.0);
        }
        assert_eq!(windmilling(1200.), 0.38);
        assert_eq!(windmilling(1875.), 0.32);
        assert_eq!(windmilling(2000.), 0.30);
        assert_eq!(windmilling(2200.), DEAD);
        let mut prev = windmilling(500.);
        for n in 501..=2900 {
            let rpm = f64::from(n);
            let now = windmilling(rpm);
            assert!((DEAD..=0.38).contains(&now));
            assert!(now <= prev && prev - now < 0.00025);
            assert!(rpm * now >= (rpm - 1.) * prev - 1e-9);
            prev = now;
        }
    }

    #[test]
    fn a_closed_throttle_descent_uses_the_smaller_engines_loss() {
        // 100 KIAS at 5,000 ft, and 78 KIAS on the approach.
        for (v, rpm) in [(55.7, 2250.0), (42.0, 1800.0)] {
            assert!((firing(0.0, v, rpm) - 0.7065).abs() < 1e-4);
        }
        assert!(firing(0.0, 55.7, 2250.0) > DEAD);
    }

    #[test]
    fn ground_running_and_opened_throttle_keep_the_simulators_loss() {
        assert_eq!(firing(0.0, 0.0, 733.0), 1.0);
        assert_eq!(firing(0.25, 5.0, 1200.0), 1.0);
        assert_eq!(firing(LEVER.1, 60.0, 2400.0), 1.0);
        assert_eq!(firing(1.0, 80.0, 2700.0), 1.0);
        assert_eq!(firing(f64::NAN, 50.0, 2000.0), 1.0);
        assert_eq!(firing(0.0, f64::NAN, 2000.0), 1.0);
        assert_eq!(firing(0.0, 50.0, 0.0), 1.0);
    }

    /// Shaft power measured in a steady 100 KIAS descent (session
    /// `SR20FE_SQ3`, idle probe) at the two ratios around each setting.
    #[test]
    fn opening_the_throttle_always_adds_power() {
        let measured = [
            (0.00, -23.655, -16.380, 2248.0),
            (0.03, -21.330, -12.642, 2284.0),
            (0.06, -18.784, -9.333, 2337.0),
            (0.10, -14.922, -4.665, 2410.0),
            (0.15, -9.538, 1.667, 2501.0),
            (0.25, 5.753, 19.615, 2501.0),
        ];
        let mut last = f64::NEG_INFINITY;
        for (lever, full, small, rpm) in measured {
            let ratio = firing(lever, 55.7, rpm);
            let kw = small + (full - small) * (ratio - IDLE) / (1.0 - IDLE);
            assert!(kw > last + 2.0, "lever {lever}: {kw} after {last}");
            last = kw;
        }
    }

    #[test]
    fn the_ratio_changes_without_a_step() {
        let mut last = 1.0;
        for n in 0..=200 {
            let now = firing(0.0, 0.25 * f64::from(n), 1800.0);
            assert!(now <= last && last - now < 0.01);
            last = now;
        }
        for n in 0..=100 {
            let now = firing(0.004 * f64::from(n), 50.0, 1800.0);
            assert!(now >= last - 1e-12 && now - last < 0.01);
            last = now;
        }
        assert_eq!(last, 1.0);
    }
}
