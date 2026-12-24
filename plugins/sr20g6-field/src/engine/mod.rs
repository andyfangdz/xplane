//! Engine deck, propeller linkage, the frame loop and the plugin's lifecycle.
mod adjust;
pub mod conflict;
pub mod models;
#[cfg(test)]
mod tests;

pub use adjust::{FuelMap, IntakeAir, SpareColumns, WING_FIRST, WING_PANELS, Windmill, Wing};

use crate::{
    airframe,
    board::Board,
    breaker_panel,
    commands::Commands,
    eis::{self, Host},
    electrics,
    flight::{LB_PER_KG, RATED, VERSION, num},
    instruments, panel,
    runtime::Runtime,
    sim::Window,
    study,
};
use sr20g6_core::{
    book, clock,
    condition::{self, Condition, EngineSample},
    engine_health::{StartSample, WarmIntake},
    num::max,
    power::{self, Trim},
};
use std::path::PathBuf;

/// Engine-side state that is not part of [`crate::flight::Flight`].
#[derive(Clone, Debug)]
pub struct State {
    /// The simulator's power limit before the plugin wrote it, W.
    pub original: f32,
    /// The power limit the plugin last wrote, or 0 while it leaves it alone.
    pub written: f32,
    /// Whether someone else was seen writing the power limit.
    pub conflict: bool,
    /// Trim that brings shaft power onto the engine deck.
    pub rating_trim: Trim,
    /// Multiplier on the fuel map, published as `bsfc_ratio`.
    pub enrichment: f64,
    /// The fuel map the plugin scales.
    pub fuel_map: FuelMap,
    /// Engine speed on the previous frame, for the governor's damping.
    pub last_rpm: f64,
    /// Friction while windmilling.
    pub windmill: Windmill,
    /// Wing span efficiency.
    pub wing: Wing,
    /// Warm-day manifold-pressure reference.
    pub intake_air: IntakeAir,
    /// Spare columns of the cylinder head temperature indication.
    pub head: SpareColumns,
    /// Spare columns of the exhaust temperature indication.
    pub exhaust: SpareColumns,
    /// Corrections standing down for another writer.
    pub conflicts: conflict::Conflicts,
    /// Oil, induction, start, ignition and feed models.
    pub models: models::Models,
}

impl Default for State {
    fn default() -> Self {
        Self {
            original: 0.0,
            written: 0.0,
            conflict: false,
            rating_trim: Trim::default(),
            enrichment: 1.0,
            fuel_map: FuelMap::default(),
            last_rpm: 0.0,
            windmill: Windmill::default(),
            wing: Wing::default(),
            intake_air: IntakeAir::default(),
            head: SpareColumns::default(),
            exhaust: SpareColumns::default(),
            conflicts: conflict::Conflicts::default(),
            models: models::Models::default(),
        }
    }
}

/// A message from the simulator about the aircraft or airport.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Message {
    /// A new airport was loaded.
    AirportLoaded,
    /// An aircraft was loaded. `user` is true for the user's aircraft.
    PlaneLoaded { user: bool },
    /// An aircraft was unloaded. `user` is true for the user's aircraft.
    PlaneUnloaded { user: bool },
}

/// A published flag or number read as a condition: anything but 0 is true.
pub(crate) fn on(value: f64) -> bool {
    value != 0.0
}

/// Whether the user's aircraft is the SR20 G6.
pub fn matches(rt: &Runtime) -> bool {
    let mut code = [0_u8; 40];
    rt.sim.get_b(rt.refs.icao.handle, 0, &mut code);
    let end = code
        .iter()
        .position(|&byte| byte == 0)
        .unwrap_or(code.len());
    rt.sim.aircraft_file() == "SR20_G6.acf" && &code[..end] == b"SR20"
}

/// Read engine condition from its file. A missing file keeps the defaults; an
/// unreadable one is left alone and saving stops for the session.
pub fn load_state(rt: &mut Runtime) {
    rt.flight.loaded = true;
    let path = rt.flight.state_file.clone().unwrap_or_default();
    if let Ok(false) = std::fs::exists(&path) {
        return;
    }
    let saved = std::fs::read(&path)
        .ok()
        .and_then(|bytes| String::from_utf8(bytes).ok())
        .and_then(|text| Condition::parse(&text));
    match saved {
        Some(saved) => rt.flight.condition = saved,
        None => {
            rt.flight.bad_state = true;
            rt.flight.state_ok = 0.0;
            rt.sim
                .log("[SR20 G6] Invalid condition file preserved. Persistence suspended.\n");
        }
    }
}

/// Write engine condition to its file if it changed. The record goes to a
/// temporary file first, which then replaces the old one.
pub fn save(rt: &mut Runtime) {
    let flight = &mut rt.flight;
    if !flight.loaded || flight.bad_state || !flight.dirty {
        return;
    }
    flight.unsaved = 0.0;
    let record = flight.condition.record();
    // The file has always been written in text mode, with the platform's
    // line ending.
    #[cfg(windows)]
    let record = record.replace('\n', "\r\n");
    let ok = match &flight.state_file {
        Some(path) => {
            let mut tmp = path.clone().into_os_string();
            tmp.push(".tmp");
            let tmp = PathBuf::from(tmp);
            std::fs::write(&tmp, record).is_ok() && std::fs::rename(&tmp, path).is_ok()
        }
        None => false,
    };
    flight.state_ok = num(ok);
    flight.dirty = !ok;
    if !ok {
        rt.sim.log("[SR20 G6] Could not save condition file.\n");
    }
}

/// The frame loop that runs after the flight model: the airspeed indicators
/// and the spare cylinder columns.
pub fn display(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    if on(rt.flight.active)
        && rt.refs.paused.integer(&*sim) == 0
        && rt.refs.replay.integer(&*sim) == 0
        && matches(rt)
    {
        instruments::update(rt);
        let hide = rt.eis.registered == 0.0;
        rt.engine.head.show(&*sim, rt.refs.cht_display.handle, hide);
        rt.engine
            .exhaust
            .show(&*sim, rt.refs.egt_display.handle, hide);
    }
}

/// Hand everything the plugin drives back to the simulator.
pub fn release(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    adjust::windmill_update(rt, false);
    adjust::wing_update(rt, false);
    adjust::intake_air_update(rt, false, 0.0, Default::default());
    study::release_loads(rt);
    electrics::release(rt);
    instruments::schedule_warning(rt, false);
    instruments::director(rt, false);
    instruments::release(rt);
    airframe::update(rt, false, 0.);
    if on(rt.flight.matched) && matches(rt) {
        rt.engine
            .head
            .show(&*sim, rt.refs.cht_display.handle, false);
        rt.engine
            .exhaust
            .show(&*sim, rt.refs.egt_display.handle, false);
    } else {
        rt.engine.head.applied = false;
        rt.engine.exhaust.applied = false;
    }
    adjust::uncouple(rt);
    adjust::fuel_map_reset(rt);
    rt.engine.models.cruise_egt = Default::default();
    rt.engine.models.arrival_egt = Default::default();
    rt.engine.models.arrival_cht = Default::default();
    rt.engine.models.ground_egt = Default::default();
    rt.engine.models.ground_cht = Default::default();
    rt.engine.models.takeoff_probes = Default::default();
    rt.engine.models.departure = Default::default();
    adjust::restore(rt);
    rt.flight.active = 0.0;
    rt.flight.park = 0.0;
    rt.flight.map_rest_s = 0.0;
    rt.flight.parked_pressure_pa = None;
    rt.flight.effects = Default::default();
}

/// Take one sample of the aircraft. False when it is not usable.
pub fn sample(rt: &mut Runtime) -> bool {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let refs = &rt.refs;
    let flight = &mut rt.flight;
    let mut c = [0.0_f32; 4];
    let mut e = [0.0_f32; 4];
    let mut masses = [0.0_f32; 2];
    let mut run = [0_i32];
    let mut starter_on = [0_i32];
    let mut mags = [0_i32];
    if sim.get_vi(refs.starter.handle, 0, &mut starter_on) != 1
        || sim.get_vi(refs.key_position.handle, 0, &mut mags) != 1
    {
        return false;
    }
    flight.cranking = starter_on[0] != 0;
    flight.single_mag = mags[0] == 1 || mags[0] == 2;
    flight.oil_pressure = f64::from(refs.oil_p.first(sim));
    flight.fuel_pressure = f64::from(refs.fuel_p.first(sim));
    flight.intake_fuel = f64::from(refs.intake.first(sim));
    if !(flight.oil_pressure + flight.fuel_pressure + flight.intake_fuel).is_finite() {
        return false;
    }
    if sim.get_vf(refs.cht.handle, 0, &mut c) != 4
        || sim.get_vf(refs.egt.handle, 0, &mut e) != 4
        || sim.get_vf(refs.tanks.handle, 0, &mut masses) != 2
        || sim.get_vi(refs.ignition.handle, 0, &mut run) != 1
    {
        return false;
    }
    let run = run[0];
    flight.running = f64::from(run);
    let shaft_rpm = f64::from(refs.tach.first(sim)) * 9.549296586;
    flight.rpm = shaft_rpm;
    // A stopped engine can rock back on compression at load or shutdown.
    // In 1.37G a -54 RPM sample took the electrical network offline.
    // At mixture cutoff the key can still be on BOTH during coast-down.
    // Reject a live mixture with the key on, the starter, running engines,
    // aircraft motion and excursions beyond the oil model's threshold.
    // Preserve actual shaft motion for the maintenance interlock below.
    let stationary = run == 0
        && !flight.cranking
        && refs.on_ground.integer(sim) != 0
        && refs.groundspeed.scalar(sim).abs() < 0.25;
    flight.mixture = f64::from(refs.mix.first(sim));
    let cutoff = matches!(mags[0], 1..=3) && (0.0..0.01).contains(&flight.mixture);
    let recoil = stationary && (mags[0] == 0 || cutoff) && shaft_rpm > -100.0;
    if run == 0 && shaft_rpm < 0.01 && (shaft_rpm > -30.0 || recoil) {
        flight.rpm = 0.0;
    }
    flight.lever = f64::from(refs.throttle.first(sim));
    flight.map_inhg = f64::from(refs.manifold.first(sim));
    flight.power_pct = f64::from(100.0 * refs.output.first(sim)) / RATED;
    // The handbook's 6 lb per US gallon.
    flight.gph = f64::from(refs.fuel.first(sim)) * LB_PER_KG * 600.0;
    flight.pa = sim.get_d(refs.altitude.handle);
    flight.oat = f64::from(refs.temperature.scalar(sim));
    flight.lb = f64::from(refs.weight.scalar(sim)) * LB_PER_KG;
    flight.tas = f64::from(refs.true_speed.scalar(sim)) * 1.94384449;
    flight.ias = if on(rt.instruments.owned) {
        rt.instruments.calibrated
    } else {
        f64::from(refs.indicated.scalar(sim))
    };
    flight.fpm = f64::from(refs.vertical.scalar(sim));
    flight.flaps = f64::from(refs.flap.scalar(sim) * 100.0);
    // The aircraft reports oil temperature in Fahrenheit.
    flight.oil_f = f64::from(refs.oil.first(sim));
    for n in 0..4 {
        flight.cht_f[n] = f64::from(c[n]) * 1.8 + 32.0;
        flight.egt_f[n] = f64::from(e[n]) * 1.8 + 32.0;
        if !(flight.cht_f[n] + flight.egt_f[n]).is_finite() {
            return false;
        }
    }
    for (gal, &mass) in flight.fuel_gal.iter_mut().zip(&masses) {
        *gal = f64::from(mass) * LB_PER_KG / 6.0;
    }
    flight.park = num(stationary && shaft_rpm.abs() < 1.0);
    let pressure = &rt.instruments.pressure;
    flight.parked_pressure_pa =
        (on(flight.park) && pressure.bound()).then(|| f64::from(pressure.scalar(sim)));
    (flight.rpm
        + flight.lever
        + flight.mixture
        + flight.map_inhg
        + flight.power_pct
        + flight.gph
        + flight.pa
        + flight.oat
        + flight.lb
        + flight.tas
        + flight.ias
        + flight.fpm
        + flight.flaps
        + flight.oil_f)
        .is_finite()
        && flight.lb > 0.0
        && flight.rpm >= 0.0
        && flight.rpm < 5000.0
        && flight.mixture >= 0.0
        && flight.mixture <= 1.0
}

/// The frame loop that runs before the flight model.
pub fn flight_loop(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    rt.flight.matched = num(matches(rt));
    if !on(rt.flight.matched) || !on(rt.flight.enabled) || rt.refs.replay.integer(&*sim) != 0 {
        rt.flight.restricted = 0.0;
        rt.flight.bypassed = 0.0;
        rt.flight.warm_intake = WarmIntake::default();
        if on(rt.flight.matched) {
            eis::suspend(rt);
        } else {
            eis::reset(rt);
        }
        rt.flight.have_sample = false;
        rt.engine.models.clock.reset();
        release(rt);
        return;
    }
    // Paused: release velocity-dependent damping and hold other values
    // until the simulator resumes (audit finding 20). The clock
    // starts afresh: time that passed in the pause is not a step.
    if rt.refs.paused.integer(&*sim) != 0 {
        instruments::underspeed::paused(rt);
        rt.instruments.approach.paused();
        rt.instruments.departure.cancel();
        rt.airframe.mains.release(&*sim);
        rt.engine.models.clock.reset();
        return;
    }
    // Simulated seconds from the simulator's running clock, so 2x and 4x
    // acceleration and a slowed simulator advance every model with the
    // flight model. When the clock cannot be read or restarted, the frame
    // period times the time ratio stands in for one frame.
    let dt = match models::clock_step(rt) {
        Some(0.0) => return, // no simulated time passed: hold
        Some(dt) => dt,
        None => clock::sim_step(
            f64::from(rt.refs.period.scalar(&*sim)),
            models::time_ratio(rt),
        ),
    };
    let first = !rt.flight.have_sample;
    if !(dt > 0.0 && dt <= 1.0) || !sample(rt) {
        release(rt);
        return;
    }
    rt.flight.update_map_rest(dt);
    let cruise = models::before(rt, dt, first);
    if !adjust::linkage(rt, dt) {
        release(rt);
        return;
    }
    if !rt.flight.loaded {
        load_state(rt);
    }
    adjust::windmill_update(rt, true);
    adjust::wing_update(rt, true);
    let f = &rt.flight;
    let ground = power::ground::Ground {
        on_ground: rt.refs.on_ground.integer(&*sim) != 0,
        speed_ms: f64::from(rt.refs.groundspeed.scalar(&*sim)),
        running: on(f.running),
        cranking: f.cranking,
        rpm: f.rpm,
        oil_f: f.oil_f,
        lever: f.lever,
        pa: f.pa,
        oat: sr20g6_core::induction::Induction::intake_oat(f.oat, rt.engine.models.alternate),
    };
    adjust::intake_air_update(rt, ground.running, dt, ground.induction());
    instruments::schedule_warning(rt, true);
    instruments::director(rt, true);
    airframe::wheel_load(rt, dt);
    airframe::update(rt, true, dt);
    let on_ground = ground.on_ground;
    let pump_failed = rt.refs.pump_fault.integer(&*sim) == 6;
    let oil = &rt.engine.models.oil;
    let (delivery, gallery) = (oil.delivery, oil.gallery);
    let (oil_base, leak) = (rt.engine.models.oil_base_psi, rt.engine.models.leak_qt_h);
    let gate_factor = models::gate(rt, dt);
    // Mechanical heat and deposit clearing use the native head
    // readings. Update the display's thermal history only afterwards.
    let flight = &mut rt.flight;
    flight.active = 1.0;
    flight.have_sample = true;
    let mut peak = flight.cht_f[0];
    for &cht in &flight.cht_f[1..] {
        if peak < cht {
            peak = cht;
        }
    }
    let running = on(flight.running);
    flight.effects = condition::step(
        &mut flight.condition,
        &EngineSample {
            rpm: flight.rpm,
            power_pct: flight.power_pct,
            mixture: flight.mixture,
            oil_c: (flight.oil_f - 32.0) / 1.8,
            cht_c: (peak - 32.0) / 1.8,
            running,
            // The pressure the pump makes now: the oil model lets it decay
            // after a pump failure and build after a start.
            oil_psi: if pump_failed {
                oil_base
            } else {
                flight.oil_pressure
            } * delivery
                * gallery,
            oil_pump_failed: false,
            delivery,
            leak_qt_h: leak,
            single_mag: flight.single_mag,
        },
        dt,
    );
    models::indications(rt, &cruise, dt);
    let start_fuel = models::start_fuel(rt);
    let held = rt.engine.models.gate.held(running);
    let flight = &mut rt.flight;
    let charge = flight.warm_intake.step(
        running,
        flight.cranking,
        on_ground
            && flight.engine_transients.prime_s < 0.05
            && flight.rpm < sr20g6_core::start::WINDMILL_RPM,
        flight.oil_f,
        // Weak firing cannot replenish the intake after a failed attempt.
        if held.is_some() { 0. } else { flight.gph },
        flight.fuel_pressure,
        flight.mixture,
        flight.intake_fuel,
        dt,
    ) as f32;
    // The clearing reserve and warm film may never both feed a crank.
    if let Some(fuel) = start_fuel
        && rt.refs.intake.writable(&*sim)
    {
        sim.set_vf(rt.refs.intake.handle, 0, &[fuel]);
    } else if charge > 0.0 && rt.refs.intake.writable(&*sim) {
        sim.set_vf(rt.refs.intake.handle, 0, &[charge]);
    }
    flight.engine_transients.advance(
        &StartSample {
            cranking: flight.cranking,
            running,
            mixture: flight.mixture,
            lever: flight.lever,
            oil_f: flight.oil_f,
            fuel_psi: flight.fuel_pressure,
            gph: flight.gph,
            held,
        },
        dt,
    );
    let start_roughness = flight.engine_transients.start_roughness;
    if running && start_roughness > 0.0 {
        flight.effects.roughness = max(flight.effects.roughness, start_roughness);
        flight.effects.power_loss = max(flight.effects.power_loss, 0.12 * start_roughness);
    }
    models::after(rt, dt, pump_failed, gate_factor);
    let flight = &mut rt.flight;
    if running {
        flight.dirty = true;
    }
    if flight.dirty && {
        flight.unsaved += dt;
        flight.unsaved >= 60.0
    } {
        save(rt);
    }
    let flight = &rt.flight;
    let mut engine = power::deck(
        running,
        flight.mixture,
        flight.map_inhg,
        flight.rpm,
        flight.pa,
        ground.oat,
        &flight.tune,
    );
    // A normal magneto check changes ignition timing, not the
    // metering path. Keep the same charge model through the switch.
    // The airborne path still requires healthy dual ignition.
    let normal_key =
        !flight.single_mag || (ground.on_ground && rt.engine.models.faults == Default::default());
    if normal_key && adjust::charge_allowed(rt) {
        if !flight.single_mag && cruise.healthy && flight.effects.power_loss == 0. {
            engine.descent_metering(
                &ground,
                flight.map_inhg,
                flight.mixture,
                flight.power_pct,
                &flight.tune,
            );
        }
        engine.ground_metering(
            rt.engine.intake_air.ground.weight,
            &ground,
            flight.map_inhg,
            flight.mixture,
            &flight.tune,
        );
    }
    let flight = &mut rt.flight;
    flight.deck_weight = engine.weight;
    flight.deck_pct = 100.0 * engine.shaft_w / RATED;
    flight.deck_gph = engine.gph;
    flight.mixture_relative = engine.mix.relative;
    flight.mixture_strength = engine.mix.strength;
    adjust::rating(rt, dt, &engine);
    adjust::fuel_map_update(rt, dt, &engine);
    let flight = &mut rt.flight;
    flight.cruise = book::cruise(flight.pa, flight.oat, flight.rpm, flight.map_inhg);
    flight.cruise_valid = num(on(flight.running) && flight.cruise.valid);
    flight.climb = book::climb(flight.pa, flight.oat, flight.lb, flight.flaps);
    flight.climb_valid = num(flight.climb.valid);
    flight.climb_flow = book::max_power_gph(flight.pa);
    conflict::recover(rt, dt);
    conflict::publish(rt);
    electrics::step(rt, dt);
    eis::sample_page(rt, dt);
    instruments::guidance(rt, dt);
    study::step(rt, dt);
}

/// Accept a calibration value written from outside: finite and from 0 to 4.
/// Flight trials record what they set.
fn set_tune(slot: &mut f64, value: f32) {
    if value.is_finite() && (0.0..=4.0).contains(&value) {
        *slot = f64::from(value);
    }
}

/// Switch the plugin on or off from outside. Off forgets the flight, hands
/// everything back and saves the condition.
fn set_enabled(rt: &mut Runtime, value: f32) {
    rt.flight.enabled = num(value >= 0.5);
    if !on(rt.flight.enabled) {
        rt.flight.warm_intake = WarmIntake::default();
        electrics::clear(rt);
        study::clear(rt);
        eis::suspend(rt);
        rt.flight.have_sample = false;
        models::clear_stop(rt);
        release(rt);
        save(rt);
    }
}

type Read = fn(&Runtime) -> f64;
type Write = fn(&mut Runtime, f32);

/// One published value of the engine side.
struct Field {
    key: &'static str,
    read: Read,
    write: Option<Write>,
}

/// A read-only value.
fn shown(key: &'static str, read: Read) -> Field {
    Field {
        key,
        read,
        write: None,
    }
}

/// A value other software may write.
fn written(key: &'static str, read: Read, write: Write) -> Field {
    Field {
        key,
        read,
        write: Some(write),
    }
}

/// The engine side's published values, in the order they are registered.
fn fields() -> Vec<Field> {
    vec![
        shown("version", |_| f64::from(VERSION)),
        written("enabled", |rt| rt.flight.enabled, set_enabled),
        shown("active", |rt| rt.flight.active),
        shown("aircraft_match", |rt| rt.flight.matched),
        shown("state_ok", |rt| rt.flight.state_ok),
        shown("parked", |rt| rt.flight.park),
        shown("hours", |rt| rt.flight.condition.hours),
        shown("since_service_h", |rt| rt.flight.condition.inspection_hours),
        shown("oil_qt", |rt| rt.flight.condition.oil_qt),
        shown("fouling", |rt| rt.flight.condition.fouling),
        shown("deposit_loss", |rt| rt.flight.effects.deposit_loss),
        shown("wear", |rt| rt.flight.condition.wear),
        shown("roughness", |rt| rt.flight.effects.roughness),
        shown("power_loss", |rt| rt.flight.loss),
        shown("rpm", |rt| rt.flight.rpm),
        shown("map_inhg", |rt| rt.flight.map_inhg),
        shown("shaft_pct", |rt| rt.flight.power_pct),
        shown("coupled", |rt| rt.flight.coupled),
        shown("governor_rpm", |rt| rt.flight.governor),
        shown("throttle_cmd", |rt| rt.flight.butterfly),
        shown("blade_deg", |rt| rt.flight.pitch),
        shown("throttle", |rt| rt.flight.lever),
        shown("mixture", |rt| rt.flight.mixture),
        shown("oil_f", |rt| rt.flight.oil_f),
        shown("gph", |rt| rt.flight.gph),
        shown("bsfc_ratio", |rt| rt.engine.enrichment),
        shown("deck", |rt| rt.flight.deck_weight),
        shown("deck_pct", |rt| rt.flight.deck_pct),
        shown("deck_gph", |rt| rt.flight.deck_gph),
        shown("power_trim", |rt| rt.flight.power_trim),
        shown("mixture_relative", |rt| rt.flight.mixture_relative),
        shown("mixture_strength", |rt| rt.flight.mixture_strength),
        written(
            "tune/peak_lever",
            |rt| rt.flight.tune.peak_lever,
            |rt, v| set_tune(&mut rt.flight.tune.peak_lever, v),
        ),
        written(
            "tune/peak_density_power",
            |rt| rt.flight.tune.peak_density_power,
            |rt, v| set_tune(&mut rt.flight.tune.peak_density_power, v),
        ),
        written(
            "tune/economy",
            |rt| rt.flight.tune.economy,
            |rt, v| set_tune(&mut rt.flight.tune.economy, v),
        ),
        written(
            "tune/lean_knee",
            |rt| rt.flight.tune.lean_knee,
            |rt, v| set_tune(&mut rt.flight.tune.lean_knee, v),
        ),
        written(
            "tune/lean_fuel_slope",
            |rt| rt.flight.tune.lean_fuel_slope,
            |rt, v| set_tune(&mut rt.flight.tune.lean_fuel_slope, v),
        ),
        written(
            "tune/lean_power_slope",
            |rt| rt.flight.tune.lean_power_slope,
            |rt, v| set_tune(&mut rt.flight.tune.lean_power_slope, v),
        ),
        written(
            "tune/best_power",
            |rt| rt.flight.tune.best_power,
            |rt, v| set_tune(&mut rt.flight.tune.best_power, v),
        ),
        written(
            "tune/full_rich",
            |rt| rt.flight.tune.full_rich,
            |rt, v| set_tune(&mut rt.flight.tune.full_rich, v),
        ),
        written(
            "tune/rich_loss",
            |rt| rt.flight.tune.rich_loss,
            |rt, v| set_tune(&mut rt.flight.tune.rich_loss, v),
        ),
        written(
            "tune/power_gain",
            |rt| rt.flight.tune.power_gain,
            |rt, v| set_tune(&mut rt.flight.tune.power_gain, v),
        ),
        written(
            "tune/fuel_gain",
            |rt| rt.flight.tune.fuel_gain,
            |rt, v| set_tune(&mut rt.flight.tune.fuel_gain, v),
        ),
        written(
            "tune/wing_e",
            |rt| rt.engine.wing.factor,
            |rt, v| set_tune(&mut rt.engine.wing.factor, v),
        ),
        shown("wing_e", |rt| rt.engine.wing.applied),
        written(
            "tune/warm_map",
            |rt| rt.flight.tune.warm_map,
            |rt, v| set_tune(&mut rt.flight.tune.warm_map, v),
        ),
        shown("map_scale", |rt| rt.engine.intake_air.scale),
        shown("ground_map_scale", |rt| {
            1. + rt.engine.intake_air.ground.extra
        }),
        shown("ground_map_weight", |rt| rt.engine.intake_air.ground.weight),
        shown("oil_supply", |rt| rt.flight.effects.oil_supply),
        shown("starvation", |rt| rt.flight.effects.starvation),
        shown("governor_failure", |rt| rt.flight.governor_failure),
        shown("native_oil_psi", |rt| rt.flight.oil_pressure),
        shown("fuel_psi", |rt| rt.flight.fuel_pressure),
        shown("intake_fuel", |rt| rt.flight.intake_fuel),
        shown("warm_charge", |rt| rt.flight.warm_intake.delivered),
        shown("warm_film", |rt| rt.flight.warm_intake.film),
        shown("wet_reserve", |rt| num(rt.engine.models.gate.wet_reserve)),
        shown("prime_s", |rt| rt.flight.engine_transients.prime_s),
        shown("crank_s", |rt| rt.flight.engine_transients.crank_s),
        shown("starter_cooldown_s", |rt| {
            rt.flight.engine_transients.cooldown_s
        }),
        shown("start_roughness", |rt| {
            rt.flight.engine_transients.start_roughness
        }),
        shown("conflict", |rt| f64::from(rt.engine.conflicts.mask)),
        shown("oil_psi", |rt| rt.engine.models.oil_psi),
        shown("oil_delivery", |rt| rt.engine.models.oil.delivery),
        shown("oil_temp_rise_f", |rt| rt.engine.models.oil.temp_rise_f),
        shown("oil_damage", |rt| rt.engine.models.oil.damage),
        shown("seized", |rt| num(rt.engine.models.oil.seized)),
        shown("filter_ice", |rt| rt.engine.models.induction.ice),
        shown("induction_blockage", |rt| {
            rt.engine.models.induction.blockage
        }),
        shown("induction_opening", |rt| rt.engine.models.induction.opening),
        shown("alt_air", |rt| num(rt.engine.models.alternate)),
        shown("start_caught", |rt| num(rt.engine.models.gate.caught)),
        shown("start_quality", |rt| rt.engine.models.gate.quality),
        shown("start_factor", |rt| rt.engine.models.gate.factor),
        shown("start_weak_peak", |rt| rt.engine.models.weak_peak),
        shown("start_weak_s", |rt| rt.engine.models.weak_s),
        shown("start_charge_s", |rt| rt.engine.models.gate.charge_s),
        shown("flooded", |rt| num(rt.engine.models.gate.flooded)),
        shown("underprimed", |rt| num(rt.engine.models.gate.short)),
        shown("feed_surge", |rt| rt.engine.models.feed.surge),
        shown("feed_air_s", |rt| rt.engine.models.feed.air_s),
        shown("starved", |rt| num(rt.engine.models.feed.starved)),
        shown("feed_loss", |rt| rt.engine.models.feed_loss),
        shown("ignition_loss", |rt| rt.engine.models.ignition.power_loss),
        shown("egt_ground_weight", |rt| {
            rt.engine.models.ground_egt.weight()
        }),
        shown("egt_cruise_weight", |rt| {
            rt.engine.models.cruise_egt.weight()
        }),
        shown("egt_climb_weight", |rt| rt.engine.models.departure.weight()),
        shown("cht_climb_lag_f", |rt| rt.engine.models.departure.lag()),
        shown("egt_arrival_weight", |rt| {
            rt.engine.models.arrival_egt.weight()
        }),
        shown("egt1_f", |rt| rt.flight.egt_f[0]),
        shown("egt2_f", |rt| rt.flight.egt_f[1]),
        shown("egt3_f", |rt| rt.flight.egt_f[2]),
        shown("egt4_f", |rt| rt.flight.egt_f[3]),
        shown("cht1_f", |rt| rt.flight.cht_f[0]),
        shown("cht2_f", |rt| rt.flight.cht_f[1]),
        shown("cht3_f", |rt| rt.flight.cht_f[2]),
        shown("cht4_f", |rt| rt.flight.cht_f[3]),
        shown("dead_cylinders", |rt| {
            rt.engine
                .models
                .ignition
                .dead
                .iter()
                .filter(|&&d| d)
                .count() as f64
        }),
        written(
            "fault/magneto",
            |rt| f64::from(rt.engine.models.faults.dead_magneto),
            |rt, v| {
                if v.is_finite() && (0.0..=2.0).contains(&v) {
                    rt.engine.models.faults.dead_magneto = v.round() as i32;
                }
            },
        ),
        written(
            "fault/plug",
            |rt| f64::from(rt.engine.models.faults.fouled_plug),
            |rt, v| {
                if v.is_finite() && (0.0..=8.0).contains(&v) {
                    rt.engine.models.faults.fouled_plug = v.round() as i32;
                }
            },
        ),
        written(
            "fault/oil_leak_qt_h",
            |rt| rt.engine.models.leak_qt_h,
            |rt, v| {
                if v.is_finite() && (0.0..=120.0).contains(&v) {
                    rt.engine.models.leak_qt_h = f64::from(v);
                }
            },
        ),
        written(
            "fault/induction_block",
            |rt| rt.engine.models.induction_fault,
            |rt, v| {
                if v.is_finite() && (0.0..=1.0).contains(&v) {
                    rt.engine.models.induction_fault = f64::from(v);
                }
            },
        ),
        shown("fine_stop_deg", |rt| rt.flight.fine_stop),
        shown("ias_active", |rt| rt.instruments.owned),
        shown("kcas", |rt| rt.instruments.kcas),
        shown("kias", |rt| rt.instruments.calibrated),
        shown("windmill_loss", |rt| rt.engine.windmill.applied),
        shown("caps_axial_pitot", |rt| rt.instruments.axial_pitot),
        shown("warning_alpha_deg", |rt| rt.instruments.threshold),
        shown("eis_selected", |rt| rt.eis.selected),
        shown("eis_registered", |rt| rt.eis.registered),
        shown("eis_failed_inputs", |rt| f64::from(rt.eis.failed_inputs())),
        shown("eis_map_rests", |rt| rt.flight.map_rests),
        shown("eis_map_inhg", |rt| {
            let e = &rt.eis;
            let map = rt.flight.indicated_map_inhg();
            if e.registered > 0.0 && map.is_finite() && !e.bad_gea && !e.bad_map {
                map
            } else {
                -1.0
            }
        }),
        shown("eis_oil_psi", |rt| {
            let e = &rt.eis;
            if e.registered > 0.0 && e.oil_psi.is_finite() && !e.bad_gea && !e.bad_oil_p {
                e.oil_psi
            } else {
                -1.0
            }
        }),
        shown("eis_startup_stage", |rt| rt.eis.startup_stage),
        shown("eis_backup_pfd", |rt| f64::from(rt.eis.submenu[0] as u8)),
        shown("eis_backup_mfd", |rt| f64::from(rt.eis.submenu[1] as u8)),
        shown("eis_power_pct", |rt| {
            if rt.eis.registered > 0.0
                && rt.eis.power_available()
                && rt.flight.power_pct.is_finite()
            {
                rt.eis
                    .power_value(rt.flight.power_pct, rt.eis.bad_oat)
                    .max(0.)
            } else {
                -1.0
            }
        }),
        shown("eis_power_estimated", |rt| {
            f64::from(
                rt.eis.registered > 0.0
                    && rt.eis.power_available()
                    && !rt.eis.bad_oat
                    && !rt.eis.bad_flow
                    && rt.flight.power_pct.is_finite()
                    && rt.eis.power.value().is_some(),
            )
        }),
        shown("eis_used_gal", |rt| rt.eis.stats.used.max(-1.0)),
        shown("eis_remaining_gal", |rt| rt.eis.stats.remaining.max(-1.0)),
        shown("eis_dest_gal", |rt| {
            let v = rt
                .eis
                .stats
                .destination(rt.eis.forecast.hours, rt.flight.gph);
            if v.is_finite() { v } else { -9999.0 }
        }),
        shown("gps_sources", |rt| rt.eis.gps_sources),
        shown("gps_solution", |rt| rt.eis.gps_solution),
        shown("gps_integrity_s", |rt| rt.eis.gps_recovery),
        shown("gps_reversions", |rt| {
            f64::from(rt.instruments.navigation.count)
        }),
        shown("gps_revert_blocked", |rt| {
            f64::from(rt.instruments.navigation.blocked)
        }),
        shown("gps_flash_s", |rt| rt.instruments.navigation.flash),
        shown("ils_tracking", |rt| {
            f64::from(rt.instruments.approach.tracking())
        }),
        shown("ils_loc_retained", |rt| {
            f64::from(rt.instruments.approach.retained)
        }),
        shown("ils_arms", |rt| f64::from(rt.instruments.approach.arms)),
        shown("ils_blocked", |rt| {
            f64::from(rt.instruments.approach.blocked)
        }),
        shown("ils_loc_flash_s", |rt| rt.instruments.approach.loc_flash),
        shown("ils_gs_flash_s", |rt| rt.instruments.approach.gs_flash),
        shown("afcs_reference_initial", |rt| {
            f64::from(rt.instruments.references.initial)
        }),
        shown("afcs_reference_readback", |rt| {
            f64::from(rt.instruments.references.readback)
        }),
        shown("afcs_reference_inputs", |rt| {
            f64::from(rt.instruments.references.inputs)
        }),
        shown("afcs_reference_state", |rt| {
            f64::from(rt.instruments.references.last)
        }),
        shown("afcs_reference_limits", |rt| {
            f64::from(rt.instruments.references.corrected)
        }),
        shown("afcs_to_flc", |rt| {
            f64::from(rt.instruments.departure.armed())
        }),
        shown("afcs_to_requests", |rt| {
            f64::from(rt.instruments.departure.requests)
        }),
        shown("afcs_to_aborted", |rt| {
            f64::from(rt.instruments.departure.aborted)
        }),
        shown("afcs_to_agl_ft", |rt| {
            f64::from(rt.instruments.departure.agl_ft)
        }),
        shown("afcs_to_kias", |rt| {
            f64::from(rt.instruments.departure.kias)
        }),
        shown("afcs_to_hdg", |rt| {
            f64::from(rt.instruments.departure.heading())
        }),
        shown("afcs_to_hdg_requests", |rt| {
            f64::from(rt.instruments.departure.heading_requests)
        }),
        shown("afcs_to_hdg_aborted", |rt| {
            f64::from(rt.instruments.departure.heading_aborted)
        }),
        shown("afcs_to_hdg_agl_ft", |rt| {
            f64::from(rt.instruments.departure.heading_agl_ft)
        }),
        shown("afcs_empty_nav", |rt| {
            f64::from(rt.instruments.departure.empty_nav)
        }),
        shown("afcs_to_nav", |rt| {
            f64::from(rt.instruments.departure.lateral())
        }),
        shown("afcs_to_nav_requests", |rt| {
            f64::from(rt.instruments.departure.nav_requests)
        }),
        shown("afcs_to_nav_aborted", |rt| {
            f64::from(rt.instruments.departure.nav_aborted)
        }),
        shown("afcs_to_nav_invalid", |rt| {
            f64::from(rt.instruments.departure.invalid)
        }),
        shown("afcs_to_nav_agl_ft", |rt| {
            f64::from(rt.instruments.departure.nav_agl_ft)
        }),
        shown("afcs_level", |rt| f64::from(rt.instruments.level.active())),
        shown("afcs_level_roll", |rt| {
            f64::from(rt.instruments.level.roll_active())
        }),
        shown("afcs_level_pitch", |rt| {
            f64::from(rt.instruments.level.pitch_active())
        }),
        shown("afcs_level_vs", |rt| {
            f64::from(rt.instruments.level.transfers)
        }),
        shown("afcs_level_entries", |rt| {
            f64::from(rt.instruments.level.activations)
        }),
        shown("afcs_level_blocked", |rt| {
            f64::from(rt.instruments.level.blocked)
        }),
        shown("afcs_usp", |rt| {
            f64::from(rt.instruments.protection.state())
        }),
        shown("afcs_usp_kias", |rt| {
            rt.instruments.protection.guidance.map_or(0., |g| g.kias)
        }),
        shown("afcs_usp_pitch", |rt| {
            rt.instruments.protection.guidance.map_or(0., |g| g.pitch)
        }),
        shown("afcs_usp_events", |rt| {
            f64::from(rt.instruments.protection.events)
        }),
        shown("afcs_usp_conflicts", |rt| {
            f64::from(rt.instruments.protection.conflicts)
        }),
        shown("afcs_usp_repeats", |rt| {
            f64::from(rt.instruments.protection.repeats)
        }),
        shown("afcs_minspd", |rt| {
            f64::from(rt.instruments.minimum.cue.visible as u8)
        }),
        shown("afcs_minspd_kias", |rt| {
            rt.instruments.minimum.cue.limits.map_or(0.0, |v| v.minimum)
        }),
        shown("afcs_airspeed_kias", |rt| {
            rt.instruments.minimum.cue.limits.map_or(0.0, |v| v.callout)
        }),
        shown("afcs_airspeed_calls", |rt| {
            f64::from(rt.instruments.minimum.calls)
        }),
        shown("afcs_airspeed_submitted", |rt| {
            f64::from(rt.instruments.minimum.submitted)
        }),
        shown("afcs_lateral_time_s", |rt| {
            rt.instruments.lateral.watch.seconds()
        }),
        shown("esp_roll_left_deg", |rt| {
            f64::from(rt.instruments.bank_scale.limits()[0])
        }),
        shown("esp_roll_right_deg", |rt| {
            f64::from(rt.instruments.bank_scale.limits()[1])
        }),
        shown("afcs_pft_state", |rt| {
            rt.instruments.preflight.test.phase as u8 as f64
        }),
        shown("afcs_pft_age", |rt| rt.instruments.preflight.test.age),
        shown("afcs_pft_passes", |rt| {
            f64::from(rt.instruments.preflight.test.passes)
        }),
        shown("afcs_pft_failures", |rt| {
            f64::from(rt.instruments.preflight.test.failures)
        }),
        shown("afcs_pft_inhibits", |rt| {
            f64::from(rt.instruments.preflight.inhibits)
        }),
        shown("afcs_pft_alerts", |rt| {
            f64::from(rt.instruments.preflight.alerts)
        }),
        shown("afcs_pft_played", |rt| {
            f64::from(rt.instruments.preflight.played)
        }),
        shown("afcs_mistrim", |rt| {
            f64::from(rt.instruments.disconnect.mistrim)
        }),
        shown("afcs_faults", |rt| {
            f64::from(rt.instruments.disconnect.faults)
        }),
        shown("afcs_releases", |rt| {
            f64::from(instruments::disconnect::releases(rt))
        }),
        shown("afcs_release_blocked", |rt| {
            f64::from(instruments::disconnect::blocked(rt))
        }),
        shown("ap_disc_cause", |rt| {
            f64::from(rt.instruments.disconnect.monitor.cause)
        }),
        shown("ap_disc_age_s", |rt| rt.instruments.disconnect.monitor.age),
        shown("ap_disc_events", |rt| {
            f64::from(rt.instruments.disconnect.monitor.events)
        }),
        shown("ap_disc_ack", |rt| {
            f64::from(rt.instruments.disconnect.monitor.acknowledged)
        }),
        shown("ap_disc_pulses", |rt| {
            f64::from(rt.instruments.disconnect.pulses)
        }),
        shown("ap_disc_played", |rt| {
            f64::from(rt.instruments.disconnect.played)
        }),
        shown("adc_source", |rt| {
            (rt.eis.sensors.selected[0].adc + 1) as f64
        }),
        shown("ahrs_source", |rt| {
            (rt.eis.sensors.selected[0].ahrs + 1) as f64
        }),
        shown("adc_source_mfd", |rt| {
            (rt.eis.sensors.selected[1].adc + 1) as f64
        }),
        shown("ahrs_source_mfd", |rt| {
            (rt.eis.sensors.selected[1].ahrs + 1) as f64
        }),
        shown("ahrs_auto", |rt| f64::from(rt.eis.sensors.transfers)),
        shown("sensor_compare", |rt| {
            f64::from(rt.eis.sensors.comparison.mask())
        }),
        shown("fuel_range_nm", |rt| rt.eis.fuel_range_nm),
        shown("fuel_economy", |rt| rt.eis.fuel_economy),
        shown("fuel_endurance_hr", |rt| rt.eis.fuel_endurance_hr),
        shown("eis_pfd_draws", |rt| rt.eis.pfd_draws),
        shown("eis_backup_draws", |rt| rt.eis.backup_draws),
        shown("eis_full_draws", |rt| rt.eis.full_draws),
        shown("eis_compact_draws", |rt| rt.eis.compact_draws),
        shown("eis_assist", |rt| rt.eis.assist_on),
        shown("eis_peak_count", |rt| f64::from(rt.eis.assist.count)),
        shown("eis_first_peak", |rt| f64::from(rt.eis.assist.first + 1)),
        shown("eis_last_peak", |rt| f64::from(rt.eis.assist.last + 1)),
        shown("eis_fuel_stage", |rt| rt.eis.fuel_stage),
        shown("eis_fuel_initial_gal", |rt| {
            let m = &rt.eis.editor;
            if m.stage > 0 && !rt.eis.bad_flow {
                m.proposed
            } else {
                -1.0
            }
        }),
        shown("eis_fuel_added_gal", |rt| {
            let m = &rt.eis.editor;
            if m.stage == 1 {
                m.proposed - m.prior_fuel
            } else {
                0.0
            }
        }),
        shown("eis_declutter", |rt| rt.eis.declutter_on),
        shown("wb_field", |rt| rt.eis.wb_field),
        shown("wb_zoom", |rt| rt.eis.wb_zoom),
        shown("wb_pilot_lb", |rt| rt.eis.wb_pilot),
        shown("wb_zfw_lb", |rt| rt.eis.wb_zfw),
        shown("wb_station_in", |rt| rt.eis.wb_station),
        shown("wb_current_lb", |rt| rt.eis.wb_current),
        shown("wb_estimated", |rt| rt.eis.wb_estimated),
        shown("wb_reserve_gal", |rt| rt.eis.wb_reserve),
        shown("wb_reserve_lb", |rt| {
            rt.eis.wb_reserve * sr20g6_core::wb::FUEL_LB_PER_GAL
        }),
        shown("wb_taxi_lb", |rt| rt.eis.wb_taxi),
        shown("wb_mac_pct", |rt| {
            let station = rt.eis.sheet_result.current.fs;
            if rt.eis.editor.stage == 2 && station.is_finite() {
                sr20g6_core::wb::percent_mac(station)
            } else {
                -1.0
            }
        }),
        shown("wb_ete_hr", |rt| rt.eis.wb_ete),
        shown("wb_landing_fuel_lb", |rt| rt.eis.wb_landing_fuel),
        shown("wb_excess_lb", |rt| rt.eis.wb_excess),
        shown("wb_landing_lb", |rt| rt.eis.wb_landing),
        shown("wb_ramp_lb", |rt| rt.eis.wb_ramp),
        shown("wb_takeoff_lb", |rt| rt.eis.wb_takeoff),
        shown("cruise_valid", |rt| rt.flight.cruise_valid),
        shown("cruise_pct", |rt| rt.flight.cruise.power_pct),
        shown("cruise_ktas", |rt| rt.flight.cruise.ktas),
        shown("cruise_gph", |rt| rt.flight.cruise.gph),
        shown("climb_valid", |rt| rt.flight.climb_valid),
        shown("climb_kias", |rt| rt.flight.climb.kias),
        shown("climb_fpm", |rt| rt.flight.climb.fpm),
        shown("max_power_isa_gph", |rt| rt.flight.climb_flow),
        shown("pa_ft", |rt| rt.flight.pa),
        shown("oat_c", |rt| rt.flight.oat),
        shown("mass_lb", |rt| rt.flight.lb),
        shown("flaps_pct", |rt| rt.flight.flaps),
    ]
}

/// Bind one of the optional datarefs the plugin writes. A read-only one is
/// treated as missing.
fn bind_writable(sim: &dyn crate::sim::Sim, slot: &mut crate::sim::Ref) {
    if slot.bind(sim) && !slot.writable(sim) {
        slot.unbind();
    }
}

/// Plugin start: bind datarefs, list published values and commands.
/// `state_file` is where engine condition is kept. False refuses to load.
pub fn start(
    rt: &mut Runtime,
    state_file: PathBuf,
    board: &mut Board,
    commands: &mut Commands,
) -> bool {
    rt.flight.state_file = Some(state_file);
    let sim = rt.sim.clone();
    if let Err(name) = rt.refs.bind(&*sim) {
        sim.log(&format!("[SR20 G6] Missing {name}\n"));
        return false;
    }
    for field in fields() {
        let added = match field.write {
            Some(write) => board.writable(field.key, field.read, write),
            None => board.value(field.key, field.read),
        };
        if !added {
            return false;
        }
    }
    if !panel::start(rt, commands) {
        return false;
    }
    electrics::start(rt, board, commands);
    airframe::start(rt, board);
    if !study::start(rt, board, commands)
        || !breaker_panel::start(rt, commands)
        || !crate::sound::start(rt, board, commands)
    {
        return false;
    }
    bind_writable(&*sim, &mut rt.engine.wing.efficiency);
    bind_writable(&*sim, &mut rt.engine.intake_air.reference);
    bind_writable(&*sim, &mut rt.engine.windmill.friction);
    models::bind(rt);
    rt.instruments.available = instruments::bind(rt);
    if !rt.instruments.available {
        sim.log("[SR20 G6] Native airspeed calibration retained.\n");
    }
    sim.log(&format!(
        "[SR20 G6] Field Edition {}.{:02} loaded\n",
        VERSION / 100,
        VERSION % 100
    ));
    true
}

/// Plugin enable, before the frame loops and display pages are created:
/// forget the conflicts seen earlier so every correction gets a new try.
pub fn enable(rt: &mut Runtime) {
    conflict::rearm(rt);
}

/// Plugin disable, after the frame loops are destroyed.
pub fn disable(rt: &mut Runtime, host: &mut dyn Host) {
    rt.flight.warm_intake = WarmIntake::default();
    electrics::clear(rt);
    study::clear(rt);
    eis::stop(rt, host);
    rt.flight.have_sample = false;
    models::clear_stop(rt);
    release(rt);
    save(rt);
    rt.sim.show_window(Window::Log, false);
    breaker_panel::hide(rt);
}

/// Plugin stop, before datarefs, commands and windows are destroyed.
pub fn stop(rt: &mut Runtime, host: &mut dyn Host) {
    breaker_panel::stop(rt);
    study::stop(rt);
    electrics::stop(rt);
    eis::stop(rt, host);
    models::clear_stop(rt);
    release(rt);
    save(rt);
}

/// A message from the simulator itself. A new airport or a change of the
/// user's aircraft forgets the flight, hands everything back and saves.
pub fn message(rt: &mut Runtime, message: Message) {
    if matches!(
        message,
        Message::AirportLoaded
            | Message::PlaneUnloaded { user: true }
            | Message::PlaneLoaded { user: true }
    ) {
        electrics::clear(rt);
        study::clear(rt);
        rt.flight.engine_transients = Default::default();
        rt.flight.warm_intake = WarmIntake::default();
        models::clear_stop(rt);
        rt.engine.models.reset();
        eis::reset(rt);
        rt.eis.saved_plan = Default::default();
        rt.eis.startup = Default::default();
        rt.flight.have_sample = false;
        airframe::reset(rt);
        rt.flight.map_rests = 0.0;
        release(rt);
        save(rt);
        rt.flight.matched = 0.0;
        // A new aircraft or airport gives every correction a new try.
        conflict::rearm(rt);
        conflict::publish(rt);
    }
}
