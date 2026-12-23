//! The MD302 standby attitude module in the simulator.
//!
//! The model in `sr20g6_core::md302` decides what the module shows. This
//! module feeds it the module's own power (STDBY ATTD A or B through the
//! electrical network), its own airspeed and the ground state, and holds the
//! simulator's standby attitude, altimeter and airspeed failures while it
//! shows nothing. The optional heading and automatic barometer sync depend
//! on the Garmin installation. Attitude and pressure indications do not.
mod glass;
pub mod knob;
pub mod screen;
use crate::{
    board::Board,
    commands::{Action, Commands},
    electrics::Slave,
    flight::num,
    runtime::Runtime,
    sim::{Ref, Sim},
};
use sr20g6_core::md302::{self, Md302, Mode};

/// The module's commands, by position in [`Action::Standby`].
pub const COMMANDS: [(&str, &str); 6] = [
    (
        "standby_fail",
        "SR20 fail or restore the MD302 standby module",
    ),
    (
        "standby_keep_on",
        "SR20 MD302 shutdown prompt: keep running on its battery",
    ),
    (
        "standby_power_off",
        "SR20 MD302: switch off while on its battery",
    ),
    ("standby_right", "SR20 MD302: one clockwise detent"),
    ("standby_left", "SR20 MD302: one anticlockwise detent"),
    ("standby_push", "SR20 MD302: push, hold for options"),
];

/// The standby module and the simulator items that follow it.
#[derive(Clone, Debug)]
pub struct State {
    /// The module.
    pub model: Md302,
    /// Whether the datarefs were found.
    pub bound: bool,
    /// Standby attitude, altimeter and airspeed failures.
    pub faults: [Slave; 3],
    /// The module's own indicated airspeed.
    pub airspeed: Ref,
    /// Controls and the independently powered screen.
    pub knob: knob::Knob,
    pub glass: glass::Glass,
}

impl Default for State {
    fn default() -> Self {
        Self {
            model: Md302::default(),
            bound: false,
            knob: knob::Knob::default(),
            glass: glass::Glass::default(),
            faults: [
                Slave::new("sim/operation/failures/rel_ss_ahz"),
                Slave::new("sim/operation/failures/rel_ss_alt"),
                Slave::new("sim/operation/failures/rel_ss_asi"),
            ],
            airspeed: Ref::new("sim/cockpit2/gauges/indicators/airspeed_kts_stby"),
        }
    }
}

/// Hand the failure flags back for a pause, replay or a rejected frame. The
/// module keeps its state.
pub fn release(rt: &mut Runtime, same_aircraft: bool) {
    rt.standby.knob.release();
    rt.standby.glass.clear();
    let sim = rt.sim.clone();
    for s in &mut rt.standby.faults {
        s.drop(&*sim, same_aircraft);
    }
}

/// Forget this flight: a charged, switched-off module.
pub fn clear(rt: &mut Runtime, same_aircraft: bool) {
    release(rt, same_aircraft);
    for s in &mut rt.standby.faults {
        s.held = false;
    }
    let capacity = rt.standby.model.capacity_min;
    rt.standby.knob = knob::Knob::default();
    rt.standby.model = Md302 {
        capacity_min: capacity,
        ..Md302::default()
    };
    rt.electrics.standby_min = rt.standby.model.minutes();
}

/// One frame, after the electrical network has been solved.
pub fn step(rt: &mut Runtime, dt: f64) {
    if !rt.standby.bound {
        return;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    let inputs = md302::Inputs {
        powered: rt.electrics.ready != 0.0 && rt.electrics.model.standby,
        on_ground: rt.refs.on_ground.integer(sim) != 0,
        airspeed_kt: f64::from(rt.standby.airspeed.scalar(sim)),
    };
    let s = &mut rt.standby;
    s.model.step(dt, &inputs);
    s.knob.tick(&s.model, dt);
    let dark = !s.model.showing();
    for f in &mut s.faults {
        f.drive(sim, dark);
    }
    s.glass
        .update(sim, !dark && sim.get_i(s.faults[1].handle) != 6, dt as f32);
    rt.electrics.standby_min = rt.standby.model.minutes();
}

/// Carry out one of the module's commands.
pub fn handle(rt: &mut Runtime, index: usize) {
    if !crate::electrics::usable(rt) {
        return;
    }
    let m = &mut rt.standby.model;
    match index {
        0 => m.failed = !m.failed,
        1 => m.stay_on(),
        2 => m.power_off(),
        3..=5 => knob::input(rt, index),
        _ => {}
    }
}

/// Text for the systems window.
pub fn describe(rt: &Runtime) -> String {
    let m = &rt.standby.model;
    let what = if m.failed && m.mode != Mode::Off {
        "FAILED, RED X"
    } else {
        match m.mode {
            Mode::Off => "OFF",
            Mode::Starting => "SELF TEST",
            Mode::Aircraft => "AIRCRAFT POWER",
            Mode::Battery => "ON ITS BATTERY",
            Mode::Countdown => "SHUTTING DOWN",
        }
    };
    let low = if m.low_battery() { ", LOW" } else { "" };
    format!("{what}  {:.0} min{low}", m.minutes())
}

/// Bind datarefs and list the published values and commands.
pub fn start(rt: &mut Runtime, board: &mut Board, commands: &mut Commands) {
    let sim = rt.sim.clone();
    let sim: &dyn Sim = &*sim;
    let s = &mut rt.standby;
    let mut ok = s.airspeed.bind(sim);
    for f in &mut s.faults {
        f.handle = sim.find(f.path);
        ok &= !f.handle.is_null();
    }
    if !ok {
        sim.log("[SR20 G6] Standby module datarefs incomplete.\n");
        return;
    }
    for (i, (key, description)) in COMMANDS.iter().enumerate() {
        commands.add(key, description, Action::Standby(i), false);
    }
    s.glass.bind(sim);
    glass::publish(board);
    board.value("standby_mode", |rt| f64::from(rt.standby.model.mode as i32));
    board.value("standby_showing", |rt| num(rt.standby.model.showing()));
    board.value("standby_failed", |rt| num(rt.standby.model.failed));
    board.value("standby_on_battery", |rt| {
        num(rt.standby.model.on_battery())
    });
    board.value("standby_charge_pct", |rt| 100.0 * rt.standby.model.charge);
    board.value("standby_low_battery", |rt| {
        num(rt.standby.model.low_battery())
    });
    board.value("standby_countdown_s", |rt| rt.standby.model.countdown_s);
    // A test input: a shorter battery for a simulator card. Values outside
    // one minute to ten hours are ignored.
    board.writable(
        "standby_capacity_min",
        |rt| rt.standby.model.capacity_min,
        |rt, value| {
            let value = f64::from(value);
            if (1.0..=600.0).contains(&value) {
                let m = &mut rt.standby.model;
                let left = m.minutes();
                m.capacity_min = value;
                m.charge = (left / value).clamp(0.0, 1.0);
            }
        },
    );
    rt.standby.bound = true;
}

#[cfg(test)]
mod tests;
