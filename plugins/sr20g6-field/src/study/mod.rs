//! The systems window: ramp items, buses, guidance, engine log, braking log
//! and alerts.
//!
//! This is a simulator utility, separate from both displays, and it never
//! moves the pilot's controls. The ground checks read the simulator's own
//! failures and never clear one that is scheduled.
use crate::{
    board::Board,
    commands::{Action, Commands},
    electrics, engine,
    runtime::Runtime,
    sim::{Handle, Ref, Sim, Window},
};
use sr20g6_core::{
    alerts::{Alerts, Sample},
    braking::Recorder,
    elec::Breaker,
    num::{clamp, max, min},
    wb,
};

// Links the SDK through xplane-g1000's rasteriser, so it needs an
// XPLM_64.dll on PATH (the headless xphost-sdk one will do).
#[cfg(all(test, feature = "preview"))]
mod preview;
#[cfg(test)]
mod tests;
mod window;
pub use window::{TABS, apply, page};

/// Window width when first shown.
pub const W: i32 = 620;
/// Window height when first shown.
pub const H: i32 = 560;

/// The walkaround tab.
pub const RAMP: i32 = 0;
/// The electrical tab.
pub const PANEL: i32 = 1;
/// The flight guidance tab.
pub const MODES: i32 = 2;
/// The engine start tab.
pub const ENGINE: i32 = 3;
/// The braking tab.
pub const BRAKING: i32 = 4;
/// The alerts tab.
pub const ALERTS: i32 = 5;

/// Button that opens the braking tab. It sits after the older buttons so
/// their command positions stay the same.
const BRAKE_BUTTON: i32 = 21;

/// The window's commands: name after the prefix and description, in the
/// order of their positions.
pub const BUTTONS: [(&str, &str); 26] = [
    ("walkaround", "Inspect the parked aircraft"),
    ("electrical", "Electrical panel and simulated failures"),
    ("guidance", "Flight guidance history and speed references"),
    ("start_log", "Engine start and run-up observations"),
    ("sample_left", "Sample left wing"),
    ("sample_left_collector", "Sample left collector"),
    ("sample_right", "Sample right wing"),
    ("sample_right_collector", "Sample right collector"),
    ("sample_gascolator", "Sample gascolator for three seconds"),
    ("dipstick", "Check or reseat oil dipstick"),
    ("baggage", "Toggle baggage door while parked"),
    ("chocks", "Toggle chocks while parked"),
    ("inspect", "Check tire, brake and sensor failures"),
    (
        "intake_blockage",
        "Toggle partial intake blockage for ALT AIR practice",
    ),
    ("check_left", "Inspect left wing drain"),
    ("check_left_collector", "Inspect left collector drain"),
    ("check_right", "Inspect right wing drain"),
    ("check_right_collector", "Inspect right collector drain"),
    ("check_gascolator", "Inspect gascolator drain"),
    ("check_dipstick", "Inspect oil level"),
    ("check_inspect", "Inspect tires, brakes and sensors"),
    ("braking", "Landing roll and brake inputs"),
    ("alerts", "Systems alerts, standby barometer and cabin air"),
    ("co_test", "Toggle simulated CO sensor input"),
    ("brake_test", "Cycle simulated brake temperature input"),
    (
        "accessory",
        "Connect or disconnect simulated 36 W accessory",
    ),
];
const _: () = assert!(BUTTONS.len() == BRAKE_BUTTON as usize + 5);

/// One entry of the flight guidance history.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Event {
    /// Seconds since the flight began.
    pub secs: i32,
    /// Lateral mode code.
    pub lateral: i32,
    /// Vertical mode code.
    pub vertical_mode: i32,
    /// Course deviation source.
    pub source: i32,
    /// Flight director mode.
    pub fd: i32,
    /// Navigation status.
    pub nav: i32,
    /// Glideslope status.
    pub gs: i32,
    /// Vertical path status.
    pub path: i32,
    /// Waypoint sequencing mode.
    pub seq: i32,
}

/// What was seen of the engine start and run-up.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Log {
    /// Highest fuel flow while priming, US gal/h.
    pub prime_max: f64,
    /// Highest fuel pressure while priming, psi.
    pub max_psi: f64,
    /// Longest cranking, s.
    pub crank_max: f64,
    /// Seconds after the start until oil pressure showed, or -1.
    pub first_pressure: f64,
    /// Seconds the engine has run.
    pub running_s: f64,
    /// Speed on both magnetos.
    pub both: f64,
    /// Drop on the left and right magneto.
    pub drop: [f64; 2],
    /// Seconds the speed has been steady on both magnetos.
    pub stable_s: f64,
    /// Seconds on one magneto.
    pub single_s: f64,
    /// Smoothed speed on both magnetos.
    pub basis: f64,
    /// Smoothed speed on one magneto.
    pub filtered: f64,
    /// Seconds after the start until oil pressure reached 25 psi, or -1.
    pub pressure25: f64,
    /// Magneto being measured, or -1.
    pub side: i32,
    /// Whether the engine ran in the last frame.
    pub was_running: bool,
    /// Whether the engine has been looked at this flight.
    pub observed: bool,
    /// Whether the engine has run.
    pub started: bool,
    /// Whether each magneto drop has been measured.
    pub measured: [bool; 2],
    /// Whether the engine was already running when first seen.
    pub started_running: bool,
}

impl Default for Log {
    fn default() -> Self {
        Self {
            prime_max: 0.0,
            max_psi: 0.0,
            crank_max: 0.0,
            first_pressure: -1.0,
            running_s: 0.0,
            both: 0.0,
            drop: [0.0; 2],
            stable_s: 0.0,
            single_s: 0.0,
            basis: 0.0,
            filtered: 0.0,
            pressure25: -1.0,
            side: -1,
            was_running: false,
            observed: false,
            started: false,
            measured: [false; 2],
            started_running: false,
        }
    }
}

/// State of the systems window and what it tracks.
#[derive(Clone, Debug)]
pub struct State {
    /// Crew alert levels.
    pub alerts: Alerts,
    /// Pitot heat switch.
    pub pitot_switch: Ref,
    /// Parking brake.
    pub park_control: Ref,
    /// Gear drag force.
    pub wheel_drag: Ref,
    /// Air conditioning switch.
    pub cooling: Ref,
    /// The aircraft's cabin fan control, once it exists.
    pub fan_ref: Handle,
    /// The aircraft's cabin temperature control, once it exists.
    pub mix_ref: Handle,
    /// 1 while the CO sensor input is under test.
    pub co_test: f64,
    /// Brake temperature test input: 0 off, 1 caution, 2 warning.
    pub brake_test: f64,
    /// Cabin blower speed, 0 to 3.
    pub blower: f64,
    /// Heat valve opening, 0 to 1.
    pub hot_air: f64,
    /// Selected air outlet: panel, floor, split or defrost.
    pub outlet: f64,
    /// 1 while the air conditioner runs.
    pub aircon: f64,
    /// Whether the alert monitor has data.
    pub online: bool,
    /// The simulator's extra bus loads, shared with other plugins.
    pub supplemental: Ref,
    /// 1 while the 36 W accessory is plugged in.
    pub socket: f64,
    /// Extra load this window added to main bus 1 and 2, A.
    pub added: [f64; 2],
    /// Share of the airflow at the panel, floor, unused and defrost outlets.
    pub delivered: [f64; 4],
    /// The landing roll recorder.
    pub recorder: Recorder,
    /// Recorder phase, or -1 without wheel data.
    pub brake_phase: f64,
    /// Wheels on the ground.
    pub wheels: Ref,
    /// Tire skid ratios.
    pub skid: Ref,
    /// Left toe brake.
    pub left: Ref,
    /// Right toe brake.
    pub right: Ref,
    /// Tab shown.
    pub tab: i32,
    /// Fuel samples that found fuel.
    pub samples: f64,
    /// Of those, samples with water.
    pub contaminated: f64,
    /// Seconds the gascolator has been draining.
    pub draw_time: f64,
    /// 1 while the dipstick is out.
    pub dipstick: f64,
    /// 1 once the failure inspection has been run.
    pub inspection: f64,
    /// Best glide speed at this weight, KIAS, or 0.
    pub glide: f64,
    /// Manoeuvring speed at this weight, KIAS, or 0.
    pub maneuver: f64,
    /// Waypoint sequencing mode.
    pub sequence: f64,
    /// Guidance mode changes seen.
    pub transitions: f64,
    /// Fuel sample results: 0 unchecked, 1 clear, 2 water, 3 dry, 4 no sensor.
    pub cups: [i32; 5],
    /// Drain being sampled, or -1.
    pub draining: i32,
    /// Guidance mode changes, newest first.
    pub history: [Event; 7],
    /// Seconds since this flight began.
    pub elapsed: f64,
    /// Water in the fuel.
    pub water: Ref,
    /// Wheel chocks.
    pub chocks: Ref,
    /// Door positions.
    pub doors: Ref,
    /// Stall warning failure.
    pub warning: Ref,
    /// Nose tire failure.
    pub tire_n: Ref,
    /// Left tire failure.
    pub tire_l: Ref,
    /// Right tire failure.
    pub tire_r: Ref,
    /// Left brake failure.
    pub brake_l: Ref,
    /// Right brake failure.
    pub brake_r: Ref,
    /// Lateral guidance mode.
    pub lateral: Ref,
    /// Vertical guidance mode.
    pub pitchmode: Ref,
    /// Flight director mode.
    pub director: Ref,
    /// Navigation status.
    pub nav: Ref,
    /// Glideslope status.
    pub gs: Ref,
    /// Approach status.
    pub approach: Ref,
    /// Vertical path status.
    pub path: Ref,
    /// Course deviation source.
    pub source: Ref,
    /// Waypoint sequencing mode.
    pub sequencing: Ref,
    /// Autopilot servos.
    pub servos: Ref,
    /// Boost pump switch.
    pub boost: Ref,
    /// Ignition key.
    pub key: Ref,
    /// Alternator switches.
    pub generators: Ref,
    /// Navigator to or from.
    pub gps_flag: Ref,
    /// Navigator course deviation scale.
    pub gps_scale: Ref,
    /// The engine start and run-up record.
    pub eng: Log,
}

impl Default for State {
    fn default() -> Self {
        Self {
            alerts: Alerts::default(),
            pitot_switch: Ref::new("sim/cockpit2/ice/ice_pitot_heat_on_pilot"),
            park_control: Ref::new("sim/flightmodel/controls/parkbrake"),
            wheel_drag: Ref::new("sim/flightmodel/forces/faxil_gear"),
            cooling: Ref::new("sim/cockpit2/pressurization/actuators/air_cond_on"),
            fan_ref: Handle::NULL,
            mix_ref: Handle::NULL,
            co_test: 0.0,
            brake_test: 0.0,
            blower: 0.0,
            hot_air: 0.0,
            outlet: 0.0,
            aircon: 0.0,
            online: false,
            supplemental: Ref::new("sim/cockpit2/electrical/plugin_bus_load_amps"),
            socket: 1.0,
            added: [0.0; 2],
            delivered: [0.0; 4],
            recorder: Recorder::default(),
            brake_phase: 0.0,
            wheels: Ref::new("sim/flightmodel2/gear/on_ground"),
            skid: Ref::new("sim/flightmodel2/gear/tire_skid_ratio"),
            left: Ref::new("sim/cockpit2/controls/left_brake_ratio"),
            right: Ref::new("sim/cockpit2/controls/right_brake_ratio"),
            tab: RAMP,
            samples: 0.0,
            contaminated: 0.0,
            draw_time: 0.0,
            dipstick: 0.0,
            inspection: 0.0,
            glide: 0.0,
            maneuver: 0.0,
            sequence: 0.0,
            transitions: 0.0,
            cups: [0; 5],
            draining: -1,
            history: [Event::default(); 7],
            elapsed: 0.0,
            water: Ref::new("sim/operation/failures/rel_fuel_water"),
            chocks: Ref::new("sim/flightmodel2/gear/is_chocked"),
            doors: Ref::new("sim/cockpit2/switches/door_open_ratio"),
            warning: Ref::new("sim/operation/failures/rel_stall_warn"),
            tire_n: Ref::new("sim/operation/failures/rel_tire1"),
            tire_l: Ref::new("sim/operation/failures/rel_tire2"),
            tire_r: Ref::new("sim/operation/failures/rel_tire3"),
            brake_l: Ref::new("sim/operation/failures/rel_lbrakes"),
            brake_r: Ref::new("sim/operation/failures/rel_rbrakes"),
            lateral: Ref::new("sim/cockpit2/autopilot/heading_mode"),
            pitchmode: Ref::new("sim/cockpit2/autopilot/altitude_mode"),
            director: Ref::new("sim/cockpit2/autopilot/flight_director_mode"),
            nav: Ref::new("sim/cockpit2/autopilot/nav_status"),
            gs: Ref::new("sim/cockpit2/autopilot/glideslope_status"),
            approach: Ref::new("sim/cockpit2/autopilot/approach_status"),
            path: Ref::new("sim/cockpit2/autopilot/vnav_status"),
            source: Ref::new("sim/cockpit2/radios/actuators/HSI_source_select_pilot"),
            sequencing: Ref::new("sim/cockpit/radios/gps_sequencing"),
            servos: Ref::new("sim/cockpit2/autopilot/servos_on"),
            boost: Ref::new("sim/cockpit2/engine/actuators/fuel_pump_on"),
            key: Ref::new("sim/cockpit2/engine/actuators/ignition_key"),
            generators: Ref::new("sim/cockpit2/electrical/generator_on"),
            gps_flag: Ref::new("sim/cockpit/radios/gps_fromto"),
            gps_scale: Ref::new("sim/cockpit/radios/gps_cdi_sensitivity"),
            eng: Log::default(),
        }
    }
}

/// A dataref's integer value, or -1 when it does not exist.
fn value(sim: &dyn Sim, data: &Ref) -> i32 {
    if data.bound() { data.integer(sim) } else { -1 }
}

/// One integer element of an array dataref, or -1 when it cannot be read.
fn element(sim: &dyn Sim, data: &Ref, index: i32) -> i32 {
    let mut v = [-1];
    if data.bound() && sim.get_vi(data.handle, index, &mut v) == 1 {
        v[0]
    } else {
        -1
    }
}

/// Number of chocked wheels, or -1 when it cannot be read.
fn chocked(rt: &Runtime) -> i32 {
    let mut n = [0; 3];
    let chocks = &rt.study.chocks;
    if !chocks.bound() || rt.sim.get_vi(chocks.handle, 0, &mut n) != 3 {
        return -1;
    }
    n[0] + n[1] + n[2]
}

/// Baggage door opening, or -1 when it cannot be read.
fn cargo(rt: &Runtime) -> f32 {
    let mut v = [0.0_f32];
    let doors = &rt.study.doors;
    if doors.bound() && rt.sim.get_vf(doors.handle, 2, &mut v) == 1 {
        v[0]
    } else {
        -1.0
    }
}

/// Set this window's share of one bus's extra load. The simulator's extra
/// load is shared with other plugins, so only a slot that is idle or still
/// holds what this window wrote is used, and a slot someone else changed is
/// given up without writing to it.
pub fn set_load(rt: &mut Runtime, index: i32, requested: f32) {
    let sim = rt.sim.clone();
    let supplemental = rt.study.supplemental;
    if !supplemental.bound() || !sim.can_write(supplemental.handle) {
        return;
    }
    let mut current = [0.0_f32];
    if sim.get_vf(supplemental.handle, index, &mut current) != 1 {
        return;
    }
    let current = current[0];
    let added = &mut rt.study.added[index as usize];
    if f64::from(current) != *added {
        *added = 0.0;
        if current != 0.0 {
            return;
        }
    }
    if current != requested {
        sim.set_vf(supplemental.handle, index, &[requested]);
        *added = f64::from(requested);
    }
}

/// Remove the extra electrical loads the window added.
pub fn release_loads(rt: &mut Runtime) {
    if rt.study.added[0] != 0.0 {
        set_load(rt, 0, 0.0);
    }
    if rt.study.added[1] != 0.0 {
        set_load(rt, 1, 0.0);
    }
}

/// Load the multifunction display and the accessory on the buses, and share
/// out the cabin airflow.
pub fn equipment(rt: &mut Runtime, main1: bool, main2: bool) {
    // The display's A input is on main bus 1 and its B input on main bus 2;
    // it draws through one only. An example 36 W portable device charges on
    // main bus 3 until it is unplugged in the window.
    let sim = rt.sim.clone();
    let screen = rt.eis.registered != 0.0
        && rt.eis.efis.integer(&*sim) != 6
        && rt.eis.mfd_fail.integer(&*sim) != 6;
    let mfd_w = if screen {
        if rt.flight.oat <= -15.0 { 53.2 } else { 25.2 }
    } else {
        0.0
    };
    let outlet_w = if rt.study.socket != 0.0 { 36.0 } else { 0.0 };
    let extra = if rt.study.blower > 1.0 {
        (rt.study.blower - 1.0) * 2.0
    } else {
        0.0
    };
    let first = if main1 {
        ((mfd_w + outlet_w) / rt.electrics.volts[0] + extra) as f32
    } else {
        0.0
    };
    set_load(rt, 0, first);
    let second = if !main1 && main2 {
        (mfd_w / rt.electrics.volts[1]) as f32
    } else {
        0.0
    };
    set_load(rt, 1, second);
    let study = &mut rt.study;
    study.delivered = [0.0; 4];
    // Shares of the selected flow only: no cabin temperature or demisting
    // is modelled.
    if study.outlet == 2.0 {
        study.delivered[0] = study.blower / 9.0;
        study.delivered[1] = study.delivered[0];
        study.delivered[3] = study.delivered[0];
    } else {
        study.delivered[study.outlet as i32 as usize] = study.blower / 3.0;
    }
}

/// Feed the landing roll recorder one sample.
pub fn wheel_sample(rt: &mut Runtime, dt: f64) {
    let sim = rt.sim.clone();
    let study = &mut rt.study;
    let mut contact = [0_i32; 2];
    let mut ratio = [0.0_f32; 2];
    if !study.wheels.bound()
        || !study.skid.bound()
        || !study.left.bound()
        || !study.right.bound()
        || sim.get_vi(study.wheels.handle, 1, &mut contact) != 2
        || sim.get_vf(study.skid.handle, 1, &mut ratio) != 2
    {
        study.recorder.reset();
        study.brake_phase = -1.0;
        return;
    }
    study.recorder.step(
        dt,
        f64::from(rt.refs.groundspeed.scalar(&*sim)),
        contact[0] != 0 || contact[1] != 0,
        f64::from(study.left.scalar(&*sim)),
        f64::from(study.right.scalar(&*sim)),
        f64::from(max(ratio[0], ratio[1])),
    );
    study.brake_phase = f64::from(study.recorder.phase as i32);
}

/// Follow the engine start, the oil pressure rise and the magneto check.
pub fn engine_events(rt: &mut Runtime, dt: f64) {
    let sim = rt.sim.clone();
    let flight = &rt.flight;
    let eis = &rt.eis;
    let eng = &mut rt.study.eng;
    if !eng.observed {
        eng.started_running = flight.running != 0.0;
        eng.observed = true;
    }
    if flight.running == 0.0 {
        if eng.was_running {
            *eng = Log::default();
            eng.observed = true;
        }
        if flight.park != 0.0 && element(&*sim, &rt.study.boost, 0) > 0 {
            eng.prime_max = max(eng.prime_max, flight.gph);
            eng.max_psi = max(eng.max_psi, flight.fuel_pressure);
        }
    } else {
        eng.started = true;
        eng.running_s += dt;
        if eis.registered != 0.0 && !eis.bad_gea && !eis.bad_oil_p && eis.oil_psi.is_finite() {
            if eng.first_pressure < 0.0 && eis.oil_psi > 1.0 {
                eng.first_pressure = eng.running_s;
            }
            if eng.pressure25 < 0.0 && eis.oil_psi >= 25.0 {
                eng.pressure25 = eng.running_s;
            }
        }
        let pos = element(&*sim, &rt.study.key, 0);
        let rpm = flight.rpm;
        let ground = rt.refs.on_ground.integer(&*sim) != 0
            && rt.refs.groundspeed.scalar(&*sim).abs() < 0.25
            && rpm > 1150.0;
        if ground && pos == 3 {
            eng.side = -1;
            if eng.stable_s == 0.0 || (eng.basis - rpm).abs() > 30.0 {
                eng.stable_s = 0.0;
                eng.basis = rpm;
            }
            eng.basis += (rpm - eng.basis) * min(1.0, dt * 3.0);
            eng.stable_s += dt;
            if eng.stable_s >= 1.0 {
                eng.both = eng.basis;
            }
        } else if ground && (pos == 1 || pos == 2) {
            // This aircraft's key reports the right magneto as 1 and the
            // left as 2.
            let i = 2 - pos;
            if eng.side != i {
                eng.side = if eng.stable_s >= 1.0 { i } else { -1 };
                eng.measured[i as usize] = false;
                eng.stable_s = 0.0;
                eng.single_s = 0.0;
                eng.filtered = rpm;
            }
            if eng.side == i {
                eng.filtered += (rpm - eng.filtered) * min(1.0, dt * 3.0);
                eng.single_s += dt;
                if eng.single_s >= 1.5 {
                    eng.measured[i as usize] = true;
                    eng.drop[i as usize] = eng.both - eng.filtered;
                }
            }
        } else {
            eng.side = -1;
            eng.stable_s = 0.0;
        }
    }
    if flight.engine_transients.was_cranking {
        eng.crank_max = max(eng.crank_max, flight.engine_transients.crank_s);
    }
    eng.was_running = flight.running != 0.0;
}

/// Forget this flight.
pub fn clear(rt: &mut Runtime) {
    rt.flight.restricted = 0.0;
    rt.flight.bypassed = 0.0;
    release_loads(rt);
    let study = &mut rt.study;
    study.alerts = Alerts::default();
    study.co_test = 0.0;
    study.brake_test = 0.0;
    study.blower = 0.0;
    study.hot_air = 0.0;
    study.aircon = 0.0;
    study.outlet = 0.0;
    study.online = false;
    study.fan_ref = Handle::NULL;
    study.mix_ref = Handle::NULL;
    rt.flight.air_knob = Handle::NULL;
    study.samples = 0.0;
    study.contaminated = 0.0;
    study.draw_time = 0.0;
    study.dipstick = 0.0;
    study.inspection = 0.0;
    study.transitions = 0.0;
    study.elapsed = 0.0;
    study.glide = 0.0;
    study.maneuver = 0.0;
    study.sequence = 0.0;
    study.recorder.reset();
    study.brake_phase = 0.0;
    study.draining = -1;
    study.eng = Log::default();
    study.cups = [0; 5];
    study.history = [Event::default(); 7];
    crate::cas::clear(rt);
    rt.sim.show_window(Window::Systems, false);
}

/// Record the result of one fuel sample: 0 to 3 the drains, 4 the
/// gascolator.
pub fn sample_cup(rt: &mut Runtime, i: i32) {
    let sim = rt.sim.clone();
    let fuel_gal = rt.flight.fuel_gal;
    let study = &mut rt.study;
    let qty = if i < 2 {
        fuel_gal[0]
    } else if i < 4 {
        fuel_gal[1]
    } else {
        fuel_gal[0] + fuel_gal[1]
    };
    study.cups[i as usize] = if qty < 0.001 {
        3
    } else if !study.water.bound() {
        4
    } else if study.water.integer(&*sim) == 6 {
        2
    } else {
        1
    };
    study.samples = 0.0;
    study.contaminated = 0.0;
    for v in study.cups {
        if v == 1 || v == 2 {
            study.samples += 1.0;
        }
        if v == 2 {
            study.contaminated += 1.0;
        }
    }
}

/// Advance the tracked items by one frame.
pub fn step(rt: &mut Runtime, dt: f64) {
    let sim = rt.sim.clone();
    rt.study.elapsed += dt;
    // The aircraft's own cabin controls appear only after its plugins start.
    if rt.study.fan_ref.is_null() {
        rt.study.fan_ref = sim.find("laminar/sr22/climate_fan_speed");
    }
    if rt.study.mix_ref.is_null() {
        rt.study.mix_ref = sim.find("laminar/sr22/temp_control");
    }
    let ready = rt.electrics.ready != 0.0;
    let powered = ready && rt.electrics.volts[1] > 12.0;
    // POH 7-65: the fan is on A/C bus 2 and its controls on main bus 1.
    let cabin_power =
        electrics::fed(rt, Breaker::CabinFan) && electrics::fed(rt, Breaker::CabinAir);
    rt.study.blower = if cabin_power && !rt.study.fan_ref.is_null() {
        f64::from(clamp(sim.get_f(rt.study.fan_ref), 0.0, 3.0))
    } else {
        0.0
    };
    let aircon = rt.study.blower > 0.0
        && value(&*sim, &rt.study.cooling) == 1
        && rt.flight.running != 0.0
        && electrics::fed(rt, Breaker::AcCond)
        && electrics::fed(rt, Breaker::AcCompr);
    rt.study.aircon = crate::flight::num(aircon);
    rt.study.hot_air =
        if rt.study.blower > 0.0 && !rt.study.mix_ref.is_null() && rt.study.aircon == 0.0 {
            f64::from(clamp(sim.get_f(rt.study.mix_ref), 0.0, 1.0))
        } else {
            0.0
        };
    rt.electrics.accessory = rt.study.socket;
    equipment(rt, ready && rt.electrics.volts[0] > 12.0, powered);
    rt.study.online = ready && rt.eis.registered != 0.0 && !rt.eis.bad_gea;
    let heat_alive = electrics::pitot_heat(rt);
    let flight = &rt.flight;
    let refs = &rt.refs;
    let eis = &rt.eis;
    let study = &mut rt.study;
    if study.wheel_drag.bound() && study.left.bound() && study.right.bound() {
        study.alerts.wheel(
            dt,
            flight.oat * 1.8 + 32.0,
            f64::from(refs.groundspeed.scalar(&*sim)),
            f64::from(study.wheel_drag.scalar(&*sim)),
            f64::from(study.left.scalar(&*sim)),
            f64::from(study.right.scalar(&*sim)),
            refs.on_ground.integer(&*sim) != 0,
        );
    }
    let brake_f = if study.brake_test == 2.0 {
        300.0
    } else if study.brake_test == 1.0 {
        280.0
    } else {
        study.alerts.brake_f
    };
    // Each alert reads only its own sensors: a lost sensor drops that alert
    // and leaves the others (audit findings 22 and 23). Oil pressure is read
    // whether or not the engine runs, so the warning shows before start.
    let lost = |gone: bool, v: f64| if ready && !gone { v } else { f64::NAN };
    let engine_data = eis.registered != 0.0 && !eis.bad_gea;
    let sample = Sample {
        heat_on: ready && value(&*sim, &study.pitot_switch) == 1,
        heat_power: heat_alive,
        oat_c: lost(eis.bad_oat, flight.oat),
        kias: lost(eis.bad_adc, flight.ias),
        flap_pct: lost(false, flight.flaps),
        starter_s: if ready && engine_data && flight.cranking {
            flight.engine_transients.crank_s
        } else {
            0.0
        },
        parked: lost(
            !study.park_control.bound(),
            crate::flight::num(study.park_control.scalar(&*sim) > 0.05),
        ),
        oil_psi: lost(!engine_data || eis.bad_oil_p, eis.oil_psi),
        rpm: lost(!engine_data || eis.bad_rpm, flight.rpm),
        brake_f: lost(false, brake_f),
        co_ppm: lost(false, if study.co_test != 0.0 { 60.0 } else { 0.0 }),
    };
    study.alerts.update(dt, &sample);
    wheel_sample(rt, dt);
    engine_events(rt, dt);
    crate::cas::step(rt, dt);
    let study = &mut rt.study;
    if rt.flight.park == 0.0 {
        study.draining = -1;
        study.draw_time = 0.0;
        study.dipstick = 0.0;
    }
    if study.draining >= 0 {
        study.draw_time += dt;
        if study.draw_time >= 3.0 {
            let cup = study.draining;
            sample_cup(rt, cup);
            rt.study.draining = -1;
            rt.study.draw_time = 0.0;
        }
    }
    let gross = (rt.flight.lb * 1000.0).round() / 1000.0;
    let bg = wb::glide_kias(gross);
    let vo = wb::maneuver_kias(gross);
    let study = &mut rt.study;
    study.glide = if bg.is_finite() { bg } else { 0.0 };
    study.maneuver = if vo.is_finite() { vo } else { 0.0 };
    study.sequence = f64::from(value(&*sim, &study.sequencing));
    let e = Event {
        secs: study.elapsed as i32,
        lateral: value(&*sim, &study.lateral),
        vertical_mode: value(&*sim, &study.pitchmode),
        source: value(&*sim, &study.source),
        fd: value(&*sim, &study.director),
        nav: value(&*sim, &study.nav),
        gs: value(&*sim, &study.gs),
        path: value(&*sim, &study.path),
        seq: value(&*sim, &study.sequencing),
    };
    let a = study.history[0];
    if study.transitions == 0.0
        || a.lateral != e.lateral
        || a.vertical_mode != e.vertical_mode
        || a.source != e.source
        || a.fd != e.fd
        || a.nav != e.nav
        || a.gs != e.gs
        || a.path != e.path
        || a.seq != e.seq
    {
        study.history.copy_within(0..6, 1);
        study.history[0] = e;
        study.transitions += 1.0;
    }
}

/// Whether the plugin is on, flying this aircraft and not in replay.
fn flying(rt: &Runtime) -> bool {
    rt.flight.enabled != 0.0
        && rt.flight.matched != 0.0
        && engine::matches(rt)
        && rt.refs.replay.integer(&*rt.sim) == 0
}

/// Whether the plugin is driving the aircraft and the simulator runs.
fn live(rt: &Runtime) -> bool {
    rt.flight.active != 0.0 && rt.refs.paused.integer(&*rt.sim) == 0
}

/// Whether window clicks that change the aircraft are refused.
fn click_blocked(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    rt.flight.active == 0.0
        || rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || rt.refs.paused.integer(sim) != 0
        || rt.refs.replay.integer(sim) != 0
        || !engine::matches(rt)
}

/// Whether the aircraft is parked, still and stopped with the simulator
/// running: what the walkaround items need.
fn parked_still(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let refused = !live(rt)
        || rt.flight.park == 0.0
        || element(sim, &rt.refs.ignition, 0) != 0
        || rt.refs.on_ground.integer(sim) == 0
        || (f64::from(rt.refs.tach.first(sim)) * 9.549296586).abs() >= 1.0
        || rt.refs.groundspeed.scalar(sim).abs() >= 0.25;
    !refused
}

/// Carry out one of the window's buttons, by position.
pub fn operate(rt: &mut Runtime, mut n: i32) {
    if !flying(rt) {
        return;
    }
    let sim = rt.sim.clone();
    if n == 25 {
        if live(rt) {
            rt.study.socket = if rt.study.socket != 0.0 { 0.0 } else { 1.0 };
        }
        return;
    }
    if n == 23 || n == 24 {
        if live(rt) {
            if n == 23 {
                rt.study.co_test = if rt.study.co_test != 0.0 { 0.0 } else { 1.0 };
            } else {
                rt.study.brake_test = (rt.study.brake_test + 1.0) % 3.0;
            }
        }
        return;
    }
    if n < BRAKING || n == BRAKE_BUTTON || n == 22 {
        if n == BRAKE_BUTTON {
            n = BRAKING;
        }
        if n == 22 {
            n = ALERTS;
        }
        let show = !sim.window_visible(Window::Systems) || rt.study.tab != n;
        rt.study.tab = n;
        sim.show_window(Window::Systems, show);
        return;
    }
    if n == 13 {
        if !live(rt) {
            return;
        }
        if rt.flight.restricted != 0.0 {
            rt.flight.restricted = 0.0;
            rt.flight.bypassed = 0.0;
            return;
        }
        rt.flight.air_knob = sim.find("laminar/sr22/alt_air_pull");
        if !rt.flight.air_knob.is_null() {
            rt.flight.restricted = 1.0;
        }
        return;
    }
    if !parked_still(rt) {
        return;
    }
    // The cockpit click spots use their own commands, which bring the
    // result up at once. The older commands, bound to hardware, leave the
    // window alone.
    if (14..=20).contains(&n) {
        rt.study.tab = RAMP;
        sim.show_window(Window::Systems, true);
        n = if n == 20 { 12 } else { n - 10 };
    }
    if (4..8).contains(&n) {
        sample_cup(rt, n - 4);
    } else if n == 8 && rt.study.draining < 0 {
        rt.study.draining = 4;
        rt.study.draw_time = 0.0;
    } else if n == 9 {
        rt.study.dipstick = if rt.study.dipstick == 0.0 { 1.0 } else { 0.0 };
    } else if n == 10 || n == 11 {
        let cmd = sim.find_command(if n == 10 {
            "sim/flight_controls/door_toggle_3"
        } else {
            "sim/flight_controls/toggle_chocks"
        });
        if !cmd.is_null() {
            sim.command_once(cmd);
        }
    } else if n == 12 {
        rt.study.inspection = 1.0;
    }
}

/// One of the window's commands was pressed, by position in its list.
pub fn dispatch(rt: &mut Runtime, index: usize) {
    if index == crate::cas::BUTTON {
        crate::cas::press(rt);
        return;
    }
    operate(rt, index as i32);
}

/// Plugin stop.
pub fn stop(rt: &mut Runtime) {
    clear(rt);
}

/// Bind datarefs and list the published values and commands. False refuses
/// to load.
pub fn start(rt: &mut Runtime, board: &mut Board, commands: &mut Commands) -> bool {
    let sim = rt.sim.clone();
    let s = &mut rt.study;
    for data in [
        &mut s.supplemental,
        &mut s.pitot_switch,
        &mut s.park_control,
        &mut s.wheel_drag,
        &mut s.cooling,
        &mut s.wheels,
        &mut s.skid,
        &mut s.left,
        &mut s.right,
        &mut s.water,
        &mut s.chocks,
        &mut s.doors,
        &mut s.warning,
        &mut s.tire_n,
        &mut s.tire_l,
        &mut s.tire_r,
        &mut s.brake_l,
        &mut s.brake_r,
        &mut s.lateral,
        &mut s.pitchmode,
        &mut s.director,
        &mut s.nav,
        &mut s.gs,
        &mut s.approach,
        &mut s.path,
        &mut s.source,
        &mut s.sequencing,
        &mut s.servos,
        &mut s.boost,
        &mut s.key,
        &mut s.generators,
        &mut s.gps_flag,
        &mut s.gps_scale,
    ] {
        data.bind(&*sim);
    }
    for (i, (key, description)) in BUTTONS.iter().enumerate() {
        let i32_index = i as i32;
        let menu = i32_index < BRAKING || i32_index == BRAKE_BUTTON || i32_index == 22;
        commands.add(key, description, Action::Study(i), menu);
    }
    board.value("accessory_connected", |rt| rt.study.socket)
        && board.value("m1_extra_a", |rt| rt.study.added[0])
        && board.value("m2_extra_a", |rt| rt.study.added[1])
        && board.value("pitot_fail", |rt| rt.study.alerts.heat)
        && board.value("pitot_required", |rt| rt.study.alerts.required)
        && board.value("flaps_overspeed", |rt| rt.study.alerts.overspeed)
        && board.value("start_engaged", |rt| rt.study.alerts.starter)
        && board.value("oil_pressure_alert", |rt| rt.study.alerts.oil)
        && board.value("park_brake_alert", |rt| rt.study.alerts.park)
        && board.value("brake_temp_alert", |rt| rt.study.alerts.brake)
        && board.value("co_alert", |rt| rt.study.alerts.co)
        && board.value("cabin_blower", |rt| rt.study.blower)
        && board.value("cabin_outlet", |rt| rt.study.outlet)
        && board.value("hot_air_ratio", |rt| rt.study.hot_air)
        && board.value("cabin_ac", |rt| rt.study.aircon)
        && board.value("sample_count", |rt| rt.study.samples)
        && board.value("water_samples", |rt| rt.study.contaminated)
        && board.value("gascolator_seconds", |rt| rt.study.draw_time)
        && board.value("dipstick_out", |rt| rt.study.dipstick)
        && board.value("inspected", |rt| rt.study.inspection)
        && board.value("glide_kias", |rt| rt.study.glide)
        && board.value("maneuver_kias", |rt| rt.study.maneuver)
        && board.value("mode_changes", |rt| rt.study.transitions)
        && board.value("intake_restricted", |rt| rt.flight.restricted)
        && board.value("intake_bypassed", |rt| rt.flight.bypassed)
        && board.value("brake_phase", |rt| rt.study.brake_phase)
        && board.value("brake_roll_ft", |rt| rt.study.recorder.roll_ft)
        && board.value("brake_decel_mps2", |rt| rt.study.recorder.decel_mps2)
        && board.value("brake_peak", |rt| rt.study.recorder.peak_brake)
        && board.value("brake_skid", |rt| rt.study.recorder.peak_skid)
        && board.value("oil_25_seconds", |rt| rt.study.eng.pressure25)
        && crate::cas::start(rt, board, commands)
}
