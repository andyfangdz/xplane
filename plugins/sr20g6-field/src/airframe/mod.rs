//! Airframe corrections the aircraft file cannot express.
//!
//! Propeller installation loss: [`sr20g6_core::installation`] gives the share
//! of the simulator's propeller thrust to remove. The plugin adds the opposing
//! force to the plugin axial force once per frame, before the flight model
//! runs; it acts on every step of that frame, and X-Plane clears it for the
//! next one. A frame that is replayed, disabled or without a valid sample
//! takes the force back. A paused frame holds everything as it stands.
//!
//! At high disk loading a separate additive pitch moment estimates the
//! change in tail load as the first notch retracts. Both channels use
//! X-Plane's per-frame plugin accumulators.
//!
//! Brake authority: [`sr20g6_core::braking::Authority`] gives the brake
//! friction coefficient by ground speed. The plugin writes it while it runs
//! and puts the aircraft file's value back when it stops. Another writer
//! suspends it; like the engine corrections it comes back once the value has
//! been the aircraft's own for two seconds (`engine::conflict`).
//!
//! Stalling angle with flaps: the aircraft file gives the flapped stations
//! back part of the stalling angle X-Plane takes away, as a slat the real
//! aircraft does not have (`airframe.md`, "Flap lift"). X-Plane runs a slat
//! from the flap handle. The plugin holds it to the flaps themselves, which
//! stay put without power. When it stops, X-Plane moves the slat by itself.
//!
//! Flap lift, drag and moment: [`sr20g6_core::flaps::Flaps`] gives X-Plane's
//! flap coefficients by flap position, which the aircraft file can only give
//! as one number each. They have the same owner rules as the brake
//! coefficient. A competing writer releases the whole group.
mod damper;
#[cfg(test)]
mod tests;

use crate::{
    board::Board,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::{
    braking::{Authority, MainLoad},
    flaps::Flaps,
    installation::{Loss, wash_moment_nm},
};

/// X-Plane's aircraft axial force points aft for a positive value.
const AFT: f64 = 1.0;

/// Slat extension for a flap extension, both 0 to 1. The knee matches the 50%
/// detent of the aircraft file (`airframe.py`, `_slat1_dn`).
fn stalling_angle_share(flaps: f64) -> f64 {
    if flaps < 0.5 {
        0.7 * flaps
    } else {
        0.35 + 1.3 * (flaps - 0.5)
    }
}

/// An aircraft value the plugin holds while it runs and then hands back.
#[derive(Clone, Copy, Debug)]
pub struct Held {
    /// The value's dataref, null when missing or read-only.
    pub slot: Ref,
    /// The value as the aircraft loaded it, 0 before the first write.
    pub loaded: f32,
    /// The value the plugin last wrote; `None` while it leaves it alone.
    pub sent: Option<f32>,
}

impl Held {
    fn new(name: &'static str) -> Self {
        Self {
            slot: Ref::new(name),
            loaded: 0.0,
            sent: None,
        }
    }

    /// Whether the value is not the one the plugin left there.
    fn taken(&self, sim: &dyn Sim) -> bool {
        self.sent
            .is_some_and(|sent| (self.slot.scalar(sim) - sent).abs() > 1e-5)
    }

    /// Put the aircraft's value back, unless someone else wrote since.
    fn hand_back(&mut self, sim: &dyn Sim) {
        if self.sent.is_some() && !self.taken(sim) {
            sim.set_f(self.slot.handle, self.loaded);
        }
        self.sent = None;
    }

    fn write(&mut self, sim: &dyn Sim, value: f32) {
        let now = self.slot.scalar(sim);
        if self.sent.is_none() {
            self.loaded = now;
        }
        if (value - now).abs() > 1e-6 {
            sim.set_f(self.slot.handle, value);
        }
        self.sent = Some(self.slot.scalar(sim));
    }

    /// Whether the aircraft's own value is there again.
    pub fn restored(&self, sim: &dyn Sim) -> bool {
        self.slot.bound() && (self.slot.scalar(sim) - self.loaded).abs() <= 1e-5
    }
}

/// Airframe correction state.
#[derive(Clone, Debug)]
pub struct State {
    pub(crate) mains: damper::Mains,
    /// Fitted parameters; published for diagnostics as `tune/prop_loss*`.
    pub loss: Loss,
    /// Force applied in the last frame, N, positive opposing thrust.
    pub applied_n: f64,
    /// Propeller thrust, N, per engine.
    pub thrust: Ref,
    /// The plugin axial force, N.
    pub axial: Ref,
    /// The axial total last written and the other plugins' part of it, N.
    pub axial_sent: Option<(f32, f64)>,
    /// Ambient air density, kg/m3.
    pub rho: Ref,
    /// Additive pitch moment and last contribution, N m.
    pub pitch_moment: Ref,
    pub pitch_sent: Option<(f32, f64)>,
    pub wash_nm: f64,
    /// Effective arm at high disk loading, m.
    pub wash_arm_m: f64,
    /// Brake coefficient schedule; published as `tune/brake_*`.
    pub brakes: Authority,
    pub main_forces: Ref,
    pub main_load: MainLoad,
    pub load_factor: f64,
    /// The brake coefficient, null when missing or read-only.
    pub brake_co: Ref,
    /// The coefficient as the aircraft loaded it.
    pub brake_loaded: f32,
    /// The coefficient the plugin last wrote, or 0 while it leaves it alone.
    pub brake_sent: f32,
    /// Whether someone else changed the coefficient.
    pub brake_blocked: bool,
    /// Slat extension, which stands for the stalling angle with flaps; null
    /// when missing or read-only.
    pub slat: Ref,
    /// Flap coefficients by position; published as `tune/flap_*`.
    pub flaps: Flaps,
    /// X-Plane's flap lift scale.
    pub flap_lift: Held,
    /// X-Plane's flap moment coefficient.
    pub flap_moment: Held,
    /// X-Plane's flap drag scale.
    pub flap_drag: Held,
    /// Whether someone else changed a coefficient.
    pub flaps_blocked: bool,
}

impl Default for State {
    fn default() -> Self {
        Self {
            mains: damper::Mains::default(),
            loss: Loss::default(),
            applied_n: 0.0,
            thrust: Ref::new("sim/flightmodel/engine/POINT_thrust"),
            axial: Ref::new("sim/flightmodel/forces/faxil_plug_acf"),
            axial_sent: None,
            rho: Ref::new("sim/weather/rho"),
            pitch_moment: Ref::new("sim/flightmodel/forces/M_plug_acf"),
            pitch_sent: None,
            wash_nm: 0.0,
            wash_arm_m: 1.10,
            brakes: Authority::default(),
            main_forces: Ref::new("sim/flightmodel2/gear/tire_vertical_force_n_mtr"),
            main_load: MainLoad::default(),
            load_factor: 1.0,
            brake_co: Ref::new("sim/aircraft/overflow/acf_brake_co"),
            brake_loaded: 0.0,
            brake_sent: 0.0,
            brake_blocked: false,
            slat: Ref::new("sim/flightmodel2/controls/slat1_deploy_ratio"),
            flaps: Flaps::default(),
            flap_lift: Held::new("sim/aircraft/controls/acf_flap_cl"),
            flap_drag: Held::new("sim/aircraft/controls/acf_flap_cd"),
            flap_moment: Held::new("sim/aircraft/controls/acf_flap_cm"),
            flaps_blocked: false,
        }
    }
}

fn set_loss(rt: &mut Runtime, change: impl FnOnce(&mut Loss)) {
    let mut next = rt.airframe.loss;
    change(&mut next);
    if next.valid() {
        rt.airframe.loss = next;
    }
}

fn set_brakes(rt: &mut Runtime, change: impl FnOnce(&mut Authority)) {
    let mut next = rt.airframe.brakes;
    change(&mut next);
    if next.valid() {
        rt.airframe.brakes = next;
    }
}

fn set_flaps(rt: &mut Runtime, change: impl FnOnce(&mut Flaps)) {
    let mut next = rt.airframe.flaps;
    change(&mut next);
    if next.valid() {
        rt.airframe.flaps = next;
    }
}

/// Bind the datarefs and publish the parameters and the applied values.
/// Missing datarefs leave the simulator's own values alone.
pub fn start(rt: &mut Runtime, board: &mut Board) {
    let sim = rt.sim.clone();
    let s = &mut rt.airframe;
    s.mains.bind(&*sim);
    board.value("damper_left_ratio", |rt| rt.airframe.mains.scale(0));
    board.value("damper_right_ratio", |rt| rt.airframe.mains.scale(1));
    board.value("damper_conflict", |rt| f64::from(rt.airframe.mains.blocked));
    s.thrust.bind(&*sim);
    s.rho.bind(&*sim);
    s.main_forces.bind(&*sim);
    for slot in [
        &mut s.axial,
        &mut s.pitch_moment,
        &mut s.brake_co,
        &mut s.slat,
        &mut s.flap_lift.slot,
        &mut s.flap_drag.slot,
        &mut s.flap_moment.slot,
    ] {
        if slot.bind(&*sim) && !slot.writable(&*sim) {
            slot.unbind();
        }
    }
    board.writable(
        "tune/prop_loss",
        |rt| rt.airframe.loss.share,
        |rt, v| set_loss(rt, |l| l.share = f64::from(v)),
    );
    board.writable(
        "tune/prop_loss_fade_from",
        |rt| rt.airframe.loss.fade_from,
        |rt, v| set_loss(rt, |l| l.fade_from = f64::from(v)),
    );
    board.writable(
        "tune/prop_loss_fade_to",
        |rt| rt.airframe.loss.fade_to,
        |rt, v| set_loss(rt, |l| l.fade_to = f64::from(v)),
    );
    board.value("prop_loss_n", |rt| rt.airframe.applied_n);
    board.value("wash_nm", |rt| rt.airframe.wash_nm);
    board.writable(
        "tune/wash_arm_m",
        |rt| rt.airframe.wash_arm_m,
        |rt, v| {
            if (0.0..=1.5).contains(&v) {
                rt.airframe.wash_arm_m = f64::from(v);
            }
        },
    );
    board.writable(
        "tune/brake_hold",
        |rt| rt.airframe.brakes.hold,
        |rt, v| set_brakes(rt, |b| b.hold = f64::from(v)),
    );
    board.writable(
        "tune/brake_rolling",
        |rt| rt.airframe.brakes.rolling,
        |rt, v| set_brakes(rt, |b| b.rolling = f64::from(v)),
    );
    board.writable(
        "tune/brake_fast",
        |rt| rt.airframe.brakes.fast,
        |rt, v| set_brakes(rt, |b| b.fast = f64::from(v)),
    );
    board.value("brake_main_n", |rt| rt.airframe.main_load.newtons);
    board.value("brake_factor", |rt| rt.airframe.load_factor);
    board.value("brake_co", |rt| f64::from(rt.airframe.brake_sent));
    board.writable(
        "tune/flap_lift_half",
        |rt| rt.airframe.flaps.lift.half,
        |rt, v| set_flaps(rt, |f| f.lift.half = f64::from(v)),
    );
    board.writable(
        "tune/flap_lift_full",
        |rt| rt.airframe.flaps.lift.full,
        |rt, v| set_flaps(rt, |f| f.lift.full = f64::from(v)),
    );
    board.writable(
        "tune/flap_moment_half",
        |rt| rt.airframe.flaps.moment.half,
        |rt, v| set_flaps(rt, |f| f.moment.half = f64::from(v)),
    );
    board.writable(
        "tune/flap_moment_full",
        |rt| rt.airframe.flaps.moment.full,
        |rt, v| set_flaps(rt, |f| f.moment.full = f64::from(v)),
    );
}

/// A new airport or a (re)loaded user aircraft. If a coefficient still holds
/// the plugin's value, the aircraft file's value goes back; otherwise the
/// aircraft file was just read again and its value stands. Either way the
/// schedules start afresh, also after a suspension: a reload
/// is not another writer.
pub fn reset(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let s = &mut rt.airframe;
    s.mains.reset(&*sim);
    if s.brake_co.bound() && s.brake_sent != 0.0 && s.brake_co.scalar(&*sim) == s.brake_sent {
        sim.set_f(s.brake_co.handle, s.brake_loaded);
    }
    s.brake_sent = 0.0;
    s.brake_blocked = false;
    s.main_load = MainLoad::default();
    s.load_factor = 1.0;
    s.flap_lift.hand_back(&*sim);
    s.flap_moment.hand_back(&*sim);
    s.flap_drag.hand_back(&*sim);
    s.flaps_blocked = false;
    add_load(&*sim, &s.axial, &mut s.axial_sent, 0.0);
    add_load(&*sim, &s.pitch_moment, &mut s.pitch_sent, 0.0);
    s.applied_n = 0.0;
    s.wash_nm = 0.0;
}

/// Apply this frame's corrections, or withdraw them when `live` is false.
pub fn update(rt: &mut Runtime, live: bool, dt: f64) {
    rt.airframe.mains.update(&*rt.sim, live, dt as f32);
    propeller_loads(rt, live);
    brake_authority(rt, live);
    stalling_angle(rt, live);
    flap_coefficients(rt, live);
}

fn flap_coefficients(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let position = f64::from(rt.refs.flap.scalar(sim));
    let s = &mut rt.airframe;
    if s.flaps_blocked
        || !s.flap_lift.slot.bound()
        || !s.flap_moment.slot.bound()
        || !s.flap_drag.slot.bound()
    {
        return;
    }
    if s.flap_lift.taken(sim) || s.flap_moment.taken(sim) || s.flap_drag.taken(sim) {
        s.flap_lift.hand_back(sim);
        s.flap_moment.hand_back(sim);
        s.flap_drag.hand_back(sim);
        s.flaps_blocked = true;
        return;
    }
    let (lift, moment) = (s.flaps.lift.at(position), s.flaps.moment.at(position));
    let drag = s.flaps.drag.at(position);
    if live && lift.is_finite() && moment.is_finite() && drag.is_finite() {
        s.flap_lift.write(sim, lift as f32);
        s.flap_moment.write(sim, moment as f32);
        s.flap_drag.write(sim, drag as f32);
    } else {
        s.flap_lift.hand_back(sim);
        s.flap_moment.hand_back(sim);
        s.flap_drag.hand_back(sim);
    }
}

fn stalling_angle(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let flaps = f64::from(rt.refs.flap.scalar(&*sim));
    let slat = &rt.airframe.slat;
    if !live || !slat.bound() || !(0.0..=1.0).contains(&flaps) {
        return;
    }
    let wanted = stalling_angle_share(flaps) as f32;
    if (slat.scalar(&*sim) - wanted).abs() > 1e-4 {
        sim.set_f(slat.handle, wanted);
    }
}

fn propeller_loads(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let s = &mut rt.airframe;
    s.applied_n = 0.0;
    s.wash_nm = 0.0;
    if live && s.thrust.bound() && rt.refs.true_speed.bound() {
        let thrust = f64::from(s.thrust.first(&*sim));
        let speed = f64::from(rt.refs.true_speed.scalar(&*sim));
        if s.axial.bound() {
            s.applied_n = s.loss.force_n(thrust, speed, rt.flight.rpm);
        }
        if s.pitch_moment.bound()
            && s.rho.bound()
            && rt.refs.flap.bound()
            && rt.instruments.alpha.bound()
            && (300.0..4000.0).contains(&rt.flight.rpm)
        {
            s.wash_nm = wash_moment_nm(
                thrust - s.applied_n,
                speed,
                f64::from(s.rho.scalar(&*sim)),
                f64::from(rt.refs.flap.scalar(&*sim)),
                s.wash_arm_m,
                f64::from(rt.instruments.alpha.scalar(&*sim)),
            );
        }
    }
    add_load(&*sim, &s.axial, &mut s.axial_sent, AFT * s.applied_n);
    add_load(&*sim, &s.pitch_moment, &mut s.pitch_sent, s.wash_nm);
}

fn add_load(sim: &dyn Sim, slot: &Ref, sent: &mut Option<(f32, f64)>, load: f64) {
    if !slot.bound() {
        *sent = None;
        return;
    }
    let now = slot.scalar(sim);
    // X-Plane clears the plugin force after each flight-model step. If the
    // value is still exactly what the plugin wrote, nothing cleared it (no
    // step ran, or a host without a flight model): take the plugin's own part
    // out again instead of adding to it. Anything else belongs to others.
    let others = match *sent {
        Some((total, others)) if now == total => others,
        _ => f64::from(now),
    };
    if !others.is_finite() {
        *sent = None;
    } else if load != 0.0 {
        let total = (others + load) as f32;
        sim.set_f(slot.handle, total);
        *sent = Some((total, others));
    } else {
        if sent.is_some() && now != (others as f32) {
            sim.set_f(slot.handle, others as f32);
        }
        *sent = None;
    }
}

/// Read wheel loads once per simulated frame. A missing channel leaves the
/// base brake schedule operational. Steering by one pedal remains independent.
pub fn wheel_load(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let s = &mut rt.airframe;
    let mut forces = [0.0_f32; 2];
    if !s.main_forces.bound()
        || !rt.study.left.bound()
        || !rt.study.right.bound()
        || s.brake_blocked
        || sim.get_vf(s.main_forces.handle, 1, &mut forces) != 2
    {
        s.main_load = MainLoad::default();
        s.load_factor = 1.0;
        return;
    }
    s.main_load
        .step(dt, f64::from(forces[0]), f64::from(forces[1]));
    s.load_factor = s.main_load.factor(
        f64::from(rt.refs.groundspeed.scalar(sim)),
        f64::from(rt.study.left.scalar(sim)),
        f64::from(rt.study.right.scalar(sim)),
    );
}

fn brake_authority(rt: &mut Runtime, live: bool) {
    if !live {
        rt.airframe.main_load = MainLoad::default();
        rt.airframe.load_factor = 1.0;
    }
    let sim = rt.sim.clone();
    let s = &mut rt.airframe;
    if !s.brake_co.bound() || s.brake_blocked {
        return;
    }
    let now = s.brake_co.scalar(&*sim);
    if s.brake_sent != 0.0 && (now - s.brake_sent).abs() > 1e-5 {
        s.brake_blocked = true;
        s.brake_sent = 0.0;
        return;
    }
    let wanted = s
        .brakes
        .coefficient(f64::from(rt.refs.groundspeed.scalar(&*sim)))
        * s.load_factor;
    if !live || !wanted.is_finite() {
        if s.brake_sent != 0.0 {
            sim.set_f(s.brake_co.handle, s.brake_loaded);
        }
        s.brake_sent = 0.0;
        return;
    }
    if s.brake_sent == 0.0 {
        if !(now > 0.0 && now <= 2.0) {
            return;
        }
        s.brake_loaded = now;
    }
    let next = wanted as f32;
    if (next - now).abs() > 1e-6 {
        sim.set_f(s.brake_co.handle, next);
    }
    s.brake_sent = s.brake_co.scalar(&*sim);
    if (s.brake_sent - next).abs() > 1e-5 {
        // The simulator does not take the value: leave it alone for good.
        sim.set_f(s.brake_co.handle, s.brake_loaded);
        s.brake_sent = 0.0;
        s.brake_co.unbind();
    }
}
