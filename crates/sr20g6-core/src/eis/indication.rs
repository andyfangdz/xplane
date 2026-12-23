//! SR20 G6 percent-power indication. This estimate is confined to the
//! displays. The engine, governor and maintenance model use shaft power.
//!
//! The inputs follow POH 7-36. Coefficients are a fit to recorded E1 %Pwr
//! using tools/sr20g6/reference_indication.py. They describe an indication and
//! must never be used to calculate a flight or performance target.

/// Estimate percent power inside the observed operating region. Lower
/// and upper bounds reject starts, cutoffs and extrapolation. Display
/// code separately handles failed instruments and the shaft fallback.
pub fn estimate(rpm: f64, map: f64, altitude_ft: f64, oat_c: f64, gph: f64) -> Option<f64> {
    if !(rpm > 700.
        && rpm < 2720.
        && map > 7.
        && map < 31.6
        && altitude_ft > -2000.
        && altitude_ft < 12500.
        && oat_c > -50.
        && oat_c < 55.
        && (0.6..=23.).contains(&gph))
    {
        return None;
    }
    let n = (rpm - 2500.) * 0.001;
    let m = map - 20.;
    let t = (oat_c - 15.) * 0.01;
    let pct = 51.743
        + 29.813 * n
        + 4.158 * m
        + 1.424 * n * m
        + 4.417 * n * n
        + 0.888 * altitude_ft * 0.001
        + (-9.491 - 0.738 * m - 2.442 * n) * t
        - 0.032 * (gph - 11.);
    // A stationary throttle plate and a windmilling propeller can give
    // plausible pressure and RPM during a rapid interruption of fuel.
    (gph >= 0.105 * pct).then_some(pct.max(0.))
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Indicator {
    reading: Option<f64>,
    previous: f64,
}

impl Indicator {
    pub fn value(&self) -> Option<f64> {
        self.reading
    }

    /// One update per unpaused frame. A short lag approximates the
    /// transient recorder response. It is a calibration choice. The actual
    /// display refresh interval remains unknown. Interpolate the input
    /// between valid samples so the response is stable across frame rates.
    pub fn sample(&mut self, input: Option<f64>, dt: f64) {
        let Some(value) = input.filter(|v| v.is_finite()) else {
            *self = Self::default();
            return;
        };
        let reading = match self.reading {
            Some(_) if dt == 0. => return,
            Some(old) if dt > 0. && dt <= 1. => {
                let x = dt / 0.18;
                let gain = -(-x).exp_m1();
                let ramp = 1. - gain / x;
                old + gain * (self.previous - old) + ramp * (value - self.previous)
            }
            _ => value,
        };
        self.reading = Some(reading);
        self.previous = value;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pressure_speed_and_air_data_track_the_fitted_surface() {
        for (rpm, map, h, oat, gph, expected) in [
            (2500., 20., 0., 15., 11., 51.743),
            (2670., 29., 0., 15., 20., 96.25158),
            (2500., 22.5, 5000., 10., 11.5, 67.1288),
            (950., 12.8, 0., 20., 2.2, 2.36092),
            (2400., 10., 1500., 8., 5., 10.30455),
            (2300., 20., 500., 25., 8.8, 45.57122),
        ] {
            let power = estimate(rpm, map, h, oat, gph).unwrap();
            assert!((power - expected).abs() < 0.00001);
        }
        assert_eq!(estimate(1000., 8., 0., 15., 2.), Some(0.));
    }

    #[test]
    fn reject_unsampled_engine_conditions_or_bad_inputs() {
        let reference = [2500., 23., 1000., 15., 12.];
        for i in 0..5 {
            for invalid in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
                let mut x = reference;
                x[i] = invalid;
                let [rpm, map, h, oat, fuel] = x;
                assert_eq!(estimate(rpm, map, h, oat, fuel), None);
            }
        }
        for rpm in [0., 695., 2720.] {
            assert_eq!(estimate(rpm, 22., 0., 18., 11.), None);
        }
        for flow in [0., 0.55, 3., 26.] {
            assert_eq!(estimate(2650., 28., 0., 18., flow), None);
        }
    }

    #[test]
    fn loss_pause_and_gap_cannot_replay_a_stale_value() {
        let mut meter = Indicator::default();
        meter.sample(Some(40.), 0.1);
        meter.sample(Some(70.), 0.);
        assert_eq!(meter.value(), Some(40.));
        meter.sample(None, 0.);
        assert_eq!(meter.value(), None);
        meter.sample(Some(52.), 0.03);
        assert_eq!(meter.value(), Some(52.));
        meter.sample(Some(75.), 1.01);
        assert_eq!(meter.value(), Some(75.));
        meter.sample(Some(f64::NAN), 0.1);
        assert_eq!(meter.value(), None);
    }

    #[test]
    fn a_linear_input_has_the_same_response_at_one_and_ninety_hz() {
        for hz in [1, 10, 24, 30, 60, 90] {
            let mut meter = Indicator::default();
            let mut prior = 0.;
            for step in 0..=hz {
                let value = 15. + 40. * f64::from(step) / f64::from(hz);
                meter.sample(Some(value), 1. / f64::from(hz));
                let out = meter.value().unwrap();
                assert!(out >= prior && out <= value);
                prior = out;
            }
            assert!((prior - (55. - 7.2 * (1. - (-1.0_f64 / 0.18).exp()))).abs() < 1e-8);
        }
    }
}
