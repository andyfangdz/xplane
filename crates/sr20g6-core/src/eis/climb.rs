//! A witnessed departure at sustained high power. Field probes only.
//! No control over fuel, power, raw datarefs, damage or temperature limits.
use super::{exhaust::Cruise, ground::Ground, limits};
use crate::power::pressure_ratio;

fn fade(a: f64, b: f64, v: f64) -> f64 {
    let u = ((v - a) / (b - a)).clamp(0., 1.);
    u * u * (3. - 2. * u)
}

fn mean(x: [f64; 4]) -> f64 {
    x.iter().sum::<f64>() / 4.
}

/// Center the pressure term on station pressure. Treating all change
/// in manifold pressure as throttling reverses the observed climb trend.
fn airflow(c: &Cruise) -> (f64, f64) {
    let q = c.gph * 2500. / c.rpm * 22.5 / c.map * ((c.oat_c + 273.15) / 288.15);
    (q, c.map - 29.92 * pressure_ratio(c.pa_ft))
}

/// Bank and cylinder residuals on the rich side. The curved term
/// never reaches a minimum within the allowed charge interval.
fn equilibrium(c: &Cruise, q: f64, pressure: f64) -> [f64; 4] {
    let b = q.clamp(12.5, 15.8) - 14.;
    let center = 1336.28 - 68.75 * b - 33.46 * pressure.clamp(-1.5, 0.24)
        + 1.45 * (c.oat_c.clamp(0., 32.) - 20.)
        + 0.2312 * (c.rpm.clamp(2550., 2700.) - 2660.)
        + 4.94 * b * b;
    [1., 12., -24., 11.].map(|v| center + v)
}

fn influence(c: &Cruise, g: &Ground, q: f64, pressure: f64) -> f64 {
    fade(0.85, 0.98, g.lever)
        * fade(0.89, 0.99, g.mixture)
        * fade(65., 80., c.shaft_pct)
        * fade(2460., 2560., c.rpm)
        * fade(2820., 2730., c.rpm)
        * fade(11.5, 12.5, q)
        * fade(16.6, 15.8, q)
        * fade(-3., -1.5, pressure)
        * fade(1., 0.35, pressure)
        * fade(-800., -400., c.pa_ft)
        * fade(4200., 2500., c.pa_ft)
        * fade(-10., 0., c.oat_c)
        * fade(41., 33., c.oat_c)
        * fade(95., 115., c.oil_f)
        * fade(235., 220., c.oil_f)
        * fade(155., 130., c.ias)
}

#[derive(Clone, Debug, Default)]
pub struct Departure {
    armed: bool,
    exhaust: [f64; 4],
    head: Option<f64>,
    last: [f64; 4],
    weight: f64,
    lag: f64,
}

impl Departure {
    pub fn weight(&self) -> f64 {
        self.weight
    }

    pub fn lag(&self) -> f64 {
        self.lag
    }

    pub fn indicate(
        &mut self,
        c: &Cruise,
        g: &Ground,
        raw: [f64; 4],
        ordinary: [f64; 4],
        dt: f64,
    ) -> ([f64; 4], [f64; 4]) {
        let base = (ordinary, g.heads);
        let head = mean(g.heads);
        let high = g.heads.into_iter().fold(f64::NEG_INFINITY, f64::max);
        let gas = mean(raw);
        if !c.running
            || !g.running
            || !c.healthy
            || !(0.0..=1.).contains(&dt)
            || !(0.0..=1.).contains(&g.lever)
            || !(0.62..=1.).contains(&g.mixture)
            || !(550.0..2950.).contains(&c.rpm)
            || !(3.0..34.).contains(&c.map)
            || !(0.6..26.).contains(&c.gph)
            || !(c.oil_f + c.oat_c + c.ias + c.shaft_pct + c.pa_ft + g.speed_ms).is_finite()
            || !(60.0..235.).contains(&c.oil_f)
            || !g.heads.iter().all(|v| {
                (140.0..limits::CHT_SCALE.green_high).contains(v) && (v - head).abs() < 18.
            })
            || !raw
                .iter()
                .all(|v| (580.0..1540.).contains(v) && (v - gas).abs() < 40.)
            || !ordinary.iter().all(|v| (540.0..1590.).contains(v))
            || (g.lever > 0.68 && c.shaft_pct < 25. && c.rpm > 2200.)
        {
            *self = Self::default();
            return base;
        }
        let (q, pressure) = airflow(c);
        let weight = influence(c, g, q, pressure);
        let speed = g.speed_ms.abs();
        let normal = [-16., 12., -4., 8.].map(|d| gas * (1. + d / 1400.));
        let residual: [f64; 4] = std::array::from_fn(|i| raw[i] - normal[i]);
        let previous = if let Some(previous) = self.head {
            if g.heads
                .iter()
                .zip(self.last)
                .any(|(v, prior)| (v - prior).abs() > 4. + 9. * dt)
            {
                *self = Self::default();
                return base;
            }
            previous
        } else {
            // Do not infer a departure from an airborne reload or from
            // a high-power static test. Witness taxi, then a powered roll.
            if !g.on_ground || speed > 22. {
                self.armed = false;
            } else if speed < 5. && g.lever < 0.58 && c.rpm < 1800. {
                self.armed = true;
            }
            if !self.armed || speed < 1.5 || weight < 0.8 {
                return base;
            }
            self.armed = false;
            self.weight = 1.;
            self.exhaust = std::array::from_fn(|i| ordinary[i] - residual[i]);
            head
        };
        self.last = g.heads;
        // Carry heat only from the earlier measured value. No steady
        // downward offset. Limit the transient to eight times the margin
        // to caution and bypass the model at the first hot channel.
        // Stored heat arrives faster early in the roll. As the
        // measured head gets hot the observed rise flattens. Use the
        // measured temperature, never elapsed time from brake release.
        let tau = 60. + 90. * fade(330., 420., head);
        let room = (limits::CHT_SCALE.green_high - high) * 8.;
        self.lag = ((head - previous) * (-dt / tau).exp()).clamp(0., room.min(110.));
        self.head = Some(head - self.lag);

        // Retain small native channel excursions immediately. Let the
        // nominal reading follow the new charge through a power change.
        // As the climb ends return control to the ordinary cruise model.
        self.weight = if weight > 0.001 {
            (self.weight + dt / 2.).min(1.)
        } else {
            (self.weight - dt / 21.).max(0.)
        };
        let target = equilibrium(c, q, pressure);
        // With rich mixture and positive power the previous charge
        // still contributes while the cruise estimate acquires. Release
        // the memory faster for a deeper pull or a mixture change.
        let transfer = fade(17., 21., c.map)
            * fade(2250., 2450., c.rpm)
            * fade(0.82, 0.99, g.mixture)
            * fade(30., 53., c.shaft_pct);
        let gain = -(-dt / 5.5).exp_m1();
        let egt = std::array::from_fn(|i| {
            let base = ordinary[i] - residual[i];
            let tail = base + transfer * (self.exhaust[i] - base);
            let aim = tail + weight * (target[i] - tail);
            self.exhaust[i] += (aim - self.exhaust[i]) * gain;
            let offset = self.weight * (self.exhaust[i] - base).clamp(-160., 265.);
            ordinary[i] + offset
        });
        let heads = g.heads.map(|v| v - self.lag);
        if self.weight == 0. && self.lag < 0.01 {
            *self = Self::default();
        }
        (egt, heads)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn full() -> (Cruise, Ground) {
        let c = Cruise {
            healthy: true,
            running: true,
            map: 28.62,
            gph: 20.37,
            rpm: 2700.,
            pa_ft: 540.,
            oat_c: 19.5,
            shaft_pct: 92.,
            fpm: 670.,
            ias: 96.,
            flaps_pct: 0.,
            oil_f: 179.,
        };
        let g = Ground {
            on_ground: false,
            running: true,
            lever: 1.,
            rpm: c.rpm,
            mixture: 1.,
            weak_fire: 0.,
            oat_c: 20.,
            heads: [270.; 4],
            speed_ms: 49.,
        };
        (c, g)
    }

    fn takeoff() -> Departure {
        let mut p = Departure::default();
        let (mut c, mut g) = full();
        g.on_ground = true;
        g.speed_ms = 0.;
        g.lever = 0.05;
        c.rpm = 900.;
        c.shaft_pct = 4.;
        c.gph = 2.5;
        c.map = 12.;
        let gas = [1030.; 4];
        assert_eq!(p.indicate(&c, &g, gas, gas, 0.1), (gas, g.heads));
        let (c, mut g) = full();
        g.on_ground = true;
        g.speed_ms = 3.;
        p.indicate(&c, &g, GAS, [1110.; 4], 0.05);
        assert_eq!(p.weight(), 1.);
        p
    }

    const GAS: [f64; 4] = [1183., 1210., 1196., 1206.];

    #[test]
    fn static_power_and_airborne_loads_cannot_create_a_departure() {
        let (c, mut g) = full();
        let mut p = Departure::default();
        for (ground, speed) in [(true, 0.), (true, 6.), (false, 50.), (true, 22.1)] {
            g.on_ground = ground;
            g.speed_ms = speed;
            for _ in 0..40 {
                assert_eq!(p.indicate(&c, &g, GAS, GAS, 0.25), (GAS, g.heads));
                assert_eq!(p.weight(), 0.);
                assert_eq!(p.lag(), 0.);
            }
        }
    }

    #[test]
    fn full_rich_climb_has_thermal_lag_and_independent_probe_readings() {
        let (c, mut g) = full();
        let (q, mp) = airflow(&c);
        assert!((q - 15.05).abs() < 0.1);
        assert!(mp.abs() < 1.);
        let gas = equilibrium(&c, q, mp);
        assert!((1270.0..1340.).contains(&mean(gas)));
        assert!(gas[1] > gas[3] && gas[3] > gas[0] && gas[0] > gas[2]);
        for hz in [10, 30, 120] {
            let mut p = takeoff();
            let dt = 1. / f64::from(hz);
            let mut last = 270.;
            for i in 1..=165 * hz {
                let t = f64::from(i) * dt;
                let raw = 270. + 159. * (1. - (-t / 44.).exp());
                g.heads = [raw - 2., raw, raw - 1., raw + 3.];
                let (e, h) = p.indicate(&c, &g, GAS, GAS, dt);
                assert!(mean(h) >= last - 0.01);
                assert!(mean(h) <= raw + 1e-6);
                assert!((h[3] - h[0] - 5.).abs() < 1e-6);
                if i == hz * 60 {
                    assert!((293.0..330.).contains(&mean(h)));
                    assert!((mean(e) - mean(gas)).abs() < 0.1);
                }
                assert!(mean(h) - last < 3. * dt);
                last = mean(h);
            }
            assert!((350.0..396.).contains(&last));
            // Approaching caution progressively limits the admissible lag.
            for i in 1..=1000 {
                let top = 429. + 0.006 * f64::from(i);
                g.heads = [top - 5., top - 2., top - 3., top];
                let (_, h) = p.indicate(&c, &g, GAS, GAS, 0.05);
                assert!(top - h[3] <= 8. * (435. - top) + 1e-6);
            }
            assert_eq!(p.lag(), 0.);
            assert_eq!(p.weight(), 0.);
        }
    }

    #[test]
    fn faults_abnormal_probes_and_power_loss_release_the_climb_estimate() {
        let (c, g) = full();
        let mut p = takeoff();
        for i in 1..=250 {
            let sample = Ground {
                heads: [270. + f64::from(i) / 2.; 4],
                ..g
            };
            p.indicate(&c, &sample, GAS, GAS, 0.2);
        }
        assert!(p.lag() > 50.);
        let g = Ground {
            heads: [395.; 4],
            ..g
        };
        for (air, ground, raw) in [
            (
                Cruise {
                    healthy: false,
                    ..c
                },
                g,
                GAS,
            ),
            (
                Cruise {
                    running: false,
                    ..c
                },
                g,
                GAS,
            ),
            (Cruise { shaft_pct: 8., ..c }, g, GAS),
            (Cruise { map: f64::NAN, ..c }, g, GAS),
            (c, Ground { mixture: 0., ..g }, GAS),
            (
                c,
                Ground {
                    heads: [435.; 4],
                    ..g
                },
                GAS,
            ),
            (
                c,
                Ground {
                    heads: [395., 395., 412., 395.],
                    ..g
                },
                GAS,
            ),
            (
                c,
                Ground {
                    heads: [465.; 4],
                    ..g
                },
                GAS,
            ),
            (c, g, [1200., 450., 1200., 1200.]),
            (c, g, [1550.; 4]),
        ] {
            let mut trial = p.clone();
            assert_eq!(
                trial.indicate(&air, &ground, raw, raw, 0.1),
                (raw, ground.heads)
            );
            assert_eq!(trial.indicate(&c, &g, GAS, GAS, 0.1), (GAS, g.heads));
            assert_eq!(trial.lag(), 0.);
            assert_eq!(trial.weight(), 0.);
        }
    }

    #[test]
    fn reduced_power_returns_to_cruise_without_storing_an_outlier() {
        let (mut c, mut g) = full();
        let mut p = takeoff();
        for _ in 0..350 {
            p.indicate(&c, &g, GAS, GAS, 0.1);
        }
        c.rpm = 2499.;
        c.shaft_pct = 54.;
        c.map = 21.;
        c.gph = 12.8;
        g.lever = 0.65;
        let cruise = [1270., 1285., 1273., 1309.];
        let mut previous = 1310.;
        for _ in 0..240 {
            let (e, h) = p.indicate(&c, &g, GAS, cruise, 0.1);
            assert!((mean(e) - previous).abs() < 30.);
            previous = mean(e);
            assert_eq!(h, g.heads);
        }
        assert_eq!(p.indicate(&c, &g, GAS, cruise, 0.1), (cruise, g.heads));
        assert_eq!(p.weight(), 0.);
    }
}
