//! Other software writing what the plugin drives. Each correction stands
//! down on its own when another writer takes its value, the rest of the
//! model keeps running, the conflict is published as a bit in
//! `sr20g6/field/conflict` and logged, and the correction comes back by
//! itself once the value has been the aircraft's own again for two seconds,
//! or when an aircraft loads.
use crate::{flight::RATED, runtime::Runtime};
use sr20g6_core::clock::Quiet;

/// The throttle and propeller overrides: the governor and linkage.
pub const OVERRIDES: u32 = 1;
/// The power limit: the engine deck, condition derate and start gate.
pub const POWER_LIMIT: u32 = 2;
/// The fuel map: enrichment and the deck's fuel flow.
pub const FUEL_MAP: u32 = 4;
/// Windmilling friction.
pub const WINDMILL: u32 = 8;
/// Wing efficiency.
pub const WING: u32 = 16;
/// The manifold-pressure reference: the warm-day correction.
pub const INTAKE: u32 = 32;
/// The brake coefficient: the hold and rolling schedule.
pub const BRAKES: u32 = 64;
/// The flap coefficients: lift and moment by flap position.
pub const FLAPS: u32 = 128;

const NAMES: [(u32, &str); 8] = [
    (OVERRIDES, "throttle and propeller overrides; Governor"),
    (
        POWER_LIMIT,
        "power limit; Engine deck, derate and start gate",
    ),
    (FUEL_MAP, "fuel map; Enrichment"),
    (WINDMILL, "engine friction; Windmill drag"),
    (WING, "wing efficiency; Induced drag calibration"),
    (INTAKE, "manifold-pressure reference; Warm-day correction"),
    (BRAKES, "brake coefficient; Brake schedule"),
    (FLAPS, "flap coefficients; Flap lift and moment schedule"),
];

/// Conflicts seen and the quiet periods that end them.
#[derive(Clone, Debug, Default)]
pub struct Conflicts {
    /// Bits of the corrections standing down, published as `conflict`.
    pub mask: u32,
    /// The overrides were occupied, lost or could not be acquired.
    pub overrides: bool,
    /// Time since the first linkage step after a load, in simulated seconds.
    pub startup_s: f64,
    /// Initial lever position. Returning to idle cannot reopen the retry.
    pub startup_lever: Option<f64>,
    /// A reset, another writer or leaving the parked state ends the one retry.
    pub startup_closed: bool,
    /// Quiet period of each latched correction, by bit order.
    pub quiet: [Quiet; 8],
}

fn slot(bit: u32) -> usize {
    bit.trailing_zeros() as usize
}

/// The mask from the latches each correction keeps.
pub fn current(rt: &Runtime) -> u32 {
    let e = &rt.engine;
    let mut mask = 0;
    for (bit, latched) in [
        (OVERRIDES, e.conflicts.overrides),
        (POWER_LIMIT, e.conflict),
        (FUEL_MAP, e.fuel_map.blocked),
        (WINDMILL, e.windmill.conflict_seen),
        (WING, e.wing.blocked),
        (INTAKE, e.intake_air.blocked),
        (BRAKES, rt.airframe.brake_blocked),
        (FLAPS, rt.airframe.flaps_blocked),
    ] {
        if latched {
            mask |= bit;
        }
    }
    mask
}

/// Publish the mask and log each change.
pub fn publish(rt: &mut Runtime) {
    let mask = current(rt);
    let before = rt.engine.conflicts.mask;
    if mask != before {
        for (bit, name) in NAMES {
            let (what, effect) = name.split_once("; ").unwrap_or((name, ""));
            if mask & bit != 0 && before & bit == 0 {
                if bit == OVERRIDES {
                    rt.sim.log("[SR20 G6] Lost or unavailable throttle and propeller overrides. Governor suspended.\n");
                    continue;
                }
                rt.sim.log(&format!(
                    "[SR20 G6] Another writer holds the {what}. {effect} suspended.\n"
                ));
            } else if mask & bit == 0 && before & bit != 0 {
                rt.sim.log(&format!(
                    "[SR20 G6] The other writer let go of the {what}. {effect} resumed.\n"
                ));
            }
        }
        rt.engine.conflicts.mask = mask;
    }
}

/// Clear each latch whose value has been the aircraft's own for two
/// seconds. The overrides recover in the linkage itself.
pub fn recover(rt: &mut Runtime, dt: f64) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let e = &rt.engine;
    let limit = f64::from(rt.refs.rated.scalar(sim));
    let power_back = e.conflict && (limit - RATED).abs() <= 200.0;
    let fuel_back = e.fuel_map.blocked && {
        let points = super::adjust::fuel_points(rt);
        points.iter().enumerate().all(|(n, p)| {
            let v = p.scalar(sim);
            p.writable(sim)
                && v > 0.0
                && v < 1.0e-6_f32
                && (!e.fuel_map.owned_once || v == e.fuel_map.base[n])
        })
    };
    let mill_back = e.windmill.conflict_seen
        && e.windmill.friction.bound()
        && (e.windmill.friction.scalar(sim) - e.windmill.original).abs() < 0.0001_f32;
    let wing_back = e.wing.blocked && e.wing.efficiency.bound() && {
        let mut now = [0.0_f32; super::WING_PANELS];
        sim.get_vf(e.wing.efficiency.handle, super::WING_FIRST, &mut now)
            == super::WING_PANELS as i32
            && if e.wing.loaded.iter().all(|&v| v > 0.0) {
                now.iter()
                    .zip(&e.wing.loaded)
                    .all(|(a, b)| (a - b).abs() <= 1e-5_f32)
            } else {
                now.iter().all(|&v| v > 0.90_f32 && v < 1.0_f32)
            }
    };
    let intake_back = e.intake_air.blocked && e.intake_air.reference.bound() && {
        let now = e.intake_air.reference.scalar(sim);
        if e.intake_air.loaded > 0.0 {
            now == e.intake_air.loaded
        } else {
            now > 27.0_f32 && now < 31.0_f32
        }
    };
    let brakes = &rt.airframe;
    let brakes_back = brakes.brake_blocked
        && brakes.brake_co.bound()
        && brakes.brake_loaded > 0.0
        && (brakes.brake_co.scalar(sim) - brakes.brake_loaded).abs() <= 1e-5_f32;
    let flaps_back = brakes.flaps_blocked
        && brakes.flap_lift.restored(sim)
        && brakes.flap_moment.restored(sim)
        && brakes.flap_drag.restored(sim);
    let engine = &mut rt.engine;
    let quiet = &mut engine.conflicts.quiet;
    if quiet[slot(POWER_LIMIT)].settled(power_back, dt) {
        engine.conflict = false;
        quiet[slot(POWER_LIMIT)] = Quiet::default();
    }
    if quiet[slot(FUEL_MAP)].settled(fuel_back, dt) {
        engine.fuel_map.blocked = false;
        engine.fuel_map.owned = false;
        quiet[slot(FUEL_MAP)] = Quiet::default();
    }
    if quiet[slot(WINDMILL)].settled(mill_back, dt) {
        engine.windmill.conflict_seen = false;
        quiet[slot(WINDMILL)] = Quiet::default();
    }
    if quiet[slot(WING)].settled(wing_back, dt) {
        engine.wing.blocked = false;
        quiet[slot(WING)] = Quiet::default();
    }
    if quiet[slot(INTAKE)].settled(intake_back, dt) {
        engine.intake_air.blocked = false;
        quiet[slot(INTAKE)] = Quiet::default();
    }
    if quiet[slot(BRAKES)].settled(brakes_back, dt) {
        rt.airframe.brake_blocked = false;
        quiet[slot(BRAKES)] = Quiet::default();
    }
    if quiet[slot(FLAPS)].settled(flaps_back, dt) {
        rt.airframe.flaps_blocked = false;
        quiet[slot(FLAPS)] = Quiet::default();
    }
}

/// Forget every latch: a new aircraft or a plugin enable gets a new try.
pub fn rearm(rt: &mut Runtime) {
    let e = &mut rt.engine;
    e.windmill.conflict_seen = false;
    e.wing.blocked = false;
    e.intake_air.blocked = false;
    e.conflict = false;
    e.fuel_map.blocked = false;
    e.conflicts.overrides = false;
    e.conflicts.startup_s = 0.;
    e.conflicts.startup_lever = None;
    e.conflicts.startup_closed = false;
    e.conflicts.quiet = Default::default();
    rt.instruments.warned_conflict = false;
    crate::instruments::rearm_director(rt);
    rt.airframe.brake_blocked = false;
    rt.airframe.flaps_blocked = false;
}
