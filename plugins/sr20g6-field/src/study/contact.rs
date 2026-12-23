//! Read-only trace of the short interval around a departure. Defer logging
//! until after rotation so log I/O cannot cause a long integration step.
use crate::sim::{Ref, Sim};
use std::collections::VecDeque;

#[derive(Clone, Debug)]
struct Frame {
    t: f64,
    dt: f64,
    wheels: [i32; 3],
    reaction: f32,
    vy: f32,
    force: [f32; 3],
    deflection: [f32; 3],
    rate: [f32; 3],
}

#[derive(Clone, Debug)]
pub(super) struct Trace {
    force: Ref,
    deflection: Ref,
    rate: Ref,
    vy: Ref,
    frames: VecDeque<Frame>,
    elapsed: Option<f64>,
}

impl Default for Trace {
    fn default() -> Self {
        Self {
            force: Ref::new("sim/flightmodel2/gear/tire_vertical_force_n_mtr"),
            deflection: Ref::new("sim/flightmodel2/gear/tire_vertical_deflection_mtr"),
            rate: Ref::new("sim/flightmodel2/gear/total_deflection_rate"),
            vy: Ref::new("sim/flightmodel/position/local_vy"),
            frames: VecDeque::new(),
            elapsed: None,
        }
    }
}

impl Trace {
    pub fn bind(&mut self, sim: &dyn Sim) {
        for r in [
            &mut self.force,
            &mut self.deflection,
            &mut self.rate,
            &mut self.vy,
        ] {
            r.bind(sim);
        }
    }

    pub fn reset(&mut self) {
        self.frames.clear();
        self.elapsed = None;
    }

    pub fn sample(&mut self, sim: &dyn Sim, dt: f64, wheels: [i32; 3], speed: f32, gear: Ref) {
        let airborne = wheels == [0; 3];
        if self.elapsed.is_none() {
            if speed < 20.0 || !speed.is_finite() {
                self.reset();
                return;
            }
            if airborne {
                if self.frames.is_empty() {
                    return;
                }
                self.elapsed = Some(0.);
            } else if self.frames.len() >= 6 {
                self.frames.pop_front();
            }
        } else if let Some(t) = &mut self.elapsed {
            *t += dt;
        }
        let read = |r: Ref| {
            let mut data = [0.; 3];
            if r.bound() && sim.get_vf(r.handle, 0, &mut data) == 3 {
                data
            } else {
                [f32::NAN; 3]
            }
        };
        let scalar = |r: Ref| if r.bound() { r.scalar(sim) } else { f32::NAN };
        self.frames.push_back(Frame {
            t: self.elapsed.unwrap_or(-1.),
            dt,
            wheels,
            reaction: scalar(gear),
            vy: scalar(self.vy),
            force: read(self.force),
            deflection: read(self.deflection),
            rate: read(self.rate),
        });
        if self.elapsed.is_some_and(|t| t >= 0.5) || self.frames.len() >= 160 {
            let mut before = 0.;
            for f in self.frames.iter_mut().rev() {
                if f.t < 0. {
                    f.t = before;
                }
                before = f.t - f.dt;
            }
            sim.log(&format!(
                "[SR20 wheels] departure frames={} order=nose,left,right\n",
                self.frames.len()
            ));
            for f in &self.frames {
                sim.log(&format!(
                    "[SR20 wheels] t={:.6} dt={:.6} ground={:?} gear_N={:.3} vy_mps={:.5} load_N={:.3?} def_m={:.6?} rate_mps={:.5?}\n",
                    f.t, f.dt, f.wheels, f.reaction, f.vy, f.force, f.deflection, f.rate
                ));
            }
            self.reset();
        }
    }
}
