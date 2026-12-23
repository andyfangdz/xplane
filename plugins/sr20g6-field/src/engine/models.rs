//! The plugin side of the engine models in `sr20g6-core` that run beside the
//! condition model: oil delivery, induction ice and alternate air, the start
//! gate, magnetos and plugs, and tank feed. Each reads what it needs here
//! and hands back a power loss and roughness that [`combine`] adds to the
//! condition model's before the power limit is written.
use super::on;
use crate::{runtime::Runtime, sim::Ref};
use sr20g6_core::{
    clock::SimClock,
    eis::{arrival, climb, exhaust, ground},
    fuel_feed::{FeedSample, FuelFeed},
    ignition::{self, Faults, IgnitionEffects, Temperatures},
    induction::{Induction, InductionSample, RESTRICTED},
    num::{clamp, max},
    oil::{OilSample, OilSystem, cold_pressure},
    start::{GateSample, StartGate},
};

/// The models' state through one flight, and the faults a trainer selects.
#[derive(Clone, Debug)]
pub struct Models {
    /// Oil delivery, gallery pressure, oil temperature rise and damage.
    pub oil: OilSystem,
    /// Oil pressure as the simulator's engine makes it while the pump works,
    /// held when the pump fails so the decay starts from it, psi.
    pub oil_base_psi: f64,
    /// The pressure the engine makes, psi. Zero with the engine stopped.
    pub oil_psi: f64,
    /// Oil pressure indication from the simulator's gauge, scaled by the
    /// oil model, set by the indication system.
    pub oil_factor: f64,
    /// Filter ice and the alternate air door.
    pub induction: Induction,
    /// The alternate air door is open.
    pub alternate: bool,
    /// The aircraft's alternate air control, looked up when first needed.
    pub air_knob: Ref,
    /// Seconds until the next lookup of the alternate air control.
    pub knob_retry_s: f64,
    /// The start in progress.
    pub gate: StartGate,
    /// Peak permitted fraction of normal power while the gate held
    /// this attempt to weak firing. Sample on the flight loop so that
    /// separate queries cannot combine two different ignition states.
    pub weak_peak: f64,
    /// Seconds of observed weak firing on the current or last attempt.
    pub weak_s: f64,
    /// Seconds left in which a start is the simulator's automatic one.
    pub automatic_s: f64,
    /// Magneto and plug state on the key's present position.
    pub ignition: IgnitionEffects,
    /// Exhaust and head temperature offsets from the plugs.
    pub plugs: Temperatures,
    /// Cruise-only EGT response on the Field displays.
    pub cruise_egt: exhaust::Display,
    /// Heat retained across the cruise boundary and into the ground roll.
    pub arrival_egt: arrival::Display,
    pub arrival_cht: arrival::Cooling,
    /// Thermal history of each ground EGT indication.
    pub ground_egt: ground::Thermal,
    pub ground_cht: ground::HeadLag,
    pub takeoff_probes: ground::Takeoff,
    /// Transient heat following a witnessed takeoff roll.
    pub departure: climb::Departure,
    /// Feed from the selected tank.
    pub feed: FuelFeed,
    /// Power lost to the feed this step.
    pub feed_loss: f64,
    /// Selected magneto and plug faults.
    pub faults: Faults,
    /// Selected oil leak, qt per hour.
    pub leak_qt_h: f64,
    /// Selected induction blockage, 0..1.
    pub induction_fault: f64,
    /// The simulator's time ratio.
    pub speed: Ref,
    /// The simulator's running clock, and its last reading.
    pub running_time: Ref,
    pub clock: SimClock,
    /// Airframe ice ratio.
    pub frame_ice: Ref,
    /// The simulator's engine failure. Its seizure failure only cuts the
    /// power and leaves the engine marked as running.
    pub stop: Ref,
    /// Whether the plugin set the failure.
    pub stop_written: bool,
    /// Seconds left of the stop after a weak start lost its starter.
    pub stop_s: f64,
    /// The simulator's own lubrication ratio, null when it cannot be written.
    pub lubrication: Ref,
    /// The fuel tank selector.
    pub selector: Ref,
    /// The electric boost pump.
    pub boost: Ref,
    /// The totalizer's starting value belongs to the pilot: the engine has
    /// run or a figure was entered (eis/logic `sync_totalizer`).
    pub totalizer_set: bool,
}

impl Default for Models {
    fn default() -> Self {
        Self {
            oil: OilSystem::default(),
            oil_base_psi: 0.0,
            oil_psi: 0.0,
            oil_factor: 0.0,
            induction: Induction::default(),
            alternate: false,
            air_knob: Ref::new("laminar/sr22/alt_air_pull"),
            knob_retry_s: 0.0,
            gate: StartGate::default(),
            weak_peak: 0.,
            weak_s: 0.,
            automatic_s: 0.0,
            ignition: IgnitionEffects::default(),
            plugs: Temperatures::default(),
            cruise_egt: exhaust::Display::default(),
            arrival_egt: arrival::Display::default(),
            arrival_cht: arrival::Cooling::default(),
            ground_egt: ground::Thermal::default(),
            ground_cht: ground::HeadLag::default(),
            takeoff_probes: ground::Takeoff::default(),
            departure: climb::Departure::default(),
            feed: FuelFeed::default(),
            feed_loss: 0.0,
            faults: Faults::default(),
            leak_qt_h: 0.0,
            induction_fault: 0.0,
            speed: Ref::new("sim/time/sim_speed_actual"),
            running_time: Ref::new("sim/time/total_running_time_sec"),
            clock: SimClock::default(),
            frame_ice: Ref::new("sim/flightmodel/failures/frm_ice"),
            stop: Ref::new("sim/operation/failures/rel_engfai0"),
            stop_written: false,
            stop_s: 0.0,
            lubrication: Ref::new("sim/flightmodel/engine/ENGN_oil_lube_rat"),
            selector: Ref::new("sim/cockpit2/fuel/fuel_tank_selector"),
            boost: Ref::new("sim/cockpit2/engine/actuators/fuel_pump_on"),
            totalizer_set: false,
        }
    }
}

impl Models {
    /// Forget the flight; keep the selected faults and the bound datarefs.
    pub fn reset(&mut self) {
        let keep = self.clone();
        *self = Self {
            faults: keep.faults,
            leak_qt_h: keep.leak_qt_h,
            induction_fault: keep.induction_fault,
            speed: keep.speed,
            running_time: keep.running_time,
            frame_ice: keep.frame_ice,
            stop: keep.stop,
            lubrication: keep.lubrication,
            selector: keep.selector,
            boost: keep.boost,
            air_knob: keep.air_knob,
            ..Self::default()
        };
    }
}

/// Bind the optional datarefs at plugin start.
pub fn bind(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let m = &mut rt.engine.models;
    for slot in [
        &mut m.speed,
        &mut m.running_time,
        &mut m.frame_ice,
        &mut m.selector,
        &mut m.boost,
    ] {
        slot.bind(&*sim);
    }
    for slot in [&mut m.stop, &mut m.lubrication] {
        if slot.bind(&*sim) && !slot.writable(&*sim) {
            slot.unbind();
        }
    }
}

/// The simulator's time ratio, 1 when it cannot be read.
pub fn time_ratio(rt: &Runtime) -> f64 {
    let speed = &rt.engine.models.speed;
    if speed.bound() {
        f64::from(speed.scalar(&*rt.sim))
    } else {
        1.0
    }
}

/// Simulated seconds since the last frame from the simulator's running
/// clock, or `None` when it cannot be read or restarted (the caller falls
/// back to the frame period times the time ratio).
pub fn clock_step(rt: &mut Runtime) -> Option<f64> {
    let m = &mut rt.engine.models;
    if !m.running_time.bound() {
        return None;
    }
    m.clock.step(f64::from(m.running_time.scalar(&*rt.sim)))
}

/// After the sample, before the linkage: indications the models change and
/// the induction opening the linkage applies.
pub fn before(rt: &mut Runtime, dt: f64, first: bool) -> exhaust::Cruise {
    let sim = rt.sim.clone();
    let sim = &*sim;
    // The key is an array dataref: a scalar read returns 0 in the simulator.
    let mut key = [0_i32];
    let key = if sim.get_vi(rt.refs.key_position.handle, 0, &mut key) == 1 {
        key[0]
    } else {
        0
    };
    let ice = if rt.engine.models.frame_ice.bound() {
        f64::from(rt.engine.models.frame_ice.scalar(sim))
    } else {
        0.0
    };
    let m = &mut rt.engine.models;
    if !m.air_knob.bound() {
        m.knob_retry_s -= dt;
        if m.knob_retry_s <= 0.0 {
            m.knob_retry_s = 2.0;
            m.air_knob.bind(sim);
        }
    }
    m.alternate = m.air_knob.bound() && m.air_knob.scalar(sim) >= 0.5;
    let flight = &mut rt.flight;
    let running = on(flight.running);
    // An engine found running (a flight loaded in the air) has full pressure.
    if first && running {
        m.oil.gallery = 1.0;
    }
    let fault = max(
        if on(flight.restricted) {
            RESTRICTED
        } else {
            0.0
        },
        m.induction_fault,
    );
    m.induction.step(
        &InductionSample {
            airframe_ice: ice,
            oat_c: flight.oat,
            alternate: m.alternate,
            fault,
        },
        dt,
    );
    flight.bypassed = crate::flight::num(m.induction.blockage > 0.0 && m.alternate);
    m.ignition = if running {
        ignition::effects(key, &m.faults)
    } else {
        IgnitionEffects::default()
    };
    // The custom displays and ASSIST share the same temperatures. Keep
    // the native engine datarefs unchanged. Apply all ignition offsets
    // downstream of this estimate, including during fault transitions.
    let cruise = exhaust::Cruise {
        running,
        healthy: !first
            && key == ignition::key::BOTH
            && flight.loss <= 0.001
            && m.ignition.power_loss == 0.0
            && m.feed_loss == 0.0
            && m.induction.blockage == 0.0,
        rpm: flight.rpm,
        shaft_pct: flight.power_pct,
        map: flight.map_inhg,
        gph: flight.gph,
        pa_ft: flight.pa,
        oat_c: flight.oat,
        ias: flight.ias,
        fpm: flight.fpm,
        flaps_pct: flight.flaps,
        oil_f: flight.oil_f,
    };
    m.plugs.step(key, &m.faults, running, dt);
    flight.oil_f += m.oil.temp_rise_f;
    cruise
}

/// Use the start gate's decision on this frame. A weak pulse should not
/// spend the stored heat or reset the time since the last real cutoff.
pub fn indications(rt: &mut Runtime, cruise: &exhaust::Cruise, dt: f64) {
    let sim = &*rt.sim;
    let m = &mut rt.engine.models;
    let flight = &mut rt.flight;
    let running = on(flight.running);
    let weak = m.gate.held(running).is_some();
    let floor = sr20g6_core::start::NO_FIRE;
    let mut ground = ground::Ground {
        on_ground: rt.refs.on_ground.integer(sim) != 0,
        speed_ms: f64::from(rt.refs.groundspeed.scalar(sim)),
        running: running && !weak,
        lever: flight.lever,
        oat_c: flight.oat,
        weak_fire: if weak {
            (m.gate.factor - floor) / (1. - floor)
        } else {
            0.
        },
        rpm: flight.rpm,
        mixture: flight.mixture,
        heads: flight.cht_f,
    };
    flight.cht_f = m.ground_cht.indicate(&ground, flight.map_inhg, dt);
    ground.heads = flight.cht_f;
    flight.cht_f = m.arrival_cht.indicate(cruise, &ground, flight.lever, dt);
    ground.heads = flight.cht_f;
    let raw = flight.egt_f;
    let airborne = m.cruise_egt.indicate(cruise, raw, dt);
    let ordinary = m.ground_egt.update(&ground, airborne, dt);
    let (ordinary, heads) = m
        .takeoff_probes
        .indicate(&ground, cruise.healthy, raw, ordinary, dt);
    ground.heads = heads;
    let approach = m
        .arrival_egt
        .indicate(cruise, &ground, flight.lever, raw, ordinary, dt);
    (flight.egt_f, flight.cht_f) = m.departure.indicate(cruise, &ground, raw, approach, dt);
    for n in 0..4 {
        flight.egt_f[n] += m.plugs.egt_f[n];
        flight.cht_f[n] += m.plugs.cht_f[n];
    }
}

/// The simulator's commands that start the engine for the pilot.
pub const AUTOMATIC: [&str; 2] = ["sim/operation/auto_start", "sim/operation/quick_start"];

/// One of [`AUTOMATIC`] was given. The simulator cranks without the handbook
/// prime, so for the next minute a start is not held to it.
pub fn automatic_start(rt: &mut Runtime) {
    rt.engine.models.automatic_s = 60.0;
}

/// Before the start model advances: the start gate sees the prime the start
/// model held while the engine was stopped.
pub fn gate(rt: &mut Runtime, dt: f64) -> f64 {
    let sample = gate_sample(rt);
    let m = &mut rt.engine.models;
    if m.automatic_s > 0.0 {
        m.automatic_s -= dt;
        if sample.running {
            m.gate.open();
            if sample.rpm > 500.0 {
                m.automatic_s = 0.0;
            }
        }
    }
    if sample.cranking && !rt.flight.engine_transients.was_cranking {
        m.weak_peak = 0.;
        m.weak_s = 0.;
    }
    let factor = m.gate.step(&sample, dt);
    if m.gate.held(sample.running).is_some() && dt > 0. && dt <= 1. {
        m.weak_peak = m.weak_peak.max(factor);
        m.weak_s += dt;
    }
    if m.gate.dies(&sample) {
        m.stop_s = 3.0;
    } else if sample.cranking || sample.rpm < 60.0 {
        m.stop_s = 0.0;
    } else {
        m.stop_s = max(m.stop_s - dt, 0.0);
    }
    factor
}

fn gate_sample(rt: &Runtime) -> GateSample {
    let flight = &rt.flight;
    GateSample {
        running: on(flight.running),
        cranking: flight.cranking,
        rpm: flight.rpm,
        prime_s: flight.engine_transients.prime_s,
        oil_f: flight.oil_f,
        mixture: flight.mixture,
        lever: flight.lever,
        gph: flight.gph,
    }
}

/// The intake fuel to give the simulator during a start. A cleared engine
/// can fire on the crank although the simulator's intake has run dry
/// (`StartGate::clearing_charge`), and one that fires weakly has none left
/// once the starter lets go (`StartGate::dies`).
pub fn start_fuel(rt: &mut Runtime) -> Option<f32> {
    let sample = gate_sample(rt);
    let gate = &mut rt.engine.models.gate;
    if gate.dies(&sample) {
        return Some(0.0);
    }
    let fuel = gate.clearing_charge(&sample)?;
    ((0.0..0.05).contains(&rt.flight.intake_fuel) && rt.refs.on_ground.integer(&*rt.sim) == 1)
        .then_some(fuel as f32)
}

/// The selected tank's contents, NaN with no tank selected.
fn selected_gal(rt: &Runtime) -> f64 {
    let m = &rt.engine.models;
    let f = &rt.flight;
    if !m.selector.bound() {
        // Without a selector the fuller tank is assumed to feed.
        return max(f.fuel_gal[0], f.fuel_gal[1]);
    }
    match m.selector.integer(&*rt.sim) {
        1 => f.fuel_gal[0],
        3 => f.fuel_gal[1],
        4 => f.fuel_gal[0] + f.fuel_gal[1],
        // OFF or a position this aircraft lacks: the simulator's own fuel
        // system decides, the model adds nothing.
        _ => max(f.fuel_gal[0], f.fuel_gal[1]),
    }
}

/// After the condition model: oil, feed and the start gate's losses join
/// the condition model's effects, and an engine that must stop is stopped.
pub fn after(rt: &mut Runtime, dt: f64, pump_failed: bool, gate_factor: f64) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let gal = selected_gal(rt);
    let boost = {
        let mut on = [0_i32];
        rt.engine.models.boost.bound()
            && sim.get_vi(rt.engine.models.boost.handle, 0, &mut on) == 1
            && on[0] != 0
    };
    let m = &mut rt.engine.models;
    let flight = &mut rt.flight;
    let running = on(flight.running);
    // After a pump failure the simulator lets its lubrication ratio fall to
    // zero in five minutes and the engine's power with it. The oil model
    // decides that here, over a longer time, so the ratio is kept at one.
    if pump_failed && running && m.lubrication.bound() && m.lubrication.first(sim) < 1.0 {
        sim.set_vf(m.lubrication.handle, 0, &[1.0]);
    }
    let oil = m.oil.step(
        &OilSample {
            running,
            rpm: flight.rpm,
            power_pct: flight.power_pct,
            oil_f: flight.oil_f,
            pump_failed,
            starvation: flight.effects.starvation,
        },
        dt,
    );
    if !pump_failed {
        m.oil_base_psi = flight.oil_pressure;
    }
    let supply = flight.effects.oil_supply;
    let psi = cold_pressure(m.oil_base_psi, flight.rpm, flight.oil_f);
    m.oil_psi = m.oil.pressure(psi, supply);
    m.oil_factor = supply * m.oil.gallery;
    m.feed_loss = m.feed.step(
        &FeedSample {
            selected_gal: gal,
            running,
            rpm: flight.rpm,
            boost,
        },
        dt,
    );
    let e = &mut flight.effects;
    for (loss, rough) in [
        (oil.power_loss, oil.roughness),
        (m.ignition.power_loss, m.ignition.roughness),
        (m.feed_loss, clamp(m.feed.surge * 1.5, 0.0, 1.0)),
        (1.0 - clamp(gate_factor, 0.0, 1.0), 0.0),
    ] {
        // Preserve the exact loss when the next system adds nothing.
        // The fuel model checks whether deposits and normal timing
        // account for all of it before allowing charge-based metering.
        if loss > 0.0 {
            e.power_loss = combine(e.power_loss, loss);
        }
        e.roughness = max(e.roughness, rough);
    }
    if !(m.oil.seized || m.stop_s > 0.0) {
        clear_stop(rt);
    } else if !m.stop_written && m.stop.bound() && m.stop.integer(sim) != 6 {
        sim.set_i(m.stop.handle, 6);
        m.stop_written = true;
        if m.oil.seized {
            sim.log("[SR20 G6] Engine seized after running without oil pressure.\n");
        }
    }
}

/// Take back the engine failure if the plugin raised it and it still
/// stands. One that the user or another plugin set stays.
pub fn clear_stop(rt: &mut Runtime) {
    let m = &mut rt.engine.models;
    if m.stop_written && m.stop.bound() && m.stop.integer(&*rt.sim) == 6 {
        rt.sim.set_i(m.stop.handle, 0);
    }
    m.stop_written = false;
}

/// Two independent fractional losses together.
pub fn combine(a: f64, b: f64) -> f64 {
    1.0 - (1.0 - clamp(a, 0.0, 1.0)) * (1.0 - clamp(b, 0.0, 1.0))
}
