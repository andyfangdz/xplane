//! Four-channel exhaust temperature indications for steady cruise and
//! mixture changes. Only the EIS uses these estimates. Do not use them to
//! drive combustion, damage, commanded fuel, or a handbook power target.
//!
//! The mean follows a fit to warm cruise recordings. Flow divided by a
//! simple induction-air proxy lets nearby power settings share one curve.
//! Channel offsets and time constants represent a group of engines. No
//! recorder identifies injector flows or mixture-lever positions.

/// Fuel flow in US gal/h at a common 2500 RPM, 22.5 in Hg and 15 C.
/// The ideal-gas scaling is an empirical proxy for trapped charge.
pub fn normalized(rpm: f64, map: f64, oat_c: f64, gph: f64) -> Option<f64> {
    if !(2350.0..=2650.0).contains(&rpm)
        || !(17.0..=28.0).contains(&map)
        || !(-45.0..=55.0).contains(&oat_c)
        || !(5.0..=22.0).contains(&gph)
    {
        return None;
    }
    let q = gph * (2500.0 / rpm) * (22.5 / map) * ((oat_c + 273.15) / 288.15);
    (7.5..=16.0).contains(&q).then_some(q)
}

/// Steady EGT, degrees F. Each probe has one calibrated temperature
/// curve. Join the two slopes through a rounded peak, with matching
/// values and derivatives at all three joins. Lean Assist sees only
/// the temperatures. It still has to find a peak in a live sweep.
pub fn equilibrium(map: f64, oat_c: f64, q: f64) -> [f64; 4] {
    // Each tuple gives offset (F), normalized flow at the top, and
    // the magnitudes of the rich and lean slopes (F per normalized gph).
    let curves = [
        (-16.0, 9.70, 59.5, 49.0),
        (2.0, 10.04, 60.5, 53.0),
        (-8.0, 10.04, 59.5, 53.0),
        (22.0, 10.00, 60.0, 59.0),
    ];
    let center = 1428.0 + 3.85 * (map - 22.5) + 1.64 * (oat_c - 10.0);
    let rich_width = 0.4;
    let lean_width = 0.3;
    curves.map(|(offset, peak, rich, lean)| {
        let d = q - peak;
        let correction = if d >= 0.0 {
            rich * (11.0 - q - (rich_width - d).max(0.0).powi(2) / (2.0 * rich_width))
                + 5.0 * (q - 12.0).max(0.0).powi(2)
        } else {
            let top = rich * (11.0 - peak - 0.5 * rich_width);
            let loss = (d * d - (d + lean_width).min(0.0).powi(2)) / (2.0 * lean_width);
            top - lean * loss
        };
        center + offset + correction
    })
}

/// Response to changing EGT. The first sample initializes all four
/// probes. Inputs must already be in range.
#[derive(Clone, Copy, Debug, Default)]
pub struct Probes(Option<[f64; 4]>);

impl Probes {
    pub fn step(&mut self, target: [f64; 4], dt: f64) -> [f64; 4] {
        const TAU: [f64; 4] = [5.1, 4.9, 5.1, 5.0];
        let value = match self.0 {
            Some(previous) if (0.0..=1.0).contains(&dt) => std::array::from_fn(|i| {
                previous[i] + (target[i] - previous[i]) * -(-dt / TAU[i]).exp_m1()
            }),
            _ => target,
        };
        self.0 = Some(value);
        value
    }
}

/// Conditions are simulator measurements. Restrict the correction to the
/// part of the recorded envelope with enough stable mixture sweeps.
#[derive(Clone, Copy, Debug)]
pub struct Cruise {
    pub running: bool,
    pub healthy: bool,
    pub rpm: f64,
    pub shaft_pct: f64,
    pub map: f64,
    pub gph: f64,
    pub pa_ft: f64,
    pub oat_c: f64,
    pub ias: f64,
    pub fpm: f64,
    pub flaps_pct: f64,
    pub oil_f: f64,
}

fn fade(lo: f64, hi: f64, v: f64) -> f64 {
    let t = ((v - lo) / (hi - lo)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

impl Cruise {
    fn active(&self) -> Option<(f64, f64)> {
        if !self.running {
            return None;
        }
        let q = normalized(self.rpm, self.map, self.oat_c, self.gph)?;
        // Shaft power at the same nominal charge as q. X-Plane can
        // lose torque while the governor still holds speed. Do not
        // sustain an exhaust correction through that loss of combustion.
        let output = self.shaft_pct * q / self.gph;
        let weight = fade(47.0, 56.0, output)
            * fade(93.0, 79.0, output)
            * fade(2350.0, 2430.0, self.rpm)
            * fade(2650.0, 2575.0, self.rpm)
            * fade(17.5, 18.5, self.map)
            * fade(27.5, 25.5, self.map)
            * fade(1200.0, 1800.0, self.pa_ft)
            * fade(9800.0, 8500.0, self.pa_ft)
            * fade(-18.0, -8.0, self.oat_c)
            * fade(35.0, 27.0, self.oat_c)
            * fade(100.0, 108.0, self.ias)
            * fade(166.0, 155.0, self.ias)
            * fade(650.0, 300.0, self.fpm.abs())
            * fade(5.0, 0.0, self.flaps_pct.abs())
            * fade(120.0, 145.0, self.oil_f)
            * fade(235.0, 218.0, self.oil_f)
            * fade(7.8, 8.7, q)
            * fade(15.5, 14.5, q);
        (weight > 0.0).then_some((q, weight))
    }
}

/// Blend only the indicated temperatures. Keep X-Plane's individual
/// deviations. Plugin plug and ignition offsets are applied separately
/// after this step. A large or invalid channel excursion bypasses it.
#[derive(Clone, Copy, Debug, Default)]
pub struct Display {
    probes: Probes,
    weight: f64,
    offset: [f64; 4],
}

impl Display {
    pub fn weight(&self) -> f64 {
        self.weight
    }

    /// The four logged simulator channels have a nearly constant
    /// relative spread in cruise. Replace their usual deviations at
    /// 1400 F while passing through differences between the probes.
    pub fn indicate(&mut self, input: &Cruise, raw: [f64; 4], dt: f64) -> [f64; 4] {
        const USUAL: [f64; 4] = [-16.0, 12.0, -4.0, 8.0];
        let mean = raw.iter().sum::<f64>() * 0.25;
        // Keep all four channels close to their ordinary relative
        // spread. A suspect probe blends back to the native reading
        // before leaving the envelope.
        let valid = (0.0..=1.0).contains(&dt) && raw.iter().all(|v| v.is_finite());
        let quality = raw.iter().enumerate().fold(1.0_f64, |w, (i, &v)| {
            w.min(fade(950.0, 1010.0, v))
                .min(fade(1690.0, 1640.0, v))
                .min(fade(45.0, 25.0, (v - mean - USUAL[i]).abs()))
        });
        let Some((q, weight)) = input.active().filter(|_| valid && quality > 0.0) else {
            *self = Self::default();
            return raw;
        };
        let fraction = weight * quality;
        if dt > 0.0 && !input.healthy {
            // A single-magneto check or fouled plug must not make the
            // earlier correction disappear in one frame. Hold the bias
            // only while the envelope still applies. Pass native changes
            // straight through and resume from the resulting indication.
            self.weight = self.weight.min(fraction);
            self.probes.0 = (self.weight > 0.0)
                .then(|| std::array::from_fn(|i| mean + USUAL[i] + self.offset[i]));
        } else if dt > 0.0 {
            let target = equilibrium(input.map, input.oat_c, q);
            let now = self.probes.step(target, dt);
            // Enter gently even after loading an already airborne aircraft.
            // The continuous boundaries handle a normal exit from cruise.
            self.weight = fraction.min(self.weight + dt / 5.0);
            // During a slow decrease from 11.9 to 9.5 gph at 6,000 ft,
            // native EGT fell by more than 300 F at nearly unchanged
            // RPM. A flat 180 F bound created artificial maxima at
            // the point of clipping. Increase only the positive bound
            // on the lean side, while power and probe checks still hold.
            // Start at the rich reference (11), reaching the full
            // allowance at the lowest calibrated curve maximum (9.7).
            let upper = 180.0 + 280.0 * fade(11.0, 9.7, q);
            self.offset = std::array::from_fn(|i| (now[i] - mean - USUAL[i]).clamp(-180.0, upper));
        }
        std::array::from_fn(|i| raw[i] + self.offset[i] * self.weight)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cruise() -> Cruise {
        Cruise {
            running: true,
            healthy: true,
            rpm: 2500.0,
            shaft_pct: 66.0,
            map: 22.5,
            gph: 11.0,
            pa_ft: 6000.0,
            oat_c: 15.0,
            ias: 123.0,
            fpm: 0.0,
            flaps_pct: 0.0,
            oil_f: 179.0,
        }
    }

    const RAW: [f64; 4] = [1384.0, 1412.0, 1396.0, 1408.0];

    #[test]
    fn smooth_on_entry_steady_warm_and_held_during_pause() {
        let mut display = Display::default();
        let mut sample = cruise();
        let target = equilibrium(sample.map, sample.oat_c, 11.0);
        for i in 0..=5 {
            let shown = display.indicate(&sample, RAW, if i == 0 { 0.0 } else { 1.0 });
            assert!((display.weight() - f64::from(i) * 0.2).abs() < 1e-9);
            for k in 0..4 {
                let delta = (target[k] - RAW[k]) * display.weight();
                assert!((shown[k] - RAW[k] - delta).abs() < 1e-9);
            }
        }
        sample.gph -= 1.0;
        assert_eq!(display.indicate(&sample, RAW, 0.0), target);
        let next = display.indicate(&sample, RAW, 0.1);
        for i in 0..4 {
            assert!(next[i] > target[i] && next[i] < target[i] + 2.0);
        }
        sample.flaps_pct = 2.5;
        display.indicate(&sample, RAW, 0.1);
        assert_eq!(display.weight(), 0.5);
        sample.flaps_pct = 5.0;
        assert_eq!(display.indicate(&sample, RAW, 0.1), RAW);
        assert_eq!(display.weight(), 0.0);
    }

    #[test]
    fn cutoff_start_climb_fault_and_reentry() {
        let mut d = Display::default();
        let s = cruise();
        for bad in [
            Cruise {
                running: false,
                ..s
            },
            Cruise {
                shaft_pct: f64::NAN,
                ..s
            },
            Cruise {
                shaft_pct: 45.0,
                ..s
            },
            Cruise {
                shaft_pct: 95.0,
                ..s
            },
            Cruise { gph: 0.0, ..s },
            Cruise { gph: 18.0, ..s },
            Cruise { rpm: 2700.0, ..s },
            Cruise { map: 13.0, ..s },
            Cruise {
                pa_ft: 10000.0,
                ..s
            },
            Cruise {
                pa_ft: f64::NAN,
                ..s
            },
            Cruise { oat_c: -20.0, ..s },
            Cruise { ias: 88.0, ..s },
            Cruise {
                flaps_pct: 50.0,
                ..s
            },
            Cruise { fpm: -810.0, ..s },
            Cruise { oil_f: 95.0, ..s },
            Cruise { oil_f: 237.0, ..s },
        ] {
            assert_ne!(d.indicate(&s, RAW, 0.1), RAW);
            assert!((d.weight() - 0.02).abs() < 1e-10);
            assert_eq!(d.indicate(&bad, RAW, 0.1), RAW);
            assert_eq!(d.weight(), 0.0);
        }
        assert_ne!(d.indicate(&s, RAW, 0.1), RAW);
        assert_eq!(d.indicate(&s, RAW, f64::NAN), RAW);
        assert_eq!(d.weight(), 0.0);
    }

    #[test]
    fn fault_holds_existing_offset_without_hiding_native_changes() {
        let mut d = Display::default();
        let c = cruise();
        let mut fault = Cruise {
            healthy: false,
            ..c
        };
        assert_eq!(d.indicate(&fault, RAW, 0.5), RAW);
        assert_eq!(d.weight(), 0.0);
        for _ in 0..5 {
            d.indicate(&c, RAW, 1.0);
        }
        let base = d.indicate(&c, RAW, 0.1);
        fault.gph += 0.3;
        let warmer = RAW.map(|v| v + 6.0);
        let indicated = d.indicate(&fault, warmer, 0.1);
        assert_eq!(indicated, base.map(|v| v + 6.0));
        let resume = d.indicate(&c, warmer, 0.1);
        assert!(resume[0] < indicated[0] && resume[0] > indicated[0] - 0.2);
        fault.ias = 98.0;
        assert_eq!(d.indicate(&fault, warmer, 0.1), warmer);
        assert_eq!(d.weight(), 0.0);
    }

    #[test]
    fn relative_channel_excursions_remain_and_large_faults_bypass() {
        let mut d = Display::default();
        let c = cruise();
        for _ in 0..5 {
            d.indicate(&c, RAW, 1.0);
        }
        let base = d.indicate(&c, RAW, 0.1);
        let mut odd = RAW;
        odd[2] -= 20.0;
        let after = d.indicate(&c, odd, 0.1);
        assert!((after[2] - after[0] - (base[2] - base[0]) + 20.0).abs() < 1e-9);
        odd[2] -= 80.0;
        assert_eq!(d.indicate(&c, odd, 1.0), odd);
        assert_eq!(d.weight(), 0.0);
        odd[2] = 0.0;
        assert_eq!(d.indicate(&c, odd, 1.0), odd);
    }

    #[test]
    fn lean_sweep_uses_probe_dynamics_and_detects_a_torque_break() {
        // 6,000 ft simulator sweep, followed by a power loss at
        // unchanged RPM. The plotted temperatures must not turn down
        // just because the native readings start falling steeply.
        let mut d = Display::default();
        let mut s = Cruise {
            map: 22.3,
            oat_c: 3.1,
            shaft_pct: 66.3,
            ..cruise()
        };
        let mut previous = [0.0; 4];
        for (flow, native, pct, seconds) in [
            (11.90, 1374.0, 66.3, 15),
            (10.77, 1421.0, 66.2, 8),
            (10.24, 1285.0, 64.7, 12),
        ] {
            s.gph = flow;
            s.shaft_pct = pct;
            let raw = RAW.map(|v| v - 1400.0 + native);
            for _ in 0..10 * seconds {
                let v = d.indicate(&s, raw, 0.1);
                for i in 0..4 {
                    assert!(
                        flow == 11.90 || v[i] >= previous[i] - 0.001,
                        "{flow} {i} {v:?}"
                    );
                }
                previous = v;
            }
        }
        assert!(previous[3] > 1470.0);
        s.gph = 9.55;
        s.shaft_pct = 62.2;
        let raw = RAW.map(|v| v - 332.0);
        for _ in 0..180 {
            d.indicate(&s, raw, 0.1);
        }
        let shown = d.indicate(&s, raw, 0.1);
        assert_eq!(d.weight(), 1.0);
        assert!(shown.iter().all(|v| (1390.0..=1470.0).contains(v)));
        assert!(shown[3] - raw[3] > 350.0);
        s.shaft_pct = 53.0;
        let reduced = d.indicate(&s, raw, 0.1);
        assert!(d.weight() > 0.0 && d.weight() < 1.0);
        assert!(reduced[3] < shown[3]);
        s.shaft_pct = 43.0;
        assert_eq!(d.indicate(&s, raw, 0.1), raw);
        assert_eq!(d.weight(), 0.0);
        s.shaft_pct = 62.0;
        let restart = d.indicate(&s, raw, 0.1);
        assert!(restart[3] > raw[3] && restart[3] < raw[3] + 10.0);
    }

    #[test]
    fn unexpected_common_drops_and_probe_faults_do_not_gain_lean_authority() {
        let mut d = Display::default();
        let c = cruise();
        let raw = RAW.map(|v| v - 320.0);
        for _ in 0..6 {
            d.indicate(&c, raw, 1.0);
        }
        assert_eq!(d.indicate(&c, raw, 0.1), raw.map(|v| v + 180.0));
        let mut suspect = raw;
        suspect[1] -= 45.0;
        let lesser = d.indicate(&c, suspect, 0.1);
        assert!(d.weight() < 0.7 && d.weight() > 0.3);
        assert!(lesser[0] < raw[0] + 135.0);
        suspect[1] -= 20.0;
        assert_eq!(d.indicate(&c, suspect, 0.1), suspect);
        assert_eq!(d.weight(), 0.0);
    }

    #[test]
    fn higher_manifold_pressure_does_not_force_a_peak() {
        // At 2,000 ft and 24.9 inHg, q was still 10.2 when the native
        // probes had fallen almost 200 F from the original entry.
        let mut sample = Cruise {
            pa_ft: 2000.0,
            oat_c: 11.0,
            shaft_pct: 73.1,
            map: 24.9,
            gph: 12.28,
            ..cruise()
        };
        let mut d = Display::default();
        for _ in 0..10 {
            d.indicate(&sample, RAW, 1.0);
        }
        let mut current = d.indicate(&sample, RAW, 0.1);
        for i in 1..=450 {
            let t = (f64::from(i) / 300.0).min(1.);
            sample.gph = 12.28 - 0.82 * t;
            sample.shaft_pct = 73.1 - 1.6 * t;
            let raw = RAW.map(|v| v - 170.0 * t);
            let y = d.indicate(&sample, raw, 0.1);
            for n in 0..4 {
                assert!(y[n] >= current[n] - 0.001, "{n} {y:?}");
            }
            current = y;
        }
        assert!(current[3] > 1495.0);
    }

    fn avg(x: [f64; 4]) -> f64 {
        x.iter().sum::<f64>() / 4.0
    }

    #[test]
    fn standard_day_reference_and_density_correction() {
        let q = |rpm, map, oat, flow| normalized(rpm, map, oat, flow).unwrap();
        assert_eq!(q(2500.0, 22.5, 15.0, 11.0), 11.0);
        assert!((q(2600.0, 24.0, 15.0, 11.0 * 1.04 * 24.0 / 22.5) - 11.0).abs() < 1e-10);
        assert!(q(2500.0, 22.5, 2.0, 11.0) < 11.0);
        for bad in [f64::NAN, f64::INFINITY, 0.0] {
            assert!(normalized(2500.0, bad, 10.0, 11.0).is_none());
            assert!(normalized(bad, 22.5, 10.0, 11.0).is_none());
            assert!(normalized(2500.0, 22.5, 10.0, bad).is_none());
        }
        assert!(normalized(2500.0, 22.5, f64::NAN, 11.0).is_none());
        assert!(normalized(2700.0, 24.5, 15.0, 13.0).is_none());
        assert!(normalized(2500.0, 22.5, 15.0, 6.0).is_none());
    }

    #[test]
    fn steady_shape_and_differential_terms() {
        let y = |q| equilibrium(22.5, 10.0, q);
        assert_eq!(y(11.0), [1412.0, 1430.0, 1420.0, 1450.0]);
        assert!((avg(y(13.0)) - 1313.25).abs() < 1e-8);
        let rich = y(11.6);
        let near = y(10.0);
        let lean = y(8.5);
        for i in 0..4 {
            assert!(near[i] > rich[i] + 60.0 && near[i] > lean[i] + 25.0);
        }
        assert!((lean[0] - lean[2]) > (rich[0] - rich[2]) + 15.0);
        for q in [9.4, 9.7, 9.74, 10.0, 10.04, 10.1, 10.4, 10.44, 12.0] {
            for (a, b) in y(q - 0.000001).into_iter().zip(y(q + 0.000001)) {
                assert!((a - b).abs() < 0.0002);
            }
        }
    }

    #[test]
    fn step_response_independent_of_frame_rate() {
        let warm = [1350.0; 4];
        let hot = [1450.0; 4];
        for hz in [1, 10, 60, 144] {
            let mut probes = Probes::default();
            assert_eq!(probes.step(warm, 0.0), warm);
            assert_eq!(probes.step(hot, 0.0), warm);
            let mut v = warm;
            for _ in 0..(hz * 5) {
                v = probes.step(hot, 1.0 / f64::from(hz));
            }
            assert!((v[3] - (1450.0 - 100.0 / std::f64::consts::E)).abs() < 1e-8);
            assert!(v[0] < v[1] && v[0] > 1410.0 && v[0] == v[2] && v[1] > v[3] && v[3] > v[0]);
            assert_eq!(probes.step(warm, 3.0), warm);
        }
    }
}
