//! Low-speed induction and fresh charge on the ground.
//! Apply the pressure adjustment through X-Plane's existing reference
//! pressure. Use measured manifold pressure for the next fuel calculation.

use super::{Deck, Tune, part_flow, pressure_ratio};

fn smooth(a: f64, b: f64, x: f64) -> f64 {
    let v = ((x - a) / (b - a)).clamp(0., 1.);
    v * v * (3. - 2. * v)
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Induction {
    /// Additional fraction of the temperature-corrected pressure scale.
    pub extra: f64,
    /// Weight for low-speed charge metering. No pressure reference,
    /// no extra metering.
    pub weight: f64,
}

/// Stationary and taxi measurements, mostly near sea level. The reference
/// is a property of the installed air path, not a pressure setpoint.
/// Taper with actual opening, speed, height and temperature. Fully
/// release before the takeoff roll, at altitude and when cranking.
#[derive(Clone, Copy, Debug)]
pub struct Ground {
    pub running: bool,
    pub cranking: bool,
    pub on_ground: bool,
    pub speed_ms: f64,
    pub lever: f64,
    pub rpm: f64,
    pub oil_f: f64,
    pub pa: f64,
    pub oat: f64,
}

impl Ground {
    pub fn induction(&self) -> Induction {
        if !self.running
            || !self.on_ground
            || self.cranking
            || !(self.speed_ms + self.lever + self.rpm + self.oil_f + self.pa + self.oat)
                .is_finite()
        {
            return Induction::default();
        }
        // The earlier taper removed nearly all pressure correction at
        // 2,000 RPM. Keep a second window only at run-up openings
        // and low ground speed. Never add the two corrections.
        let low = smooth(2100., 1650., self.rpm) * smooth(0.57, 0.32, self.lever);
        let runup = smooth(0.23, 0.31, self.lever)
            * smooth(0.68, 0.36, self.lever)
            * smooth(1550., 1710., self.rpm)
            * smooth(2390., 2190., self.rpm)
            * smooth(11., 4., self.speed_ms.abs());
        let weight = smooth(460., 700., self.rpm)
            * low.max(runup)
            * smooth(21., 10., self.speed_ms.abs())
            * smooth(3600., 1700., self.pa)
            * smooth(-1400., -500., self.pa)
            * smooth(-5., 10., self.oat)
            * smooth(45., 30., self.oat);
        // Same throttle and speed in the simulation gave roughly
        // 9.3, 9.5, 10.9 and 13.5 inHg at 720, 1000, 1200 and 1600 RPM.
        // The recording spread is widest at closed throttle.
        let warm = smooth(80., 145., self.oil_f);
        // At higher idle speeds the old correction lost too much
        // pressure. The observed shortfall at 1,600 RPM was about
        // 0.4 inHg across both oil-temperature bands.
        // Fade the cold-oil increment at higher speeds. Otherwise a
        // lean, cold throttle sweep can lose pressure on the way up.
        let ratio = 0.132
            + 0.032 * smooth(1250., 1600., self.rpm)
            + 0.052 * smooth(1470., 1180., self.rpm)
            + 0.146 * smooth(1250., 900., self.rpm)
            + 0.124 * smooth(980., 700., self.rpm)
            - 0.038 * warm
            - 0.034 * (1. - warm) * smooth(1720., 2110., self.rpm);
        Induction {
            extra: weight * ratio,
            weight,
        }
    }
}

impl Deck {
    /// At high RPM the propeller can help turn a throttled engine.
    /// Fuel still follows trapped charge as the *shaft* schedule fades
    /// between 14 and 12 inHg. Fill only the missing metering fraction.
    /// Do not change the power target, authority or the published cells.
    pub fn descent_metering(
        &mut self,
        g: &Ground,
        map: f64,
        mixture: f64,
        shaft_pct: f64,
        tune: &Tune,
    ) {
        if g.on_ground
            || !g.running
            || g.cranking
            || !(g.rpm + g.pa + g.oat + g.oil_f + g.lever + map + mixture + shaft_pct).is_finite()
            || !(2250.0..2675.).contains(&g.rpm)
            || !(9.0..14.).contains(&map)
            || !(0.62..=1.).contains(&mixture)
            || !(0.12..0.65).contains(&g.lever)
            || !(3.0..40.).contains(&shaft_pct)
            || !(-15.0..45.).contains(&g.oat)
        {
            return;
        }
        let fraction = smooth(9., 10.75, map)
            * smooth(2675., 2575., g.rpm)
            * smooth(0.12, 0.30, g.lever)
            * smooth(0.65, 0.50, g.lever)
            * smooth(0.62, 0.76, mixture)
            * smooth(3., 12., shaft_pct)
            * smooth(40., 32., shaft_pct)
            * smooth(120., 150., g.oil_f)
            * smooth(-500., 0., g.pa)
            * smooth(5500., 3800., g.pa)
            * smooth(-15., 0., g.oat)
            * smooth(45., 33., g.oat);
        let (rate, weight) = self.metering(true);
        let room = (1. - self.weight - self.part_weight).max(0.);
        // Do not fill missing authority caused by deep leaning. Only
        // the high-RPM portion lost through the pressure ramp is eligible.
        let rpm = ((g.rpm - 2250.) / 150.).clamp(0., 1.);
        let gap = ((14. - map) / 2.).clamp(0., 1.);
        let extra = room.min(rpm * gap) * fraction;
        if extra > 0. {
            let charge = part_flow(map, g.rpm, g.pa, g.oat) * self.mix.strength * tune.fuel_gain;
            self.part_gph = rate + (charge - rate) * extra / (weight + extra);
            self.part_weight = (self.part_weight + extra).min(1. - self.weight);
        }
    }

    /// Below governing speed, blend fresh-charge flow into the existing
    /// consumption model. Retain its mixture response. A hot inlet takes
    /// less fresh charge at the same pressure. Do not correct shaft power.
    pub fn ground_metering(
        &mut self,
        weight: f64,
        g: &Ground,
        map: f64,
        mixture: f64,
        tune: &Tune,
    ) {
        if weight <= 0. || self.weight > 0. || !(map + mixture + weight).is_finite() {
            return;
        }
        // At run-up, blend a little longer toward the fresh charge.
        // The maximum duty is 1 - (1 - weight)^2. Let the original
        // part-load curve take over before governor feedback starts.
        let duty = weight
            * (1. + (1. - weight) * smooth(0.38, 0.53, g.lever))
            * smooth(2250., 2180., g.rpm)
            * smooth(800., 1000., g.rpm)
            * smooth(8., 10.5, map / pressure_ratio(g.pa))
            * smooth(0.62, 0.76, mixture);
        if duty <= 0. {
            return;
        }
        // The larger charge already accounts for most of the effect
        // of warm oil at 1,600 RPM. Avoid counting that increase again
        // in the cold filling factor. Keep the idle and taxi fit.
        let warm = smooth(80., 145., g.oil_f);
        let fill = 0.925 - 0.057 * warm - 0.050 * (1. - warm) * smooth(1250., 1600., g.rpm);
        let charge = part_flow(map, g.rpm, g.pa, g.oat) * self.mix.strength * tune.fuel_gain * fill;
        let old = self.part_weight * (1. - duty);
        self.part_weight = old + duty;
        self.part_gph = (self.part_gph * old + charge * duty) / self.part_weight;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::power::deck;

    fn ground() -> Ground {
        Ground {
            running: true,
            cranking: false,
            on_ground: true,
            speed_ms: 0.,
            lever: 0.125,
            rpm: 1208.,
            oil_f: 70.,
            pa: 178.,
            oat: 20.,
        }
    }

    fn flight(rpm: f64) -> Ground {
        Ground {
            on_ground: false,
            speed_ms: 55.,
            lever: 0.36,
            rpm,
            oil_f: 185.,
            pa: 1700.,
            oat: 19.,
            ..ground()
        }
    }

    fn reduced(g: &Ground, m: f64, mix: f64, shaft: f64) -> Deck {
        let tune = Tune::default();
        let mut d = deck(g.running, mix, m, g.rpm, g.pa, g.oat, &tune);
        let old = d;
        d.descent_metering(g, m, mix, shaft, &tune);
        assert_eq!(
            (d.shaft_w, d.weight, d.gph),
            (old.shaft_w, old.weight, old.gph)
        );
        assert_eq!(d.metering(false), (d.gph, d.weight));
        let (flow, duty) = d.metering(true);
        assert!((0.0..=1.).contains(&duty) && flow >= 0. && flow.is_finite());
        d
    }

    #[test]
    fn descent_metering_requires_a_healthy_part_power_flight() {
        let g = flight(2490.);
        for (m, lo, hi) in [
            (10.9, 5.12, 6.39),
            (11.6, 5.52, 6.98),
            (12.28, 5.75, 7.39),
            (13.1, 6.2, 7.91),
        ] {
            let (flow, duty) = reduced(&g, m, 1., 18.).metering(true);
            assert!((lo..hi).contains(&flow), "{m} {flow}");
            assert!((duty - 1.).abs() < 1e-8);
        }
        for other in [
            Ground {
                on_ground: true,
                ..g
            },
            Ground {
                running: false,
                ..g
            },
            Ground {
                cranking: true,
                ..g
            },
            Ground { lever: 0.1, ..g },
            Ground { lever: 0.7, ..g },
            Ground { oil_f: 100., ..g },
            Ground { pa: 5500., ..g },
            Ground { rpm: 2700., ..g },
        ] {
            assert_eq!(reduced(&other, 11.6, 1., 18.).part_weight, 0.);
        }
        for (map, mix, pct) in [
            (8., 1., 20.),
            (11., 0.61, 12.),
            (11., 1., 0.),
            (14., 1., 20.),
            (22., 1., 58.),
            (11., 1., f64::NAN),
        ] {
            assert_eq!(reduced(&g, map, mix, pct).part_weight, 0.);
        }
    }

    #[test]
    fn descent_pressure_and_speed_transfers_are_continuous() {
        let weighted = |g: &Ground, m, mix| {
            let (flow, duty) = reduced(g, m, mix, 18.).metering(true);
            flow * duty
        };
        for mix in [0.63, 0.72, 0.76, 0.90, 1.] {
            for rpm in [
                2150., 2250., 2251., 2300., 2370., 2399., 2400., 2500., 2600., 2675.,
            ] {
                let g = flight(rpm);
                let mut last = weighted(&g, 8., mix);
                for p in 801..=1460 {
                    let m = f64::from(p) / 100.;
                    let next = weighted(&g, m, mix);
                    assert!(
                        next >= last - 1e-9 && next - last < 0.09,
                        "rpm={rpm} map={m} mix={mix} {last} to {next}"
                    );
                    last = next;
                }
            }
            for m in [9., 9.5, 10.8, 11.5, 12., 12.6, 13.9, 14., 20.] {
                let mut last = weighted(&flight(2200.), m, mix);
                for rpm in 2201..=2700 {
                    let next = weighted(&flight(f64::from(rpm)), m, mix);
                    assert!(
                        (next - last).abs() < 0.16,
                        "rpm={rpm} map={m} mix={mix} {last} to {next}"
                    );
                    last = next;
                }
            }
        }
    }

    #[test]
    fn stationary_charge_does_not_set_power_or_hide_loss() {
        let tune = Tune::default();
        for (rpm, map, lower, upper) in [
            (1000., 9.52, 2.35, 2.85),
            (1208., 10.88, 3., 3.36),
            (1616., 13.54, 4.85, 5.45),
        ] {
            let g = Ground { rpm, ..ground() };
            let induction = g.induction();
            let indicated = map * (1. + induction.extra);
            let mut d = deck(true, 1., indicated, rpm, g.pa, g.oat, &tune);
            let before = d;
            d.ground_metering(induction.weight, &g, indicated, 1., &tune);
            let (flow, duty) = d.metering(true);
            assert_eq!(duty, 1.);
            assert!((lower..upper).contains(&flow), "{rpm} {flow}");
            assert_eq!(d.shaft_w, before.shaft_w);
            assert_eq!(d.weight, 0.);
            assert_eq!(d.metering(false), before.metering(false));
            let mut prev = 0.;
            for i in 76..=100 {
                let mix = i as f64 / 100.;
                let mut sample = deck(true, mix, indicated, rpm, g.pa, g.oat, &tune);
                sample.ground_metering(induction.weight, &g, indicated, mix, &tune);
                assert!(sample.part_gph > prev);
                prev = sample.part_gph;
            }
        }
    }

    #[test]
    fn higher_induction_under_load_keeps_the_charge_and_throttle_monotone() {
        let tune = Tune::default();
        for oil in [70., 110., 165.] {
            let g = Ground {
                rpm: 1600.,
                oil_f: oil,
                ..ground()
            };
            let air = g.induction();
            let base = if oil < 110. { 13.48 } else { 13.31 };
            let map = base * (1. + air.extra);
            let mut d = deck(true, 1., map, g.rpm, g.pa, g.oat, &tune);
            let original = d;
            d.ground_metering(air.weight, &g, map, 1., &tune);
            if oil < 80. {
                assert!((15.45..15.85).contains(&map), "cold MAP {map}");
                assert!(
                    (4.95..5.35).contains(&d.part_gph),
                    "cold flow {}",
                    d.part_gph
                );
            }
            if oil >= 145. {
                assert!((14.8..15.2).contains(&map), "hot MAP {map}");
                assert!(
                    (4.58..4.95).contains(&d.part_gph),
                    "hot flow {}",
                    d.part_gph
                );
            }
            assert_eq!(d.metering(false), original.metering(false));
            assert_eq!(d.shaft_w, original.shaft_w);
            for mixture in [0.76, 0.84, 0.92, 1.] {
                let mut last = 0.;
                for rpm in 1200..=1650 {
                    let test = Ground {
                        rpm: rpm as f64,
                        ..g
                    };
                    let air = test.induction();
                    let pressure = (10.88 + (test.rpm - 1200.) * 0.0065) * (1. + air.extra);
                    let mut z = deck(true, mixture, pressure, test.rpm, g.pa, g.oat, &tune);
                    z.ground_metering(air.weight, &test, pressure, mixture, &tune);
                    assert!(z.part_gph > last, "flow at {rpm} RPM, oil {oil}");
                    last = z.part_gph;
                }
            }
        }
    }

    #[test]
    fn pressure_and_charge_progress_across_runup_and_governor() {
        // Unscaled pressure, throttle and RPM from a stationary sweep.
        // Include leaner, smaller openings and the release toward takeoff.
        let measured = [
            (1600., 13.33, 0.264),
            (1704., 14.19, 0.308),
            (1808., 15.12, 0.353),
            (1912., 16.17, 0.401),
            (2016., 17.33, 0.451),
            (2114., 18.53, 0.502),
            (2189., 19.51, 0.541),
            (2300., 20.98, 0.603),
            (2400., 22.53, 0.677),
        ];
        let tune = Tune::default();
        for oil_f in [75., 125., 165.] {
            for shift in [0., -0.024, -0.048] {
                let mix = 1. + shift * 4.;
                let (mut last_map, mut last_flow) = (0., 0.);
                for pair in measured.windows(2) {
                    let (a, p, l) = pair[0];
                    let (b, q, m) = pair[1];
                    for rpm in a as u32..b as u32 {
                        let rpm = f64::from(rpm);
                        let u = (rpm - a) / (b - a);
                        let g = Ground {
                            rpm,
                            oil_f,
                            lever: l + u * (m - l) + shift,
                            ..ground()
                        };
                        let air = g.induction();
                        let map = (p + u * (q - p) + 28. * shift) * (1. + air.extra);
                        let mut d = deck(true, mix, map, rpm, g.pa, g.oat, &tune);
                        let base = d;
                        d.ground_metering(air.weight, &g, map, mix, &tune);
                        let (flow, authority) = d.metering(true);
                        assert!(
                            map > last_map && flow > last_flow,
                            "{rpm} {mix} {oil_f} {map} {flow}"
                        );
                        assert!((0.0..=1.000_000_000_1).contains(&authority));
                        assert_eq!(d.shaft_w, base.shaft_w);
                        assert_eq!(d.weight, base.weight);
                        if rpm > 1600. {
                            assert!(map - last_map < 0.03 && flow - last_flow < 0.03);
                        }
                        if rpm >= 2250. {
                            assert_eq!(d.metering(true), base.metering(true));
                        }
                        (last_map, last_flow) = (map, flow);
                    }
                }
            }
        }
    }

    #[test]
    fn runup_fuel_changes_little_at_fixed_throttle_on_one_magneto() {
        let tune = Tune::default();
        let run = Ground {
            lever: 0.541,
            rpm: 2189.,
            oil_f: 110.,
            ..ground()
        };
        let mut prior = None::<f64>;
        for (rpm, base) in [(2189., 19.51), (2122., 19.88), (2109., 19.95)] {
            let g = Ground { rpm, ..run };
            let air = g.induction();
            let map = base * (1. + air.extra);
            let mut d = deck(true, 1., map, rpm, g.pa, g.oat, &tune);
            d.ground_metering(air.weight, &g, map, 1., &tune);
            let flow = d.metering(true).0;
            assert!((20.2..21.15).contains(&map));
            assert!((9.8..10.3).contains(&flow));
            if let Some(both) = prior {
                assert!((flow - both).abs() < 0.13);
            } else {
                prior = Some(flow);
            }
        }
        for off in [
            Ground {
                speed_ms: 11.,
                ..run
            },
            Ground { lever: 0.68, ..run },
            Ground { lever: 1., ..run },
            Ground { rpm: 2390., ..run },
            Ground {
                on_ground: false,
                ..run
            },
            Ground {
                cranking: true,
                ..run
            },
        ] {
            assert_eq!(off.induction().weight, 0.);
            assert_eq!(off.induction().extra, 0.);
        }
    }

    #[test]
    fn scope_protects_departures_cranking_and_airborne_metering() {
        let g = ground();
        for z in [
            Ground {
                running: false,
                ..g
            },
            Ground {
                on_ground: false,
                ..g
            },
            Ground {
                cranking: true,
                ..g
            },
            Ground { speed_ms: 21., ..g },
            Ground { pa: 3700., ..g },
            Ground { oat: -10., ..g },
            Ground { oat: f64::NAN, ..g },
            Ground { rpm: 2100., ..g },
            Ground { lever: 0.6, ..g },
        ] {
            assert_eq!(z.induction().extra, 0.);
            assert_eq!(z.induction().weight, 0.);
        }
        let tune = Tune::default();
        for (rpm, mixture) in [(725., 1.), (1200., 0.62), (1200., 0.)] {
            let z = Ground { rpm, ..g };
            let mut d = deck(true, mixture, 12., rpm, g.pa, g.oat, &tune);
            let before = d;
            d.ground_metering(z.induction().weight, &z, 12., mixture, &tune);
            assert_eq!(d, before);
        }
    }
}
