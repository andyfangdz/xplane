//! Airframe corrections the aircraft file cannot express.
//!
//! Propeller installation loss: [`sr20g6_core::installation`] gives the share
//! of the simulator's propeller thrust to remove. The plugin adds the opposing
//! force to the plugin axial force once per frame, before the flight model
//! runs; it acts on every step of that frame, and X-Plane clears it for the
//! next one. A frame that is replayed, disabled or without a valid sample
//! takes the force back. A paused frame holds everything as it stands.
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
//! Flap lift and moment: [`sr20g6_core::flaps::Flaps`] gives X-Plane's two
//! flap coefficients by flap position, which the aircraft file can only give
//! as one number each. They have the same owner rules as the brake
//! coefficient, as a pair.
#[cfg(test)]
mod tests;

use crate::{
    board::Board,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::{braking::Authority, flaps::Flaps, installation::Loss};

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
    /// Brake coefficient schedule; published as `tune/brake_*`.
    pub brakes: Authority,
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
    /// Whether someone else changed either coefficient.
    pub flaps_blocked: bool,
}

impl Default for State {
    fn default() -> Self {
        Self {
            loss: Loss::default(),
            applied_n: 0.0,
            thrust: Ref::new("sim/flightmodel/engine/POINT_thrust"),
            axial: Ref::new("sim/flightmodel/forces/faxil_plug_acf"),
            axial_sent: None,
            brakes: Authority::default(),
            brake_co: Ref::new("sim/aircraft/overflow/acf_brake_co"),
            brake_loaded: 0.0,
            brake_sent: 0.0,
            brake_blocked: false,
            slat: Ref::new("sim/flightmodel2/controls/slat1_deploy_ratio"),
            flaps: Flaps::default(),
            flap_lift: Held::new("sim/aircraft/controls/acf_flap_cl"),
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
    s.thrust.bind(&*sim);
    for slot in [
        &mut s.axial,
        &mut s.brake_co,
        &mut s.slat,
        &mut s.flap_lift.slot,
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
    if s.brake_co.bound() && s.brake_sent != 0.0 && s.brake_co.scalar(&*sim) == s.brake_sent {
        sim.set_f(s.brake_co.handle, s.brake_loaded);
    }
    s.brake_sent = 0.0;
    s.brake_blocked = false;
    s.flap_lift.hand_back(&*sim);
    s.flap_moment.hand_back(&*sim);
    s.flaps_blocked = false;
    s.axial_sent = None;
    s.applied_n = 0.0;
}

/// Apply this frame's corrections, or withdraw them when `live` is false.
pub fn update(rt: &mut Runtime, live: bool) {
    thrust_loss(rt, live);
    brake_authority(rt, live);
    stalling_angle(rt, live);
    flap_coefficients(rt, live);
}

fn flap_coefficients(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let position = f64::from(rt.refs.flap.scalar(sim));
    let s = &mut rt.airframe;
    if s.flaps_blocked || !s.flap_lift.slot.bound() || !s.flap_moment.slot.bound() {
        return;
    }
    if s.flap_lift.taken(sim) || s.flap_moment.taken(sim) {
        s.flap_lift.hand_back(sim);
        s.flap_moment.hand_back(sim);
        s.flaps_blocked = true;
        return;
    }
    let (lift, moment) = (s.flaps.lift.at(position), s.flaps.moment.at(position));
    if live && lift.is_finite() && moment.is_finite() {
        s.flap_lift.write(sim, lift as f32);
        s.flap_moment.write(sim, moment as f32);
    } else {
        s.flap_lift.hand_back(sim);
        s.flap_moment.hand_back(sim);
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

fn thrust_loss(rt: &mut Runtime, live: bool) {
    let sim = rt.sim.clone();
    let s = &mut rt.airframe;
    let force = if live && s.thrust.bound() {
        let thrust = f64::from(s.thrust.first(&*sim));
        let speed = f64::from(rt.refs.true_speed.scalar(&*sim));
        s.loss.force_n(thrust, speed, rt.flight.rpm)
    } else {
        0.0
    };
    s.applied_n = 0.0;
    if !s.axial.bound() {
        s.axial_sent = None;
        return;
    }
    let now = s.axial.scalar(&*sim);
    // X-Plane clears the plugin force after each flight-model step. If the
    // value is still exactly what the plugin wrote, nothing cleared it (no
    // step ran, or a host without a flight model): take the plugin's own part
    // out again instead of adding to it. Anything else belongs to others.
    let others = match s.axial_sent {
        Some((total, others)) if now == total => others,
        _ => f64::from(now),
    };
    let others = if others.is_finite() { others } else { 0.0 };
    if force > 0.0 {
        let total = (others + AFT * force) as f32;
        sim.set_f(s.axial.handle, total);
        s.axial_sent = Some((total, others));
        s.applied_n = force;
    } else {
        if s.axial_sent.is_some() && now.is_finite() && now != (others as f32) {
            sim.set_f(s.axial.handle, others as f32);
        }
        s.axial_sent = None;
    }
}

fn brake_authority(rt: &mut Runtime, live: bool) {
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
        .coefficient(f64::from(rt.refs.groundspeed.scalar(&*sim)));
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
