//! Rate-dependent damping on the two mains. X-Plane continues to
//! compute the wheel reactions, spring forces, tire motion and contact flags.
use crate::sim::{Ref, Sim};

// Above the knee the force is continuous with A's incremental slope.
const KNEE_MPS: f32 = 0.12;
const FAST_SLOPE: f32 = 290. / 771.;
// Bound both relaxation terms and keep the coefficient finite at rest.
const MAXIMUM: f32 = 2.;
const REBOUND_MPS: f32 = 0.04;
const RELAXATION_S: f32 = 771. / 3131.84;

#[derive(Clone, Copy, Debug, Default)]
struct Rebound {
    speed: f32,
    travel: Option<f32>,
}

fn fraction(x: f32, compression: f32, memory: &mut Rebound, dt: f32, applied: f32) -> f32 {
    if x > 0. && compression < 0. {
        // Relax the full force curve on a slowing rebound. Never carry
        // the stored speed across free travel or reversal.
        let speed = -compression;
        let rate = speed.min(REBOUND_MPS);
        // V uses native c/k. Only the U experiment follows each leg's
        // previously applied coefficient over the elapsed interval.
        let relaxation = if cfg!(feature = "rebound-138u") {
            RELAXATION_S * applied.clamp(1., MAXIMUM)
        } else {
            RELAXATION_S
        };
        let decay = (-dt / relaxation).exp();
        memory.speed = rate + (memory.speed - rate).max(0.) * decay;

        // The tire can compress again even as total strut travel extends.
        // Follow decreasing travel directly, recovering over the same c/k
        // time as the rate term.
        let previous = memory.travel.unwrap_or(x);
        let travel = x - (x - previous).max(0.) * decay;
        memory.travel = Some(travel);
        let travel_limit = RELAXATION_S * speed.max(REBOUND_MPS);
        if !cfg!(feature = "rebound-138u") {
            // 1.38V limits the rise to the travel equivalent of the
            // relaxed rebound force, then combines both contributions.
            let equivalent = speed.max(memory.speed) * RELAXATION_S;
            let rise = (x.min(equivalent) - previous).max(0.);
            return (memory.speed / rate + rise / travel_limit).min(MAXIMUM);
        }
        // U fixes the ceiling at the knee as the rate history decays.
        let rise = (x.min(travel_limit) - previous).max(0.);
        let transient = rise / travel_limit;
        // The next physics frame sees this coefficient. When extension
        // slows, retain the part of the rate history above BOTH the
        // current rate and the relaxed spring travel expressed as a rate.
        // At steady extension or above the knee this term is zero.
        let lag = (memory.speed - rate.max(travel / RELAXATION_S)).max(0.);
        return ((memory.speed + lag) / rate + transient).min(MAXIMUM);
    }
    *memory = Rebound::default();
    if compression > KNEE_MPS {
        FAST_SLOPE + (1. - FAST_SLOPE) * KNEE_MPS / compression
    } else {
        1.
    }
}

#[derive(Clone, Debug)]
pub(crate) struct Mains {
    damping: Ref,
    deflection: Ref,
    rate: Ref,
    vertical: Ref,
    height: Ref,
    base: Option<[f32; 2]>,
    written: [Option<f32>; 2],
    rebound: [Rebound; 2],
    pub(super) blocked: bool,
}

impl Default for Mains {
    fn default() -> Self {
        Self {
            damping: Ref::new("sim/aircraft/parts/acf_geardmp"),
            deflection: Ref::new("sim/flightmodel2/gear/tire_vertical_deflection_mtr"),
            rate: Ref::new("sim/flightmodel2/gear/total_deflection_rate"),
            vertical: Ref::new("sim/flightmodel/position/local_vy"),
            height: Ref::new("sim/flightmodel/position/y_agl"),
            base: None,
            written: [None; 2],
            rebound: [Rebound::default(); 2],
            blocked: false,
        }
    }
}

#[cfg(all(test, not(feature = "rebound-138u")))]
#[test]
fn systems_build_keeps_the_138v_rebound_curve() {
    // Golden trace from the frozen pilot build, including increasing tire
    // compression during extension, reversal and loss of contact. Allow
    // two ulps for differences in exp() between target math libraries.
    for applied in [FAST_SLOPE, 1., 1.5, MAXIMUM] {
        let mut state = Rebound::default();
        for (x, rate, dt, expected) in [
            (0.006, -0.070, 0.020, 0x3f800000),
            (0.009, -0.031, 0.030, 0x3fc7e4bb),
            (0.011, -0.022, 0.015, 0x40000000),
            (0.012, -0.020, 0.050, 0x3ff6b7a3),
            (0.011, 0.350, 0.030, 0x3f170c4e),
            (0.009, -0.030, 0.030, 0x3f800000),
            (0.000, -0.020, 0.030, 0x3f800000),
        ] {
            let ratio = fraction(x, rate, &mut state, dt, applied);
            assert!(ratio.to_bits().abs_diff(expected) <= 2, "{ratio}");
        }
        assert_eq!((state.speed, state.travel), (0., None));
    }
}

fn read(sim: &dyn Sim, slot: Ref) -> Option<[f32; 2]> {
    let mut values = [0.; 2];
    (slot.bound() && sim.get_vf(slot.handle, 1, &mut values) == 2).then_some(values)
}

impl Mains {
    pub(super) fn bind(&mut self, sim: &dyn Sim) {
        for slot in [
            &mut self.deflection,
            &mut self.rate,
            &mut self.vertical,
            &mut self.height,
        ] {
            if !slot.bind(sim) {
                return;
            }
        }
        if self.damping.bind(sim) && !self.damping.writable(sim) {
            self.damping.unbind();
        }
    }

    pub(super) fn scale(&self, i: usize) -> f64 {
        match (self.base, self.written[i]) {
            (Some(base), Some(sent)) => f64::from(sent / base[i]),
            _ => 1.,
        }
    }

    pub(crate) fn release(&mut self, sim: &dyn Sim) {
        self.rebound = [Rebound::default(); 2];
        let Some(base) = self.base else { return };
        for i in 0..2 {
            let Some(sent) = self.written[i] else {
                continue;
            };
            let mut now = [0.];
            let index = (1 + i) as i32;
            if sim.get_vf(self.damping.handle, index, &mut now) != 1 {
                continue;
            }
            if now[0] == sent {
                sim.set_vf(self.damping.handle, index, &base[i..=i]);
                if sim.get_vf(self.damping.handle, index, &mut now) != 1 || now[0] == sent {
                    self.blocked = true;
                    continue;
                }
            }
            self.written[i] = None;
        }
    }

    pub(super) fn reset(&mut self, sim: &dyn Sim) {
        self.release(sim);
        if self.written == [None; 2] {
            self.base = None;
            self.blocked = false;
        }
    }

    fn scales(&mut self, sim: &dyn Sim, dt: f32) -> Option<[f32; 2]> {
        let y = self.height.scalar(sim);
        let vy = self.vertical.scalar(sim);
        if !(-0.5..=2.).contains(&y) || !vy.is_finite() {
            return None;
        }
        let x = read(sim, self.deflection)?;
        let v = read(sim, self.rate)?;
        let mut scale = [1.; 2];
        for i in 0..2 {
            if !x[i].is_finite() || x[i] < 0. || !v[i].is_finite() {
                return None;
            }
            // Before the first loaded frame the simulator's deflection rate
            // tracks empty travel to the surface. Estimate closing speed
            // from aircraft descent until the individual strut compresses.
            let speed = if x[i] > 0. { v[i] } else { -vy };
            let applied = self.scale(i) as f32;
            scale[i] = fraction(x[i], speed, &mut self.rebound[i], dt, applied);
        }
        Some(scale)
    }

    pub(super) fn update(&mut self, sim: &dyn Sim, live: bool, dt: f32) {
        if !live || !self.damping.bound() || self.blocked || !(dt > 0. && dt <= 1.) {
            self.release(sim);
            return;
        }
        let Some(now) = read(sim, self.damping) else {
            self.release(sim);
            return;
        };
        // The simulator exposes K's 771 lbf s/ft as about 11.24 kN s/m.
        // Never treat a different spring trial or a foreign value as K.
        let base = match self.base {
            Some(base) => base,
            None if now[0] == now[1] && (11200.0..=11290.0).contains(&now[0]) => {
                self.base = Some(now);
                now
            }
            None => return,
        };
        if (0..2).any(|i| now[i] != self.written[i].unwrap_or(base[i])) {
            self.blocked = true;
            self.release(sim);
            return;
        }
        let Some(scale) = self.scales(sim, dt) else {
            self.release(sim);
            return;
        };
        for i in 0..2 {
            let target = base[i] * scale[i];
            if target == now[i] {
                continue;
            }
            let offset = (1 + i) as i32;
            sim.set_vf(self.damping.handle, offset, &[target]);
            let previous = self.written[i];
            if target != base[i] {
                self.written[i] = Some(target);
            }
            let mut back = [0.];
            let read = sim.get_vf(self.damping.handle, offset, &mut back) == 1;
            if !read || !back[0].is_finite() || (back[0] - target).abs() > 0.005 {
                if read && back[0] == now[i] {
                    self.written[i] = previous;
                }
                self.blocked = true;
                self.release(sim);
                return;
            }
            self.written[i] = (back[0] != base[i]).then_some(back[0]);
        }
    }
}
