//! Propeller installation loss on the SR20 G6 trial.
//!
//! The takeoff fit uses thrust and advance ratio. A second, smaller loss
//! through climb comes from the five original handbook fit points. Neither
//! the source of the residual nor the real installation efficiency is known.
//! See tools/sr20g6/takeoff.md and docs/sr20g6/validation-1.38.md.

use crate::num::{clamp, min};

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
    /// End of the original takeoff fade. The residual has a separate fade.
    pub fade_to: f64,
}

impl Default for Loss {
    fn default() -> Self {
        Self {
            share: 0.17,
            // Preserve the 1.35 static and low-speed roll fit.
            fade_from: 0.302,
            fade_to: 0.495,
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

    /// Total fraction removed at advance ratio J. The 1.5% residual and
    /// the original takeoff loss overlap. Blend them without adding both
    /// losses. The value and slope match at takeoff = 2 * residual.
    pub fn share_at(&self, j: f64) -> f64 {
        if !self.valid() || !j.is_finite() {
            return 0.0;
        }
        let takeoff = self.share
            * (1.0 - smooth_step((j - self.fade_from) / (self.fade_to - self.fade_from)));
        // A reduced diagnostic loss must still allow a true zero setting.
        let residual = 0.015 * min(1.0, self.share / 0.17) * (1.0 - smooth_step((j - 0.65) / 0.10));
        if takeoff >= 2.0 * residual {
            takeoff
        } else {
            residual + takeoff * takeoff / (4.0 * residual)
        }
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

/// Estimated slipstream contribution to tail pitching moment (N m, nose up).
/// The fitted arm represents the residual tail load after native aerodynamics.
/// See airframe.md for the calibration and its limits.
pub fn wash_moment_nm(
    thrust_n: f64,
    speed_mps: f64,
    rho: f64,
    flaps: f64,
    arm_m: f64,
    alpha_deg: f64,
) -> f64 {
    if !(0.0..=MAX_THRUST_N).contains(&thrust_n)
        || !(0.0..=150.0).contains(&speed_mps)
        || !(0.1..=1.6).contains(&rho)
        || !(0.0..=1.0).contains(&flaps)
        || !(0.0..=1.5).contains(&arm_m)
        || !alpha_deg.is_finite()
    {
        return 0.0;
    }
    let area = core::f64::consts::FRAC_PI_4 * DIAMETER_M * DIAMETER_M;
    let q = 0.5 * rho * speed_mps * speed_mps;
    let q_area = q * area;
    if q_area <= 0.0 {
        return 0.0;
    }
    // Scale the clean tail load with net thrust. Its coefficient is
    // capped at high disk loading and tends to zero with thrust. Avoid
    // gating the clean contribution on T/(q A): its steep slope reversed
    // the pilot input vs speed trend in 1.28.
    // The residual arm falls as the free stream becomes dominant. Keep
    // the low-speed cleanup fit, but attenuate both partial and full
    // power together. This cannot amplify the slope with thrust.
    let exposure = 1.0 / (1.0 + (q - 1180.0).max(0.0) / 1650.0);
    let load = (exposure * thrust_n).min(0.60 * q_area);
    // Bound the flapped residual by the free-stream pressure available
    // above the native low-speed fit. A pressure cap can limit the effect
    // of more thrust, but cannot reverse it partway through a power ramp.
    // The second notch extends the common load to lower dynamic
    // pressure. Interpolate on actual travel, with a shared slope so
    // that the second notch makes no difference once both caps clear.
    let second = (2.0 * flaps - 1.0).max(0.0);
    let onset_pa = 1180.0 - 50.0 * second;
    let excess = (q_area - onset_pa * area).max(0.0);
    let flapped = load.min(0.65 * excess);
    let blend = (2.0 * flaps).min(1.0);
    let tail_load = (1.0 - blend) * load + blend * flapped;
    // This fit is only supported in attached flow. The reference cards
    // reached 7.2 degrees, the clean warning came at 10.5 degrees. Blend
    // back to native aerodynamics before extrapolating into separation.
    let attached = 1.0 - smooth_step((alpha_deg.abs() - 8.0) / 2.5);
    arm_m * tail_load * attached
}

fn smooth_step(value: f64) -> f64 {
    let u = clamp(value, 0., 1.);
    u * u * (3.0 - 2.0 * u)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clean_wash_has_no_loading_cliff() {
        // Compare pitching moment coefficients as the propeller unloads.
        // At fixed q*A each extra N must add at most arm N m. The old
        // loading blend multiplied that slope several times near 100 KIAS.
        let q_area = 0.5 * 55.0 * 55.0 * core::f64::consts::FRAC_PI_4 * DIAMETER_M.powi(2);
        let mut previous = 0.;
        for i in 1..=1000 {
            let thrust = f64::from(i) * q_area / 1000.;
            let now = wash_moment_nm(thrust, 55., 1., 0., 1.10, 5.) / q_area;
            assert!((0.0..=0.001100001).contains(&(now - previous)));
            previous = now;
        }
    }

    #[test]
    fn approach_load_is_native_with_flaps_but_clean_load_is_continuous() {
        let moment = |t, v, f| wash_moment_nm(t, v, 1., f, 1.10, 2.);
        assert_eq!(moment(710., 45., 1.), 0.);
        assert_eq!(moment(710., 45., 0.5), 0.);
        assert_eq!(moment(710., 45., 0.25), moment(710., 45., 0.) * 0.5);
        for n in 650..=1250 {
            let t = f64::from(n);
            assert_eq!(moment(t, 48., 0.), 1.1 * t);
        }
        assert_eq!(moment(1100., 60., 1.), moment(1100., 60., 0.));
        for flaps in [0., 0.25, 0.5, 0.75, 1.] {
            for speed in [42., 46., 48., 50., 52., 55., 60.] {
                let mut prev = 0.;
                for n in (0..3500).step_by(5) {
                    let next = moment(f64::from(n), speed, flaps);
                    assert!((0.0..=5.500001).contains(&(next - prev)));
                    prev = next;
                }
            }
        }
    }

    #[test]
    fn power_step_and_flapped_pressure_slope_are_bounded() {
        let moment = |t, q: f64, f| wash_moment_nm(t, (2. * q).sqrt(), 1., f, 1.1, 3.);
        // Recorded light level and climb thrusts at the same dynamic pressure.
        let step = moment(1850., 1450., 0.) - moment(900., 1450., 0.);
        assert!((750.0..900.0).contains(&step));
        // Preserve the middle of the reverse sweep as the propeller unloads.
        // The first pressure taper fell to 1,576 N m and flattened the trend.
        assert!(moment(1779., 1454., 0.) > 1650.);
        // At the last notch the low-speed differential must still be present.
        assert!(moment(1970., 1190., 0.) - moment(1970., 1190., 0.5) > 2050.);
        for flap in [0.5, 0.75, 1.] {
            for q in 950..2000 {
                let pressure = f64::from(q);
                let delta = moment(1350., pressure + 1., flap) - moment(1350., pressure, flap);
                assert!(delta.abs() <= 2.1);
            }
        }
    }

    #[test]
    fn wash_is_limited_to_attached_flow() {
        let moment = |alpha| wash_moment_nm(2000., 48., 1., 0., 1.1, alpha);
        assert!(moment(7.2) > 0.);
        assert_eq!(moment(7.2), moment(8.));
        assert_eq!(moment(9.25), moment(8.) / 2.);
        for a in [10.5, 12.8, 15.9, -12., f64::NAN] {
            assert_eq!(moment(a), 0.);
        }
    }

    #[test]
    fn wash_is_continuous_and_bounded_through_the_blend() {
        let mut previous = 0.0;
        for n in 0..4000 {
            let m = wash_moment_nm(f64::from(n), 48., 1., 0., 1.10, 6.);
            assert!(m >= previous && m - previous < 6.);
            assert!(m <= 1.10 * f64::from(n));
            previous = m;
        }
    }

    #[test]
    fn wash_depends_on_disk_loading_and_actual_flap_position() {
        let moment = |n, v, flap| wash_moment_nm(n, v, 1.0, flap, 0.6, 6.);
        let clean = moment(2000., 48., 0.);
        assert!((1140.0..1160.0).contains(&clean));
        assert_eq!(moment(2000., 48., 0.25), clean * 0.5);
        assert_eq!(moment(2000., 48., 0.5), 0.);
        assert!(moment(2000., 48., 1.) > 0.);
        assert_eq!(moment(2000., 46., 1.), 0.);
        assert!((360.0..365.).contains(&moment(1200., 75., 0.)));
        assert_eq!(moment(1200., 75., 1.), moment(1200., 75., 0.));
        let half = moment(1600., 51., 0.5);
        let full = moment(1600., 51., 1.);
        assert!(0. < half && half < full && full < moment(1600., 51., 0.));
        assert!((moment(1600., 51., 0.75) - (half + full) / 2.).abs() < 1e-9);
        assert_eq!(moment(1600., 65., 0.5), moment(1600., 65., 1.));
        assert_eq!(moment(1600., 55., 1.1), 0.);
        assert_eq!(moment(4000., 0., 0.), 0.);
        assert_eq!(moment(3000., 30., 0.), moment(5000., 30., 0.));
        assert_eq!(moment(-300., 30., 0.), 0.);
        assert_eq!(moment(f64::NAN, 30., 0.), 0.);
        assert_eq!(moment(2000., 48., f64::NAN), 0.);
        assert_eq!(wash_moment_nm(2000., 48., 0., 0., 0.6, 6.), 0.);
        assert_eq!(wash_moment_nm(2000., 48., 1., 0., 0., 6.), 0.);
    }

    #[test]
    fn flat_then_faded() {
        let loss = Loss::default();
        assert_eq!(loss.share_at(0.0), 0.17);
        assert_eq!(loss.share_at(0.302), 0.17);
        assert!((loss.share_at(0.3985) - 0.085).abs() < 1e-9);
        assert_eq!(loss.share_at(0.495), 0.015);
        assert_eq!(loss.share_at(0.65), 0.015);
        assert!((loss.share_at(0.70) - 0.0075).abs() < 1e-12);
        assert_eq!(loss.share_at(0.75), 0.0);
        assert_eq!(loss.share_at(0.9), 0.0);
        assert_eq!(loss.share_at(f64::NAN), 0.0);
    }

    #[test]
    fn full_curve_decreases_without_a_step_at_the_takeoff_blend() {
        let loss = Loss::default();
        let mut previous = loss.share;
        let mut derivative = 0.;
        let dx = 0.00001;
        for i in 0..=100_000 {
            let j = i as f64 * dx;
            let old = loss.share * (1. - smooth_step((j - 0.302) / (0.495 - 0.302)));
            let new = loss.share_at(j);
            let slope = (new - previous) / dx;
            assert!((old..=previous).contains(&new), "J={j}");
            assert!(new - old <= 0.015000001);
            assert!((slope - derivative).abs() < 0.001);
            if j <= 0.44 || j >= 0.75 {
                assert_eq!(new, old);
            }
            derivative = slope;
            previous = new;
        }
    }

    #[test]
    fn no_residual_when_disabled_or_invalid() {
        for share in [0., 0.001, 0.01, 0.1, 0.17, 0.3] {
            let loss = Loss {
                share,
                ..Loss::default()
            };
            assert_eq!(loss.share_at(0.), share);
            assert!(loss.share_at(0.55) <= share);
            assert!(loss.share_at(0.55) <= 0.015);
            assert_eq!(loss.share_at(0.75), 0.);
            assert_eq!(loss.share_at(f64::INFINITY), 0.);
        }
        for share in [f64::NAN, -0.1, 0.31] {
            let loss = Loss {
                share,
                ..Loss::default()
            };
            assert_eq!(loss.share_at(0.6), 0.);
        }
    }

    #[test]
    fn force_follows_thrust_and_advance_ratio() {
        let loss = Loss::default();
        assert!((loss.force_n(4000.0, 0.0, 2700.0) - 680.0).abs() < 1e-9);
        // 96 KIAS climb at sea level and 2700 rpm: J about 0.58.
        assert_eq!(loss.force_n(2500.0, 49.4, 2700.0), 37.5);
        assert_eq!(loss.force_n(2500.0, 65.0, 2700.0), 0.0);
        assert_eq!(loss.force_n(-300.0, 49.4, 2700.0), 0.0);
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
