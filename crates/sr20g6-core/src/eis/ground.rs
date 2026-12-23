//! Probe heat storage during a start, taxi and shutdown. The simulator
//! reports gas temperatures that collapse then rebound as the shaft
//! comes to rest. Never use that stopped value as a new heat source.

#[derive(Clone, Copy, Debug)]
pub struct Ground {
    pub on_ground: bool,
    pub speed_ms: f64,
    /// Self-sustaining combustion, excluding starter-dependent pulses.
    pub running: bool,
    /// Effective firing fraction during an unsuccessful crank.
    pub weak_fire: f64,
    /// Ambient temperature at the probes, in degrees Celsius.
    pub oat_c: f64,
    pub rpm: f64,
    /// Throttle position distinguishes a stationary run-up from a departure.
    pub lever: f64,
    /// Actual pilot mixture position, used only by the EGT probes.
    pub mixture: f64,
    pub heads: [f64; 4],
}

fn ramp(low: f64, high: f64, x: f64) -> f64 {
    let t = ((x - low) / (high - low)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Ground head temperature after a witnessed stop. Model the slower
/// transfer of heat to the probes, retaining the simulator's cylinder
/// differences. The native temperatures still drive the engine itself.
#[derive(Clone, Debug, Default)]
pub struct HeadLag {
    mean: Option<f64>,
    previous: f64,
    rate: f64,
    fired: bool,
}

impl HeadLag {
    pub fn indicate(&mut self, g: &Ground, map: f64, dt: f64) -> [f64; 4] {
        let oat_c = g.oat_c;
        let raw = g.heads;
        let avg = raw.iter().sum::<f64>() * 0.25;
        let high = raw.into_iter().fold(f64::NEG_INFINITY, f64::max);
        if !g.enabled()
            || !(0.0..=1.0).contains(&dt)
            || !(-15.0..50.0).contains(&oat_c)
            || !(0.0..45.0).contains(&map)
            || high >= 320.
            || (self.mean.is_some() && (avg - self.previous).abs() > 5.)
        {
            *self = Self::default();
            return raw;
        }
        self.previous = avg;
        if self.mean.is_none() && g.running {
            // An already-running load has no valid thermal history.
            return raw;
        }
        let ambient = 32. + 1.8 * oat_c;
        if !self.fired && !g.running && (avg - ambient).abs() < 25. {
            self.mean = Some(avg);
            return raw;
        }
        self.fired |= g.running;
        let mean = self.mean.get_or_insert(avg);
        let excess = *mean - ambient;
        // Rate in degrees F/s. At the same outside temperature the
        // increase from 1,000 to 1,600 RPM follows the trapped charge.
        let target = if g.running {
            let charge = g.rpm * map;
            0.895 + 0.000031 * (charge.clamp(4000., 27500.) - 12600.)
                - excess / 270.
                - (*mean - 155.).max(0.) * 0.0011
        } else {
            // Heat already in the head continues to reach the probes
            // after cutoff. Subsequent cooling is much slower.
            -excess / 1800.
        };
        let tau = 20.;
        let decay = -(-dt / tau).exp_m1();
        *mean += target * dt + (self.rate - target) * tau * decay;
        self.rate += (target - self.rate) * decay;
        // At prolonged low power the native head can settle too early.
        // Only extend the allowance as all four heads warm. Preserve
        // the cold bound and the high-temperature release.
        let low = raw.into_iter().fold(f64::INFINITY, f64::min);
        let room = 32. + 32. * ramp(135., 185., low);
        *mean = mean.clamp(avg - 30., avg + room);
        let weight =
            g.weight() * ramp(320., 260., high) * ramp(-15., 5., oat_c) * ramp(50., 35., oat_c);
        let offset = (*mean - avg) * weight;
        raw.map(|v| v + offset)
    }
}

impl Ground {
    fn enabled(&self) -> bool {
        self.on_ground
            && (-100.0..2500.0).contains(&self.rpm)
            && self.weight() > 0.
            && self.speed_ms.abs() < 22.
            && self.heads.iter().all(|t| (-90.0..550.0).contains(t))
    }

    fn weight(&self) -> f64 {
        let speed = self.speed_ms.abs();
        let ordinary = ramp(2250., 1750., self.rpm) * ramp(22., 12., speed);
        if !(0.0..=1.).contains(&self.lever) {
            return ordinary;
        }
        // At the stationary 2,200 RPM check the native gas can lose
        // over 300 F in a quarter second with throttle closure. Carry
        // the same probe state through both mag checks and back to
        // idle. Keep the previous limits at high throttle and on roll.
        let runup =
            ramp(2500., 2250., self.rpm) * ramp(0.8, 0.6, self.lever) * ramp(11., 4., speed);
        ordinary.max(runup)
    }
}

#[derive(Clone, Debug, Default)]
pub struct Thermal {
    fast: [f64; 4],
    slow: [f64; 4],
    pulse_heat: [f64; 4],
    indicated: Option<[f64; 4]>,
    at_cutoff: Option<[f64; 4]>,
    stopped_s: f64,
    cutoff_air_f: Option<f64>,
    restart_heat: f64,
    weight: f64,
}

fn retained_excess(seconds: f64) -> f64 {
    let t = -seconds;
    0.16 * (t / 2.7).exp() + 0.30 * (t / 30.).exp() + 0.54 * (t / 200.).exp()
}

impl Thermal {
    pub fn weight(&self) -> f64 {
        self.weight
    }

    /// Driven by the four native probes individually. Ignition and
    /// plug offsets are added by the caller after this estimate.
    pub fn update(&mut self, g: &Ground, raw: [f64; 4], dt: f64) -> [f64; 4] {
        let enabled = g.enabled() && raw.iter().all(|t| (-90.0..1750.0).contains(t));
        if !enabled || !(0.0..=1.0).contains(&dt) {
            *self = Self::default();
            return raw;
        }
        if dt == 0. {
            return self.indicated.unwrap_or(raw);
        }
        let authority = g.weight();
        let previous = self.indicated;
        self.weight = if previous.is_none() {
            authority
        } else {
            authority.min(self.weight + dt / 3.)
        };
        let estimate: [f64; 4] = if g.running {
            // The reading inherited on first fire already includes any
            // residual pulse heat. Do not carry that heat into a later stop.
            self.pulse_heat = [0.; 4];
            // A pooled warm ground fit. Retain native variations with
            // load and mixture. Remove the extra heat on a cold channel.
            let offset = [26., -44., 19., -1.];
            // Higher charge heats the cold probes faster. Fade the extra
            // heat as the heads approach normal ground temperatures.
            let head = g.heads.iter().sum::<f64>() * 0.25;
            let charge = ramp(1200., 1600., g.rpm);
            let high = charge * ramp(265., 180., head);
            // The cold high-charge starts have a wider split, especially
            // on 1 and 3. Keep the cylinder terms zero-sum so they cannot
            // shift the bank mean in the normal operating range.
            let spread = [9., -13., 22., -18.];
            // The warm 1,600 RPM holds have a different split than
            // taxi. Keep these zero-sum terms separate from cold soak.
            let warm = charge * ramp(225., 300., head);
            let warm_spread = [6., -11., 12., -7.];
            // At run-up flow the native gas response to leaning is
            // stronger than the observed probe rise. Reduce only the
            // added common offset. Bound the correction by the mixture
            // travel AND actual excess gas heat, never the lever alone.
            // A single open or hot probe must not bias the other three.
            let mut bank = raw;
            bank.sort_unstable_by(f64::total_cmp);
            let rich = 1005. + 0.14 * (g.rpm.clamp(1200., 1700.) - 1600.);
            let excess = (0.5 * (bank[1] + bank[2]) - rich).clamp(0., 250.);
            let travel = if (0.0..=1.0).contains(&g.mixture) {
                (1. - g.mixture) * 690.
            } else {
                0.
            };
            // The first reductions from rich require more damping.
            // Cap the additional term to preserve the rise farther lean.
            let lean = charge * (0.45 * excess + (0.22 * excess).min(18.)).min(travel);
            let bias =
                204. + 0.032 * (g.rpm.clamp(700., 1650.) - 1200.) + 40. * high + 12. * warm - lean;
            let target: [f64; 4] = std::array::from_fn(|i| {
                raw[i]
                    + (bias + offset[i] + high * spread[i] + warm * warm_spread[i])
                        * ramp(350., 700., raw[i])
                        * ramp(1650., 1410., raw[i])
            });
            if self.at_cutoff.take().is_some() || previous.is_none() {
                // A loaded running engine is already warm. A real restart
                // inherits the temperature left at the end of coast-down.
                self.restart_heat = self.restart_heat.min(ramp(250., 300., head))
                    * (1. - retained_excess(self.stopped_s));
                self.fast = previous.unwrap_or(target);
                self.slow = self.fast;
            }
            self.stopped_s = 0.;
            self.cutoff_air_f = None;
            // At high flow a cold probe initially responds faster.
            // The slow element returns to its ordinary 65 s rate as
            // the heads warm. Neither term changes a taxi-speed start.
            let fast = -(-dt / (6.0 - 1.25 * high)).exp_m1();
            let cold = charge * ramp(155., 75., head);
            let rate = (1. - cold) / 65. + cold / 50.;
            // After a hot stop the probes can cool much faster than the
            // heads. As flow returns, recover the lost fraction at up to
            // the fast rate. Neither the steady target nor the reading
            // carried across first fire changes. Forget this history on
            // the ordinary slow time scale.
            // During acceleration the lower-flow path is weaker
            // and needs both retained heat and significant cooling.
            let partial = self.restart_heat * ramp(700., 1200., g.rpm);
            let recovery = self.restart_heat * (charge + (1. - charge) * partial);
            let slow = -(-dt * ((1. - recovery) * rate + recovery / 6.)).exp_m1();
            self.restart_heat *= (-dt / 65.).exp();
            std::array::from_fn(|i| {
                self.fast[i] += fast * (target[i] - self.fast[i]);
                self.slow[i] += slow * (target[i] - self.slow[i]);
                0.79 * self.fast[i] + 0.21 * self.slow[i]
            })
        } else {
            // Only a witnessed hot shutdown carries a recovery term.
            if self.at_cutoff.is_none() {
                self.cutoff_air_f = (previous.is_some() && (-40.0..55.).contains(&g.oat_c))
                    .then_some(32. + 1.8 * g.oat_c);
                self.restart_heat = if previous.is_some() {
                    ramp(250., 300., g.heads.iter().sum::<f64>() * 0.25)
                } else {
                    0.
                };
            }
            let initial = self.at_cutoff.get_or_insert(previous.unwrap_or(g.heads));
            self.stopped_s += dt;
            // Normalized excess over the cylinder head. Do not use RPM
            // zero crossings as new shutdowns, even during a crank.
            let retained = retained_excess(self.stopped_s);
            // On a long stop the exhaust probes can cool below the
            // heads. Keep the original rapid losses. A slower term
            // removes at most 44% of the head-to-air difference.
            // Freeze the air reference at this witnessed shutdown.
            let u = (self.stopped_s / 680.).powi(3);
            let air = 0.44 * u / (1. + u);
            // A native "running" flag during starter-dependent firing can
            // give more than 1,200 F of gas at 240 RPM. Heat the fast
            // element only in proportion to actual firing above the
            // simulator's no-fire floor. A weak burst must not restart
            // the shutdown clock or create a false hot restart.
            let fraction = if (0.0..=1.).contains(&g.weak_fire) {
                g.weak_fire
            } else {
                0.
            };
            let pulse = -(-dt / 6.).exp_m1();
            std::array::from_fn(|i| {
                let head = g.heads[i];
                let cooling = self
                    .cutoff_air_f
                    .map_or(0., |ambient| (head - ambient).max(0.) * air);
                let coast = head + (initial[i] - head) * retained - cooling;
                let excess = fraction * (raw[i] - coast).max(0.);
                self.pulse_heat[i] += pulse * (excess - self.pulse_heat[i]);
                coast + self.pulse_heat[i]
            })
        };
        let value = std::array::from_fn(|i| raw[i] + (estimate[i] - raw[i]) * self.weight);
        self.indicated = Some(value);
        value
    }
}

/// Carry a warm probe through the brief transition out of ground
/// operation. This term has no steady power or temperature target.
#[derive(Clone, Debug, Default)]
pub struct Takeoff {
    previous: Option<([f64; 4], f64)>,
}

impl Takeoff {
    pub fn indicate(
        &mut self,
        g: &Ground,
        healthy: bool,
        raw: [f64; 4],
        ordinary: [f64; 4],
        dt: f64,
    ) -> ([f64; 4], [f64; 4]) {
        let current = (ordinary, g.heads);
        let speed = g.speed_ms.abs();
        let head = g.heads.iter().sum::<f64>() / 4.;
        let gas = raw.iter().sum::<f64>() / 4.;
        if !healthy
            || !g.on_ground
            || !g.running
            || !(0.0..=1.).contains(&dt)
            || !(0.0..22.).contains(&speed)
            || !(0.0..=1.).contains(&g.lever)
            || !(0.9..=1.).contains(&g.mixture)
            || !(650.0..2900.).contains(&g.rpm)
            || !g
                .heads
                .iter()
                .all(|v| (150.0..320.).contains(v) && (v - head).abs() < 18.)
            || !raw
                .iter()
                .all(|v| (650.0..1500.).contains(v) && (v - gas).abs() < 40.)
            || !ordinary.iter().all(|v| (650.0..1550.).contains(v))
        {
            self.previous = None;
            return current;
        }
        let Some((prior, retained)) = self.previous.take() else {
            if g.weight() > 0.999 && speed < 4. && g.lever < 0.6 {
                self.previous = Some((ordinary, head));
            }
            return current;
        };
        if g.weight() > 0.999 {
            self.previous = Some((ordinary, head));
            return current;
        }
        if g.lever < 0.6 || g.rpm < 1700. || gas < 950. {
            return current;
        }
        // At full power, keep only a lag on the rising exhaust signal.
        // Never hold an individual cylinder above a falling reading.
        let blend = ramp(22., 12., speed);
        let keep = (-dt / 2.1).exp() * blend;
        let exhaust =
            std::array::from_fn(|i| ordinary[i] - (ordinary[i] - prior[i]).clamp(0., 260.) * keep);
        // The heads can still have a positive residual at release.
        // Preserve only that heat. A hotter reading always passes.
        let offset = (retained - head).clamp(0., 64.) * (-dt / 8.).exp() * blend;
        self.previous = Some((exhaust, head + offset));
        (exhaust, g.heads.map(|v| v + offset))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(run: bool) -> Ground {
        Ground {
            running: run,
            weak_fire: 0.,
            oat_c: 20.,
            lever: 1.,
            rpm: if run { 1200. } else { 0. },
            mixture: 1.,
            speed_ms: 0.,
            on_ground: true,
            heads: [65.; 4],
        }
    }

    const GAS: [f64; 4] = [940., 959., 949., 957.];

    #[test]
    fn a_cold_head_lags_then_warms_with_charge() {
        for hz in [10, 30, 120] {
            let dt = 1. / hz as f64;
            for (rpm, map, native_rise, expected) in [
                (1000., 13., 58., 81.),
                (1200., 12.92, 70., 89.),
                (1600., 15.2, 126., 111.),
            ] {
                let mut lag = HeadLag::default();
                let mut g = sample(false);
                g.heads = [64., 65., 66., 67.];
                let start = g.heads;
                assert_eq!(lag.indicate(&g, 29., dt), start);
                g.running = true;
                g.rpm = rpm;
                let mut result = start;
                for frame in 1..=120 * hz {
                    let t = frame as f64 * dt;
                    g.heads = start.map(|v| v + native_rise * t / 120.);
                    result = lag.indicate(&g, map, dt);
                    if frame == 10 * hz {
                        assert!((1.5..3.7).contains(&(result[0] - start[0])));
                    }
                }
                assert!(
                    (result[0] - start[0] - expected).abs() < 4.,
                    "{rpm} {result:?}"
                );
                assert!((result[3] - result[0] - 3.).abs() < 1e-6);
                g.running = false;
                g.rpm = -38.;
                let coast = lag.indicate(&g, 29., dt);
                assert!((coast[0] - result[0]).abs() < 0.2);
                g.on_ground = false;
                assert_eq!(lag.indicate(&g, 29., dt), g.heads);
            }
        }
    }

    #[test]
    fn do_not_hide_a_hot_head_or_modify_a_running_load() {
        let mut lag = HeadLag::default();
        let mut g = sample(true);
        assert_eq!(lag.indicate(&g, 13., 0.5), g.heads);
        g.running = false;
        lag.indicate(&g, 29., 0.5);
        g.running = true;
        for _ in 0..60 {
            lag.indicate(&g, 13., 0.5);
        }
        assert_ne!(lag.indicate(&g, 13., 0.5), g.heads);
        g.heads[1] = 438.;
        assert_eq!(lag.indicate(&g, 13., 0.5), g.heads);
        g.heads[1] = 65.;
        assert_eq!(lag.indicate(&g, 13., 0.5), g.heads);
    }

    #[test]
    fn cold_and_warm_runup_offsets_keep_independent_cylinder_splits() {
        let mut g = sample(true);
        g.rpm = 1600.;
        let mut m = Thermal::default();
        let hot = [1008.; 4];
        let cold = m.update(&g, hot, 0.1);
        g.heads = [310.; 4];
        let warm = Thermal::default().update(&g, hot, 0.1);
        let mean = |v: [f64; 4]| v.iter().sum::<f64>() * 0.25;
        assert!((mean(cold) - 1264.8).abs() < 0.01);
        assert!((mean(warm) - 1236.8).abs() < 0.01);
        assert!(cold[2] > cold[0] && cold[0] > cold[3] && cold[3] > cold[1]);
        for n in 0..4 {
            assert!((cold[n] - mean(cold) - [35., -57., 41., -19.][n]).abs() < 0.01);
            assert!((warm[n] - mean(warm) - [32., -55., 31., -8.][n]).abs() < 0.01);
        }
        g.rpm = 2250.;
        assert_eq!(m.update(&g, hot, 0.1), hot);
    }

    #[test]
    fn lean_ground_response_preserves_native_signal_and_releases() {
        let mut g = sample(true);
        g.rpm = 1600.;
        g.heads = [315.; 4];
        let probe = |g: &Ground, raw| Thermal::default().update(g, raw, 0.1);
        let rich = probe(&g, [1005.; 4]);
        g.mixture = 0.8;
        let lean = probe(&g, [1185.; 4]);
        for i in 0..4 {
            let change = lean[i] - rich[i];
            // About 0.84 GPH less fuel during the warm .8 lever hold.
            assert!((80.0..82.).contains(&change), "lean rise {change}");
        }
        let low = probe(&g, [1185., 1185., 180., 1185.]);
        assert_eq!(low[2], 180.);
        let high = probe(&g, [1185., 1185., 1670., 1185.]);
        assert_eq!(high[2], 1670.);
        assert_eq!(low[0], lean[0]);
        assert_eq!(high[0], lean[0]);
        let hot = [1212., 1232., 1221., 1230.];
        g.mixture = 0.72;
        let display = probe(&g, hot);
        assert!(display[0] > lean[0]);
        let split = lean[1] - lean[0];
        assert!((display[1] - display[0] - split - (hot[1] - hot[0])).abs() < 0.01);
        // Lever travel without a native gas rise must have no effect.
        assert_eq!(probe(&g, [1005.; 4]), rich);
        g.rpm = 1200.;
        let idle = probe(&g, hot);
        g.mixture = 1.;
        assert_eq!(probe(&g, hot), idle);
        g.rpm = 1600.;
        g.mixture = 0.72;
        g.on_ground = false;
        assert_eq!(probe(&g, hot), hot);
    }

    #[test]
    fn cold_high_power_tracks_the_four_probes_and_releases_when_hot() {
        // Approximate native channels from the cold 1,600 RPM hold.
        for hz in [15, 60, 120] {
            let dt = 1. / hz as f64;
            let mut m = Thermal::default();
            m.update(&sample(false), [68.; 4], dt);
            let mut g = sample(true);
            g.rpm = 1600.;
            let raw = [996., 1016., 1005., 1014.];
            let mut y = raw;
            for tick in 1..=hz * 120 {
                // The heads also warm over the two-minute hold.
                g.heads = [68. + 111. * tick as f64 * dt / 120.; 4];
                y = m.update(&g, raw, dt);
                if tick == hz * 10 {
                    let bank = y.iter().sum::<f64>() / 4.;
                    assert!((930. ..955.).contains(&bank), "ten-second rise {bank}");
                }
            }
            assert!(y[2] > y[0] && y[0] > y[3] && y[3] > y[1]);
            assert!((1215. ..1235.).contains(&(y.iter().sum::<f64>() / 4.)));
            let mut stop = sample(false);
            stop.heads = [305.; 4];
            let mut last = y;
            for _ in 0..hz * 15 {
                let cooled = m.update(&stop, [68.; 4], dt);
                assert!(cooled.iter().zip(last).all(|(a, b)| *a < b));
                last = cooled;
            }
            g.heads = stop.heads;
            let restart = m.update(&g, raw, dt);
            assert!(restart.iter().zip(last).all(|(a, b)| *a > b && *a - b < 6.));
        }
    }

    #[test]
    fn brief_starter_firing_only_warms_the_fast_element() {
        for hz in [15, 60, 120] {
            let dt = 1. / hz as f64;
            let mut g = sample(false);
            let mut m = Thermal::default();
            let cold = m.update(&g, [65.; 4], dt);
            g.rpm = 235.;
            let spikes = [1230., 1230., 65., 1150.];
            // An unlit crank or bad fraction must add no heat.
            for duty in [0., -1., 1.1, f64::NAN] {
                g.weak_fire = duty;
                assert_eq!(m.update(&g, spikes, dt), cold);
            }
            // Mean excess firing during a wet crank. An inactive probe
            // must stay cool even if its neighbors see hot gas.
            g.weak_fire = 0.023;
            for _ in 0..hz * 2 {
                m.update(&g, spikes, dt);
            }
            let y = m.indicated.unwrap();
            let expected = 65. + 0.023 * (1230. - 65.) * (1. - (-2.0_f64 / 6.).exp());
            assert!((y[0] - expected).abs() < 1.0e-9);
            assert_eq!(y[2], 65.);
            assert!(y[0] > y[3] && y[3] > 65.);
            g.weak_fire = 0.;
            for _ in 0..hz * 3 {
                m.update(&g, [900.; 4], dt);
            }
            let now = m.indicated.unwrap()[0];
            assert!(now < y[0] && now > 65.);
            m.update(&sample(true), GAS, dt);
            assert_eq!(m.pulse_heat, [0.; 4]);
            assert_eq!(m.stopped_s, 0.);
        }
    }

    #[test]
    fn weak_attempt_preserves_hot_cutoff_history() {
        let mut g = sample(true);
        g.heads = [309.; 4];
        let mut m = Thermal::default();
        m.update(&g, GAS, 0.05);
        g.running = false;
        g.rpm = 0.;
        for _ in 0..2400 {
            m.update(&g, [65.; 4], 0.05);
        }
        let mut dry = m.clone();
        for _ in 0..50 {
            g.weak_fire = 0.;
            dry.update(&g, [68.; 4], 0.05);
            g.weak_fire = 0.03;
            m.update(&g, [1230.; 4], 0.05);
        }
        let pulse = m.indicated.unwrap()[0] - dry.indicated.unwrap()[0];
        assert!((1. ..12.).contains(&pulse));
        assert_eq!(m.stopped_s, dry.stopped_s);
        assert_eq!(m.at_cutoff, dry.at_cutoff);
        g.running = true;
        g.weak_fire = 0.;
        g.rpm = 800.;
        m.update(&g, GAS, 0.05);
        dry.update(&g, GAS, 0.05);
        assert_eq!(m.restart_heat, dry.restart_heat);
        assert!(m.restart_heat > 0.65);
    }

    #[test]
    fn hot_restart_reheats_at_high_flow_without_a_step_at_first_fire() {
        for hz in [15, 60, 120] {
            let dt = 1. / hz as f64;
            let mut g = sample(true);
            g.rpm = 720.;
            g.heads = [315.; 4];
            let mut m = Thermal::default();
            let idle = [852.; 4];
            m.update(&g, idle, dt);
            g.running = false;
            g.rpm = 0.;
            for n in 1..=140 * hz {
                g.heads = [315. - 20. * n as f64 / (140 * hz) as f64; 4];
                m.update(&g, [68.; 4], dt);
            }
            let prior = m.indicated.unwrap();
            assert!((475. ..520.).contains(&prior[0]));
            g.running = true;
            g.rpm = 550.;
            let first = m.update(&g, idle, dt);
            assert!(first[0] > prior[0] && first[0] - prior[0] < 6.);
            assert!((0.70..0.75).contains(&m.restart_heat));
            let mut old = m.clone();
            old.restart_heat = 0.;
            for n in 1..=15 * hz {
                g.rpm = (550. + 230. * n as f64 * dt).min(1600.);
                let raw = [1004.; 4];
                let now = m.update(&g, raw, dt);
                let baseline = old.update(&g, raw, dt);
                if g.rpm <= 700. {
                    assert_eq!(now, baseline);
                }
                if (1150. ..1200.).contains(&g.rpm) {
                    assert!(now[0] > baseline[0] + 3.);
                }
                if n == 15 * hz {
                    let mean = now.iter().sum::<f64>() * 0.25;
                    assert!((1110. ..1160.).contains(&mean));
                    assert!((65. ..100.).contains(&(now[0] - baseline[0])));
                }
            }
            g.on_ground = false;
            assert_eq!(m.update(&g, GAS, dt), GAS);
            assert_eq!(m.restart_heat, 0.);
        }
    }

    #[test]
    fn restart_memory_requires_both_a_hot_stop_and_still_hot_heads() {
        for (stop, start, witnessed) in
            [(235., 300., true), (315., 240., true), (315., 295., false)]
        {
            let mut m = Thermal::default();
            let mut g = sample(true);
            g.heads = [stop; 4];
            if witnessed {
                m.update(&g, GAS, 0.1);
            }
            g.running = false;
            for _ in 0..100 {
                m.update(&g, GAS, 0.1);
            }
            g.running = true;
            g.heads = [start; 4];
            m.update(&g, GAS, 0.1);
            assert_eq!(m.restart_heat, 0.);
        }
    }

    #[test]
    fn cold_start_converges_with_real_elapsed_time() {
        for hz in [10, 30, 60, 120] {
            let mut m = Thermal::default();
            let dt = 1. / hz as f64;
            let cold = sample(false);
            assert_eq!(m.update(&cold, [621.; 4], dt), cold.heads);
            for n in 1..=hz * 121 {
                let y = m.update(&sample(true), GAS, dt);
                let avg = y.iter().sum::<f64>() / 4.;
                if n == hz {
                    assert!((165. ..215.).contains(&avg));
                }
                if n == hz * 10 {
                    assert!((740. ..850.).contains(&avg));
                }
                if n == hz * 120 {
                    assert!((1100. ..1130.).contains(&avg));
                    assert!(y[0] > y[1] + 40.);
                }
            }
        }
    }

    #[test]
    fn extended_park_cools_exhaust_below_heads_after_a_witnessed_cutoff() {
        for hz in [2, 10, 60] {
            let mut m = Thermal::default();
            let dt = 1. / f64::from(hz);
            let mut g = sample(true);
            g.heads = [300.; 4];
            let initial = m.update(&g, GAS, dt);
            let mut last = initial;
            g.running = false;
            g.rpm = 0.;
            for i in 1..=hz * 1800 {
                let t = dt * f64::from(i);
                let head = 68. + 232. * (-t / 2200.).exp();
                g.heads = [head; 4];
                let now = m.update(&g, [645.; 4], dt);
                for k in 0..4 {
                    assert!(now[k] <= last[k] && now[k] > 68.);
                    if i == 135 * hz || i == 500 * hz {
                        let base = head + (initial[k] - head) * retained_excess(t);
                        if i == 135 * hz {
                            assert!((0.5..1.).contains(&(base - now[k])));
                        } else {
                            assert!((21.0..25.).contains(&(base - now[k])));
                        }
                    }
                }
                last = now;
            }
            assert!((35.0..50.).contains(&(g.heads[0] - last[0])));
            g.running = true;
            g.rpm = 1200.;
            let restart = m.update(&g, GAS, dt);
            assert!(restart[0] > last[0] && restart[0] - last[0] < 160. * dt);
        }
    }

    #[test]
    fn cooling_needs_valid_ambient_at_cutoff_and_never_warms_cold_gas() {
        for oat_c in [f64::NAN, -50., 70.] {
            let mut m = Thermal::default();
            let mut g = sample(true);
            g.heads = [250.; 4];
            let initial = m.update(&g, GAS, 0.5);
            g.running = false;
            g.oat_c = oat_c;
            for _ in 0..2000 {
                m.update(&g, GAS, 0.5);
                g.oat_c = 21.;
            }
            assert!(
                (m.indicated.unwrap()[0] - 250. - (initial[0] - 250.) * retained_excess(1000.))
                    .abs()
                    < 1e-7
            );
        }
        let mut m = Thermal::default();
        let g = sample(false);
        for _ in 0..2000 {
            assert_eq!(m.update(&g, [65.; 4], 0.5), g.heads);
        }
    }

    #[test]
    fn cutoff_survives_shaft_reversal_and_restart() {
        let mut m = Thermal::default();
        let mut y = m.update(&sample(true), GAS, 0.05);
        for i in 0..200 {
            let mut stopped = sample(false);
            stopped.heads = [190.; 4];
            stopped.rpm = [71., 9., -37., 0.][i % 4];
            let raw = if i % 2 == 0 { [68.; 4] } else { [651.; 4] };
            let next = m.update(&stopped, raw, 0.05);
            for k in 0..4 {
                assert!(next[k] < y[k] && next[k] > y[k] - 5.);
            }
            y = next;
        }
        assert!((820. ..940.).contains(&y[0]));
        assert_eq!(m.update(&sample(false), [68.; 4], 0.), y);
        let restart = m.update(&sample(true), GAS, 0.05);
        assert!(restart[0] > y[0] && restart[0] < y[0] + 3.);
    }

    #[test]
    fn sustained_taxi_heat_is_not_clipped_after_three_minutes() {
        for hz in [10, 60] {
            let mut lag = HeadLag::default();
            let mut g = sample(false);
            let dt = 1. / f64::from(hz);
            let split = [-2., 1., 3., -2.];
            g.heads = split.map(|v| v + 60.);
            lag.indicate(&g, 29., dt);
            g.running = true;
            g.rpm = 1190.;
            g.lever = 0.13;
            let mut last = 60.;
            for i in 1..=330 * hz {
                let t = f64::from(i) * dt;
                let native = 60. + 164. * (1. - (-t / 205.).exp());
                g.heads = split.map(|v| v + native);
                let heads = lag.indicate(&g, 12.9, dt);
                let mean = heads.iter().sum::<f64>() * 0.25;
                assert!((mean - last).abs() < 1.2 * dt);
                assert!(mean - native <= 64.);
                for j in 0..4 {
                    assert!((heads[j] - mean - split[j]).abs() < 1e-8);
                }
                last = mean;
            }
            assert!((232.0..260.).contains(&last), "head at 330 seconds {last}");
            g.heads[2] = 352.;
            assert_eq!(lag.indicate(&g, 12.9, dt), g.heads);
        }
    }

    #[test]
    fn stationary_runup_holds_heat_through_a_rapid_throttle_closure() {
        for hz in [10, 30, 120] {
            let dt = 1. / f64::from(hz);
            let mut g = sample(true);
            g.lever = 0.54;
            g.rpm = 2190.;
            g.heads = [250.; 4];
            let mut thermal = Thermal::default();
            let mut head = HeadLag::default();
            // A valid cold history is required by the head correction.
            let mut earlier = g;
            earlier.running = false;
            earlier.rpm = 0.;
            earlier.heads = [215.; 4];
            head.indicate(&earlier, 29., dt);
            let mut bank = 0.;
            let mut shown = 0.;
            for i in 0..20 * hz {
                g.heads = [215. + 2.45 * f64::from(i) * dt; 4];
                shown = head.indicate(&g, 19.6, dt)[0];
                bank = thermal.update(&g, [1086.; 4], dt).iter().sum::<f64>() / 4.;
            }
            let (mut previous, mut last) = (bank, shown);
            let mut values = vec![bank];
            g.lever = 0.;
            for i in 1..=14 * hz {
                let t = f64::from(i) * dt;
                g.rpm = 730. + 1460. * (-t / 1.65).exp();
                g.heads = [264. - 0.42 * t; 4];
                let head = head.indicate(&g, 12., dt)[0];
                let raw = 828. - 80. * (-t / 2.).exp();
                let next = thermal.update(&g, [raw; 4], dt).iter().sum::<f64>() / 4.;
                assert!(
                    (next - previous).abs() < 70. * dt,
                    "EGT {previous} -> {next}"
                );
                assert!((head - last).abs() < 3. * dt, "CHT {last} -> {head}");
                values.push(next);
                last = head;
                previous = next;
            }
            assert!((1250.0..1400.).contains(&bank));
            assert!(
                values
                    .windows(hz as usize + 1)
                    .all(|w| (w[0] - w[hz as usize]).abs() < 70.)
            );
            assert!(bank - previous > 100.);
            assert!(last > shown, "CHT after return {last} vs {shown}");
            assert_eq!(thermal.weight(), 1.);
        }
    }

    #[test]
    fn stationary_runup_transfers_at_takeoff_and_keeps_each_channel_distinct() {
        let mut g = sample(true);
        g.lever = 0.55;
        g.rpm = 2200.;
        g.heads = [260.; 4];
        let mut p = Thermal::default();
        let before = p.update(&g, [1080.; 4], 0.1);
        assert_eq!(p.weight(), 1.);
        let after = p.update(&g, [1080., 1150., 1080., 1080.], 0.1);
        assert!(after[1] > before[1]);
        for k in [0, 2, 3] {
            assert_eq!(before[k], after[k]);
        }
        for mut raised in [
            Ground { lever: 0.85, ..g },
            Ground {
                lever: f64::NAN,
                ..g
            },
            Ground { speed_ms: 12., ..g },
        ] {
            raised.rpm = 2250.;
            assert_eq!(p.update(&raised, GAS, 0.05), GAS);
            assert_eq!(p.weight(), 0.);
        }
        // The normal takeoff boundary still applies at high throttle.
        assert_eq!(g.weight(), 1.);
        assert!(Ground { lever: 1., ..g }.weight() < 0.05);
        g.rpm = 2500.;
        assert_eq!(p.update(&g, GAS, 0.05), GAS);
        g.rpm = 2100.;
        g.on_ground = false;
        assert_eq!(p.update(&g, GAS, 0.05), GAS);
    }

    #[test]
    fn takeoff_power_after_a_runup_releases_the_probes_smoothly() {
        for hz in [10, 30, 120] {
            let dt = 1. / f64::from(hz);
            let mut takeoff = Takeoff::default();
            let mut g = sample(true);
            g.rpm = 725.;
            g.lever = 0.;
            g.heads = [271.; 4];
            let old = [1055., 1010., 1060., 1035.];
            let out = takeoff.indicate(&g, true, [830.; 4], old, dt);
            assert_eq!(out, (old, g.heads));
            g.lever = 1.;
            g.rpm = 2200.;
            g.heads = [254.; 4];
            let hot = [1200., 1225., 1210., 1225.];
            let (egt, head) = takeoff.indicate(&g, true, hot, hot, dt);
            assert!(egt[0] > old[0] && egt[0] < old[0] + 125. * dt);
            assert!(head[0] > 271. - 3. * dt && head[0] <= 271.);
            for n in 1..=12 * hz {
                g.rpm = 2700.;
                let t = dt * f64::from(n);
                g.heads = [254. + 4. * t; 4];
                g.speed_ms = 2.5 * t;
                let before = takeoff.indicate(&g, true, hot, hot, dt);
                assert!(before.1[0] >= g.heads[0]);
                if t >= 9. {
                    assert_eq!(before, (hot, g.heads));
                }
            }
        }
    }

    #[test]
    fn takeoff_transition_requires_prior_ground_heat_and_valid_signals() {
        let mut g = sample(true);
        g.lever = 0.;
        g.heads = [275.; 4];
        let mut ready = Takeoff::default();
        ready.indicate(&g, true, [850.; 4], [1045.; 4], 0.1);
        g.lever = 1.;
        g.rpm = 2300.;
        g.heads = [255.; 4];
        let gas = [1215.; 4];
        let mut clean = Takeoff::default();
        assert_eq!(clean.indicate(&g, true, gas, gas, 0.1), (gas, g.heads));
        for (case, valid, raw) in [
            (
                Ground {
                    on_ground: false,
                    ..g
                },
                true,
                gas,
            ),
            (
                Ground {
                    running: false,
                    ..g
                },
                true,
                gas,
            ),
            (Ground { speed_ms: 22., ..g }, true, gas),
            (Ground { mixture: 0., ..g }, true, gas),
            (
                Ground {
                    heads: [420.; 4],
                    ..g
                },
                true,
                gas,
            ),
            (g, true, [1215., 1215., 500., 1215.]),
            (g, true, [1580.; 4]),
            (g, false, gas),
        ] {
            let mut model = ready.clone();
            assert_eq!(
                model.indicate(&case, valid, raw, raw, 0.05),
                (raw, case.heads)
            );
            assert_eq!(model.indicate(&g, true, gas, gas, 0.05), (gas, g.heads));
        }
    }

    #[test]
    fn releases_by_takeoff_and_discards_invalid_history() {
        let mut m = Thermal::default();
        let mut g = sample(true);
        for rpm in 1600..=2250 {
            g.rpm = rpm as f64;
            let y = m.update(&g, GAS, 0.04);
            if rpm == 2250 {
                assert_eq!(y, GAS);
            }
        }
        assert_eq!(m.weight(), 0.);
        g.rpm = 1200.;
        g.on_ground = false;
        assert_eq!(m.update(&g, GAS, 0.04), GAS);
        g.on_ground = true;
        m.update(&g, GAS, 0.04);
        assert_eq!(m.update(&g, [2000.; 4], 0.05), [2000.; 4]);
        assert_eq!(m.weight(), 0.);
        assert_eq!(m.update(&g, GAS, 1.1), GAS);
    }
}
