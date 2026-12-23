//! Field EGT indications at reduced power. Retain probe heat across the
//! lower cruise boundary and into the ground roll. No authority over the
//! engine, condition model, limits, injector flow or native instruments.
use super::{exhaust::Cruise, ground::Ground};

fn fade(lo: f64, hi: f64, x: f64) -> f64 {
    let u = ((x - lo) / (hi - lo)).clamp(0., 1.);
    u * u * (3. - 2. * u)
}

/// A separate full-rich fit for airborne reductions. Do not extrapolate
/// the quadratic up the rich side or use it to predict a lean peak.
fn ratio(c: &Cruise) -> f64 {
    let m = c.map.clamp(10., 23.5);
    let rpm = c.rpm.clamp(2175., 2590.);
    let q = c.gph * (2500. / rpm) * (22.5 / m) * ((c.oat_c + 273.15) / 288.15);
    (q - 13.).clamp(-2.35, 1.6)
}

fn stabilized(c: &Cruise, b: f64) -> [f64; 4] {
    let m = c.map.clamp(10., 23.5);
    let rpm = c.rpm.clamp(2175., 2590.);
    let a = (m - 17.) / 5.;
    let mean = 1292. + 19.24 * a - 36.4 * b + 1.45 * (c.oat_c - 15.) - 9.86 * a * b
        + 6.51 * b * b
        + 12.15 * (rpm - 2400.) / 100.;
    let blend = ((m - 14.) / 7.).clamp(0., 1.);
    std::array::from_fn(|i| mean + [-2., -28., 2., 28.][i] + blend * [-10., 21., -5., -6.][i])
}

fn envelope(c: &Cruise, g: &Ground) -> f64 {
    let reduced = fade(23.5, 21.5, c.map)
        .max(fade(112., 102., c.ias))
        .max(fade(1700., 1200., c.pa_ft))
        .max(fade(310., 610., c.fpm.abs()))
        .max(fade(0., 5., c.flaps_pct));
    reduced
        * fade(25., 22., c.map)
        * fade(2690., 2590., c.rpm)
        * fade(150., 135., c.ias)
        * fade(1450., 1050., c.fpm.abs())
        * fade(-500., 0., c.pa_ft)
        * fade(4900., 3400., c.pa_ft)
        * fade(-8., 0., c.oat_c)
        * fade(39., 31., c.oat_c)
        * fade(130., 153., c.oil_f)
        * fade(235., 218., c.oil_f)
        * fade(0.90, 0.99, g.mixture)
}

/// Distinguish a commanded pull to flight idle from a loss of power
/// with the throttle still open. Some powered descents have negative
/// net shaft output while the propeller drives the engine.
fn firing(c: &Cruise, g: &Ground, lever: f64) -> bool {
    c.running
        && c.healthy
        && g.running
        && (0.65..=1.).contains(&g.mixture)
        && (0.0..=1.).contains(&lever)
        && (1.2..=25.).contains(&c.gph)
        && (4.0..=33.).contains(&c.map)
        && (550.0..=2950.).contains(&c.rpm)
        && (-8.0..=112.).contains(&c.shaft_pct)
        && (c.shaft_pct > 2. * (c.map - 10.).max(0.) || (lever < 0.32 && c.map < 11. && c.gph < 5.))
        && (c.ias + c.fpm + c.flaps_pct + c.pa_ft + c.oil_f + c.oat_c + g.speed_ms).is_finite()
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Display {
    // Nominal signal only. Never store an individual probe excursion.
    previous: Option<[f64; 4]>,
    ratio: Option<f64>,
    release: f64,
    weight: f64,
}

impl Display {
    pub fn weight(&self) -> f64 {
        self.weight
    }

    pub fn indicate(
        &mut self,
        c: &Cruise,
        g: &Ground,
        lever: f64,
        native: [f64; 4],
        ordinary: [f64; 4],
        dt: f64,
    ) -> [f64; 4] {
        let mean = native.iter().sum::<f64>() * 0.25;
        // Usual relative deviations in X-Plane at 1,400 F. Keep small
        // changes from each channel and release all large discrepancies.
        let normal = [-16., 12., -4., 8.].map(|d| mean * (1. + d / 1400.));
        let residual: [f64; 4] = std::array::from_fn(|i| native[i] - normal[i]);
        let ground = if g.on_ground {
            fade(12., 22., g.speed_ms.abs())
        } else {
            1.
        };
        if !firing(c, g, lever)
            || !(0.0..=1.0).contains(&dt)
            || !native.iter().all(|v| (610.0..=1660.).contains(v))
            || !ordinary.iter().all(|v| v.is_finite())
            || !residual.iter().all(|v| v.abs() <= 35.)
            || (g.on_ground && (self.release <= 0. || ground <= 0.))
        {
            *self = Self::default();
            return ordinary;
        }
        let baseline: [f64; 4] = std::array::from_fn(|i| ordinary[i] - residual[i]);
        let previous = self.previous.unwrap_or(baseline);
        let influence = envelope(c, g);
        if self.release == 0. && influence < 0.001 {
            self.previous = Some(baseline);
            self.ratio = None;
            return ordinary;
        }
        // The fitted charge equation is unsuitable at flight idle.
        // Carry less excess above the native gas at high windmilling RPM.
        // The ratio of separate fuel and manifold readings moves
        // abruptly on a throttle change, even with the mixture fixed.
        // Let the effective charge settle before applying the gas curve.
        let current = ratio(c);
        let initial = self.ratio.unwrap_or(current);
        let blend = initial + (current - initial) * -(-dt / 3.).exp_m1();
        self.ratio = Some(blend);
        let reference = stabilized(c, blend);
        let load = fade(8.5, 12., c.map) * fade(1650., 2200., c.rpm) * fade(2.4, 4.5, c.gph);
        let bias = 242. - 58. * fade(1550., 2450., c.rpm);
        let gain = -(-dt / 5.).exp_m1();
        let signal: [f64; 4] = std::array::from_fn(|i| {
            let idle = normal[i] + bias;
            let target = idle + load * (reference[i] - idle);
            let aim = baseline[i] + influence * (target - baseline[i]);
            previous[i] + gain * (aim - previous[i])
        });
        // Leave the ordinary cruise or climb indication intact. Finish
        // a transition gently if power comes back or the pilot leans.
        self.release = if influence >= 0.001 {
            1.
        } else {
            (self.release - dt / 3.).max(0.)
        };
        self.weight = self.release * ground;
        self.previous = Some(if self.release > 0. { signal } else { baseline });
        std::array::from_fn(|i| {
            // On rollout ordinary already includes the ground probe
            // contribution. Add only the remaining airborne excess over
            // the native signal so ground heat is not faded twice.
            let from = if g.on_ground { normal[i] } else { baseline[i] };
            let result = baseline[i] + self.weight * (signal[i] - from);
            result.clamp(normal[i] - 180., normal[i] + 475.) + residual[i]
        })
    }
}

/// A hot head takes longer to cool than the simulator's gas-driven
/// reading. Only a witnessed, warm descent can arm this passive term.
/// It can never reduce an indication or substitute a steady target.
#[derive(Clone, Copy, Debug, Default)]
pub struct Cooling {
    mean: Option<f64>,
    last: f64,
}

impl Cooling {
    pub fn indicate(&mut self, c: &Cruise, g: &Ground, lever: f64, dt: f64) -> [f64; 4] {
        let heads = g.heads;
        let raw = heads.iter().sum::<f64>() * 0.25;
        let high = heads.into_iter().fold(f64::NEG_INFINITY, f64::max);
        let arm = !g.on_ground
            && firing(c, g, lever)
            && envelope(c, g) > 0.25
            && c.ias > 70.
            && c.fpm < 300.
            && raw > 250.;
        if !(0.0..=1.).contains(&dt)
            || !heads
                .iter()
                .all(|t| (165.0..350.).contains(t) && (*t - raw).abs() < 18.)
            || self.mean.is_some() && (raw - self.last).abs() > 5.
            || self.mean.is_none() && !arm
        {
            *self = Self::default();
            return heads;
        }
        let previous = self.mean.unwrap_or(raw);
        self.last = raw;
        // Carry stored heat through rollout. During a subsequent
        // stop the underlying ground model already includes slow
        // cooling. Let the excess dissipate without resetting on crank.
        let tau = if g.on_ground && !g.running {
            1800.
        } else if g.on_ground || arm || c.ias <= 75. && c.map < 16. {
            205.
        } else {
            35.
        };
        let offset = ((previous - raw) * (-dt / tau).exp()).clamp(0., (350. - high).min(65.));
        if !arm && offset < 0.01 {
            *self = Self::default();
            return heads;
        }
        self.mean = Some(raw + offset);
        heads.map(|t| t + offset)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn steady(c: &Cruise) -> [f64; 4] {
        stabilized(c, ratio(c))
    }

    fn approach() -> (Cruise, Ground, [f64; 4]) {
        let c = Cruise {
            running: true,
            healthy: true,
            rpm: 2370.,
            shaft_pct: 25.2,
            map: 14.31,
            gph: 6.97,
            pa_ft: 393.,
            oat_c: 19.5,
            ias: 78.,
            fpm: -420.,
            flaps_pct: 100.,
            oil_f: 173.,
        };
        let g = Ground {
            on_ground: false,
            speed_ms: 40.,
            running: true,
            weak_fire: 0.,
            oat_c: 20.,
            lever: 0.42,
            rpm: c.rpm,
            mixture: 1.,
            heads: [312., 318., 316., 314.],
        };
        (c, g, [1020., 1041., 1029., 1038.])
    }

    fn bank(v: [f64; 4]) -> f64 {
        v.iter().sum::<f64>() * 0.25
    }

    #[test]
    fn steady_reductions_depend_on_charge_and_elapsed_time() {
        let (c, g, v) = approach();
        let target = steady(&c);
        assert!((bank(target) - 1334.2).abs() < 1.);
        assert!(target[1] < target[0] && target[2] < target[3]);
        assert!(bank(steady(&Cruise { gph: 7.45, ..c })) < bank(target));
        let mut values = Vec::new();
        for n in [2, 10, 50] {
            let mut p = Display::default();
            let mut previous = v;
            for i in 0..60 * n {
                let shown = p.indicate(&c, &g, 0.42, v, v, 1. / f64::from(n));
                assert!(bank(shown) >= bank(previous));
                if i == 10 * n - 1 {
                    values.push(bank(shown));
                }
                previous = shown;
            }
            assert!((bank(previous) - bank(target)).abs() < 0.01);
            assert_eq!(p.weight(), 1.);
        }
        assert!((values[0] - values[1]).abs() < 1e-6 && (values[1] - values[2]).abs() < 1e-6);
    }

    #[test]
    fn crosses_cruise_boundary_without_hold_or_collapse() {
        let (mut c, g, _) = approach();
        c.pa_ft = 1700.;
        c.ias = 118.;
        c.fpm = 0.;
        c.flaps_pct = 0.;
        c.rpm = 2500.;
        c.map = 23.5;
        c.gph = 13.1;
        c.shaft_pct = 55.;
        let v = [1063., 1084., 1072., 1081.];
        let lifted = v.map(|x| x + 167.);
        let mut d = Display::default();
        assert_eq!(d.indicate(&c, &g, 0.66, v, lifted, 0.1), lifted);
        c.map = 18.;
        c.gph = 11.7;
        c.shaft_pct = 42.;
        let raw = v.map(|x| x - 39.);
        let normal = raw.map(|x| x + 74.);
        let first = d.indicate(&c, &g, 0.54, raw, normal, 0.1);
        assert!((bank(first) - bank(lifted)).abs() < 5.);
        c.map = 7.7;
        c.gph = 2.06;
        c.shaft_pct = -4.3;
        let idle = [839., 856., 847., 854.];
        let mut end = first;
        for _ in 0..100 {
            let next = d.indicate(&c, &g, 0.12, idle, idle, 0.1);
            assert!(bank(next) < bank(end) && bank(next) > bank(end) - 6.);
            end = next;
        }
        // The median 10 s drop in 205 brisk recorded reductions was
        // 205 F. This step input is more abrupt than the pilot trace.
        assert!((bank(lifted) - bank(end) - 205.).abs() < 35.);
        assert_eq!(d.indicate(&c, &g, 0.65, idle, idle, 0.1), idle);
        assert_eq!(d.weight(), 0.);
    }

    #[test]
    fn rollout_hands_back_to_ground_and_never_arms_there() {
        let (mut c, mut g, v) = approach();
        let mut d = Display::default();
        for _ in 0..120 {
            d.indicate(&c, &g, 0.42, v, v, 0.5);
        }
        c.rpm = 1350.;
        c.map = 8.;
        c.gph = 2.;
        c.shaft_pct = -1.;
        let raw = [771., 787., 778., 784.];
        // An instantaneous collapse of all four native readings is
        // outside the normal flare. Keep the independent magnitude cap.
        let mut abrupt = d;
        let clipped = abrupt.indicate(&c, &g, 0., raw, raw, 0.1);
        assert_eq!(clipped, raw.map(|x| x + 475.));
        // In an ordinary reduction the shaft and gas cool progressively.
        let mut last = 1334.;
        for i in 1..=60 {
            let fraction = f64::from(i) / 60.;
            let gas = std::array::from_fn(|j| v[j] + fraction * (raw[j] - v[j]));
            let changed = d.indicate(&c, &g, 0., gas, gas, 0.1);
            assert!((bank(changed) - last).abs() < 8.);
            last = bank(changed);
        }
        g.on_ground = true;
        for i in 0..=200 {
            g.speed_ms = 32. - f64::from(i) / 10.;
            let expected = raw.map(|x| x + 200. * fade(22., 12., g.speed_ms));
            let value = d.indicate(&c, &g, 0., raw, expected, 0.1);
            assert!((bank(value) - last).abs() < 8., "{i} {last} {value:?}");
            last = bank(value);
            if i == 200 {
                assert_eq!(value, expected);
            }
        }
        g.speed_ms = 30.;
        assert_eq!(d.indicate(&c, &g, 0., raw, raw, 0.1), raw);
        assert_eq!(d.weight(), 0.);
    }

    #[test]
    fn loss_of_fuel_torque_or_probe_integrity_bypasses_the_model() {
        let (c, g, v) = approach();
        let mut saved = Display::default();
        for _ in 0..100 {
            saved.indicate(&c, &g, 0.42, v, v, 0.2);
        }
        for invalid in [
            Cruise {
                running: false,
                ..c
            },
            Cruise {
                healthy: false,
                ..c
            },
            Cruise { gph: 0.5, ..c },
            Cruise { shaft_pct: 0., ..c },
            Cruise { map: f64::NAN, ..c },
            Cruise {
                oat_c: f64::NAN,
                ..c
            },
        ] {
            let mut d = saved;
            assert_eq!(d.indicate(&invalid, &g, 0.42, v, v, 0.05), v);
            assert_eq!(d.weight(), 0.);
        }
        for abnormal in [
            Ground {
                running: false,
                ..g
            },
            Ground { mixture: 0., ..g },
        ] {
            let mut d = saved;
            assert_eq!(d.indicate(&c, &abnormal, 0.42, v, v, 0.05), v);
        }
        let mut d = saved;
        assert_eq!(d.indicate(&c, &g, 0.42, v, v, 1.1), v);
        let mut varied = v;
        varied[2] += 16.;
        let delta = saved.indicate(&c, &g, 0.42, varied, varied, 0.05);
        assert!((delta[2] - delta[0] - (steady(&c)[2] - steady(&c)[0]) - 16.).abs() < 1.);
        varied[2] += 60.;
        assert_eq!(saved.indicate(&c, &g, 0.42, varied, varied, 0.05), varied);
        assert_eq!(saved.weight(), 0.);
    }

    #[test]
    fn no_changes_in_cruise_or_on_a_new_ground_load() {
        let (c, g, v) = approach();
        let mut p = Display::default();
        for _ in 0..100 {
            assert_eq!(
                p.indicate(&Cruise { pa_ft: 6000., ..c }, &g, 0.42, v, v, 0.5),
                v
            );
            assert_eq!(
                p.indicate(&c, &Ground { mixture: 0.80, ..g }, 0.42, v, v, 0.5),
                v
            );
            assert_eq!(
                p.indicate(
                    &c,
                    &Ground {
                        on_ground: true,
                        ..g
                    },
                    0.42,
                    v,
                    v,
                    0.5
                ),
                v
            );
            assert_eq!(p.weight(), 0.);
        }
    }

    #[test]
    fn head_lag_requires_previous_heat_and_only_slows_cooling() {
        let (c, mut g, _) = approach();
        let mut h = Cooling::default();
        let mut ground = h;
        for i in 0..=75 {
            g.heads = [333., 339., 337., 335.].map(|v| v - f64::from(i.min(15)) * 3.);
            let landed = Ground {
                on_ground: true,
                ..g
            };
            let y = h.indicate(&c, &g, 0.42, 1.);
            assert_eq!(ground.indicate(&c, &landed, 0., 1.), g.heads);
            assert!(y[0] >= g.heads[0] && y[1] - y[0] == 6.);
        }
        let y = h.indicate(&c, &g, 0.42, 0.1);
        assert!((318.0..325.).contains(&y[0]));
        g.on_ground = true;
        g.running = false;
        assert!(h.indicate(&c, &g, 0., 0.1)[0] > y[0] - 0.1);
        g.heads[1] = 402.;
        assert_eq!(h.indicate(&c, &g, 0., 0.1), g.heads);
        g.heads[1] = 294.;
        assert_eq!(h.indicate(&c, &g, 0., 0.1), g.heads);
    }
}
