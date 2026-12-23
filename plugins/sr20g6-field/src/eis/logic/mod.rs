//! Display page logic: sampling, page tracking, keys, fuel entry and weight
//! and balance.
use super::Backup;
use crate::{
    cas, engine,
    flight::{LB_PER_KG, num},
    runtime::Runtime,
    sim::Sim,
};
use sr20g6_core::{
    eis::{Assist, View, data, layout, powered, valid_speed},
    num::max,
    oil::cold_pressure,
    wb::{
        self,
        route::{self, Fix, Forecast},
    },
};

/// Metres per second to knots.
const KNOTS_PER_MPS: f64 = 1.94384449;
/// The pilot's primary flight plan.
const PILOT_PRIMARY: i32 = 0;
/// The pilot's approach plan.
const PILOT_APPROACH: i32 = 2;

/// Number of display keys the plugin listens to.
const PFD_FIRST: usize = 38;
pub const KEY_COUNT: usize = PFD_FIRST + 18;

/// X1000 does not export its current softkey row. Follow only the PFD
/// menus whose first key can be mistaken for ENGINE. Both displays keep
/// their native PFD row through a display backup transition.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
enum Native {
    #[default]
    Root,
    Inset,
    Sensor,
    Pfd,
    PfdChild,
    Xpdr,
    Code(u8),
}

impl Native {
    fn press(self, code: i32) -> Self {
        use Native::*;
        match (self, code) {
            (Root, 2) => Inset,
            (Root, 3) => Sensor,
            (Root, 4) => Pfd,
            (Root, 8) => Xpdr,
            (Inset, 1) => Root,           // OFF
            (Pfd, 1 | 3 | 9) => PfdChild, // SYN VIS, WIND, ALT UNIT
            (Xpdr, 8) => Code(0),
            (Code(3), 1..=8) => Root,
            (Code(n), 1..=8) => Code(n + 1),
            (Code(n), 10) => Code(n.saturating_sub(1)),
            (Code(_), 11) => Xpdr,
            (PfdChild, 11) => Pfd,
            (_, 11) => Root,
            // The dedicated CLR bezel key does not act as BACK.
            _ => self,
        }
    }
}

/// State owned by the page logic that the drawing code does not read.
#[derive(Clone, Debug)]
pub struct Extra {
    /// For each key, whether its current press is kept from the simulator.
    pub consumed: [bool; KEY_COUNT],
    /// The simulator owns a lower softkey row such as INSET or XPDR.
    native: [Native; 2],
    /// Include keys passed on to X-Plane, not just those we consume.
    pilot_held: u32,
    /// If a PFD key was used outside the observed rows, wait for a
    /// new flight or display boot before initiating native commands.
    uncertain: bool,
}

impl Default for Extra {
    fn default() -> Self {
        Self {
            consumed: [false; KEY_COUNT],
            native: [Native::Root; 2],
            pilot_held: 0,
            uncertain: false,
        }
    }
}

/// A display key the plugin listens to.
#[derive(Clone, Copy, Debug)]
pub struct KeySpec {
    /// The simulator command.
    pub command: &'static str,
    /// Code of a keypad key, or 0 for a bezel key.
    pub gcu_code: i32,
}

const fn bezel(command: &'static str) -> KeySpec {
    KeySpec {
        command,
        gcu_code: 0,
    }
}

const fn keypad(command: &'static str, gcu_code: i32) -> KeySpec {
    KeySpec { command, gcu_code }
}

/// Every key, in the order the bezel keys are numbered.
pub const KEYS: &[KeySpec] = &[
    bezel("sim/GPS/g1000n3_softkey1"),
    bezel("sim/GPS/g1000n3_softkey2"),
    bezel("sim/GPS/g1000n3_softkey3"),
    bezel("sim/GPS/g1000n3_softkey4"),
    bezel("sim/GPS/g1000n3_softkey5"),
    bezel("sim/GPS/g1000n3_softkey6"),
    bezel("sim/GPS/g1000n3_softkey7"),
    bezel("sim/GPS/g1000n3_softkey8"),
    bezel("sim/GPS/g1000n3_softkey9"),
    bezel("sim/GPS/g1000n3_softkey10"),
    bezel("sim/GPS/g1000n3_softkey11"),
    bezel("sim/GPS/g1000n3_softkey12"),
    bezel("sim/GPS/g1000n3_fms_inner_up"),
    bezel("sim/GPS/g1000n3_fms_inner_down"),
    bezel("sim/GPS/g1000n3_fms_outer_up"),
    bezel("sim/GPS/g1000n3_fms_outer_down"),
    bezel("sim/GPS/g1000n3_ent"),
    bezel("sim/GPS/g1000n3_clr"),
    bezel("sim/GPS/g1000n3_cursor"),
    keypad("sim/GPS/gcu478/0", 20),
    keypad("sim/GPS/gcu478/1", 21),
    keypad("sim/GPS/gcu478/2", 22),
    keypad("sim/GPS/gcu478/3", 23),
    keypad("sim/GPS/gcu478/4", 24),
    keypad("sim/GPS/gcu478/5", 25),
    keypad("sim/GPS/gcu478/6", 26),
    keypad("sim/GPS/gcu478/7", 27),
    keypad("sim/GPS/gcu478/8", 28),
    keypad("sim/GPS/gcu478/9", 29),
    keypad("sim/GPS/gcu478/dot", 30),
    keypad("sim/GPS/gcu478/bksp", 31),
    keypad("sim/GPS/gcu478/cursor", 19),
    keypad("sim/GPS/gcu478/ent", 17),
    keypad("sim/GPS/gcu478/clr", 18),
    keypad("sim/GPS/gcu478/inner_up", 13),
    keypad("sim/GPS/gcu478/inner_down", 14),
    keypad("sim/GPS/gcu478/outer_up", 15),
    keypad("sim/GPS/gcu478/outer_down", 16),
    bezel("sim/GPS/g1000n1_softkey1"),
    bezel("sim/GPS/g1000n1_softkey2"),
    bezel("sim/GPS/g1000n1_softkey3"),
    bezel("sim/GPS/g1000n1_softkey4"),
    bezel("sim/GPS/g1000n1_softkey5"),
    bezel("sim/GPS/g1000n1_softkey6"),
    bezel("sim/GPS/g1000n1_softkey7"),
    bezel("sim/GPS/g1000n1_softkey8"),
    bezel("sim/GPS/g1000n1_softkey9"),
    bezel("sim/GPS/g1000n1_softkey10"),
    bezel("sim/GPS/g1000n1_softkey11"),
    bezel(cas::SOFTKEY),
    bezel(cas::KNOB[2].0),
    bezel(cas::KNOB[3].0),
    bezel(cas::KNOB[0].0),
    bezel(cas::KNOB[1].0),
    bezel("sim/GPS/g1000n1_ent"),
    bezel("sim/GPS/g1000n1_clr"),
];

const _: () = assert!(KEYS.len() == KEY_COUNT);

/// Where a key press stands.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum KeyPhase {
    /// The key went down.
    Begin,
    /// The key is held.
    Continue,
    /// The key came up.
    End,
}

/// What the page logic needs created in the simulator.
pub trait Host {
    /// Create the display font and the two display overlays. False when the
    /// simulator cannot.
    fn graphics(&mut self) -> bool;
    /// Destroy them.
    fn release_graphics(&mut self);
    /// Listen to `KEYS[index]` ahead of the simulator. False when the
    /// simulator has no such command.
    fn intercept(&mut self, index: usize) -> bool;
    /// Stop listening to every key.
    fn release_keys(&mut self);
}

/// Text of a NUL-terminated byte buffer.
fn text(bytes: &[u8]) -> String {
    let end = bytes
        .iter()
        .position(|&byte| byte == 0)
        .unwrap_or(bytes.len());
    String::from_utf8_lossy(&bytes[..end]).into_owned()
}

/// The only native MFD page with the annunciator-test key. Read the
/// display again on key down so a stale draw cannot consume the key.
pub(crate) fn system_status(rt: &Runtime, view: View) -> bool {
    let e = &rt.eis;
    if view != View::Compact || e.editor.stage != 0 || e.overlay.integer(&*rt.sim) != 0 {
        return false;
    }
    let mut title = [0; 64];
    rt.sim.get_b(e.page.handle, 0, &mut title) > 0 && text(&title) == "AUX - SYSTEM STATUS"
}

/// The page the editor belongs on.
fn editor_view(rt: &Runtime) -> View {
    if rt.eis.editor.from_map {
        View::Compact
    } else {
        View::Engine
    }
}

/// Take the payload stations from the simulator into the kept loading.
pub fn import_plan(rt: &mut Runtime) {
    let mut weights = [0.0_f32; 3];
    if rt.sim.get_vf(rt.eis.stations.handle, 0, &mut weights) != 3 {
        rt.eis.saved_plan.valid = false;
        return;
    }
    // Ignore sub-hundredth pound noise from the simulator's kg conversion.
    let lb_value = |kg: f32| {
        let pounds = f64::from(kg) * LB_PER_KG;
        if (pounds - pounds.round()).abs() < 0.01 {
            pounds.round()
        } else {
            pounds
        }
    };
    rt.eis.saved_plan.import(
        lb_value(weights[0]),
        lb_value(weights[1]),
        lb_value(weights[2]),
    );
}

/// Recompute the weight-and-balance sheet and its published figures.
pub fn update_wb(rt: &mut Runtime) {
    let e = &mut rt.eis;
    e.wb_field = f64::from(e.editor.field);
    e.wb_zoom = num(e.editor.zoom);
    let plan = if e.editor.stage != 0 {
        e.editor.plan
    } else {
        e.saved_plan
    };
    e.wb_pilot = plan.load[0];
    e.wb_reserve = plan.reserve_gal();
    e.wb_taxi = plan.taxi_lb;
    if e.editor.stage != 2 {
        e.wb_ete = -1.0;
        e.wb_estimated = 0.0;
        e.wb_zfw = 0.0;
        e.wb_station = 0.0;
        e.wb_current = 0.0;
        e.wb_landing = 0.0;
        e.wb_landing_fuel = 0.0;
        e.wb_excess = 0.0;
        e.wb_ramp = 0.0;
        e.wb_takeoff = 0.0;
        return;
    }
    // A full totalizer can read a hair above the usable capacity.
    #[allow(clippy::manual_range_contains)]
    let gallons = |amount: f64| {
        if amount > 56.0 && amount < 56.01 {
            56.0
        } else {
            amount
        }
    };
    let initial = gallons(f64::from(e.init_kg.scalar(&*rt.sim)) * LB_PER_KG / 6.0);
    let flow = if e.bad_gea || e.bad_flow {
        f64::NAN
    } else {
        rt.flight.gph
    };
    e.calculation = e
        .editor
        .inputs(initial, e.stats.used, flow, e.forecast.hours, e.in_air);
    e.sheet_result = wb::compute(&e.calculation);
    let valid = |v: f64| if v.is_finite() { v } else { 0.0 };
    let r = &e.sheet_result;
    e.wb_zfw = valid(r.zero.lb);
    e.wb_station = valid(r.current.fs);
    e.wb_current = valid(r.current.lb);
    e.wb_ramp = valid(r.ramp.lb);
    e.wb_takeoff = valid(r.takeoff.lb);
    e.wb_estimated = num(r.estimated);
    e.wb_ete = if e.wb_estimated != 0.0 {
        e.forecast.hours
    } else {
        -1.0
    };
    e.wb_landing = valid(r.landing.lb);
    e.wb_landing_fuel = valid(r.landing_fuel_lb);
    e.wb_excess = valid(r.excess_lb);
}

/// The available receiver paths and the subset trusted for navigation
/// estimates. Neither is a satellite integrity or a RAIM measurement.
#[derive(Default)]
pub(super) struct Receivers {
    pub paths: i32,
    pub solution: i32,
}

/// The native X1000 continues to supply distance and TO during dead
/// reckoning. An instructor's raw primary failure therefore invalidates
/// projections even if GPS 2 is powered. Keep the path for diagnostics.
pub(super) fn receivers(rt: &Runtime) -> Receivers {
    use sr20g6_core::elec::Breaker;
    let sim = &*rt.sim;
    let e = &rt.eis;
    let el = &rt.electrics;
    let mut v = [0.0_f32; 3];
    if sim.get_vf(e.bus.handle, 0, &mut v) != 3 {
        return Receivers::default();
    }
    let raw = [e.gps1.integer(sim), e.gps2.integer(sim)];
    let gps = el.gps_faults(raw).map(|failed| if failed { 6 } else { 0 });
    let powered = |i: usize, b: Breaker| v[i] > 12.0 && (!el.warm || el.model.fed[b.index()]);
    let paths = route::sources(
        gps[0],
        gps[1],
        if powered(2, Breaker::Gia1) {
            e.gia1.integer(sim)
        } else {
            6
        },
        if powered(1, Breaker::Gia2) {
            e.gia2.integer(sim)
        } else {
            6
        },
    );
    Receivers {
        paths,
        solution: if raw[0] == 6 { 0 } else { paths },
    }
}

/// Hours to the end of the navigator's active flight plan, or NaN.
///
/// Call it from the frame loop only. The caller passes a NaN distance when
/// the GPS has no distance or sequencing is suspended.
pub fn destination_hours(sim: &dyn Sim, active_distance_nm: f64, knots: f64) -> f64 {
    if !active_distance_nm.is_finite() || !knots.is_finite() {
        return route::UNAVAILABLE;
    }
    // Some hosts implement only part of the navigation interface.
    if !sim.fms_available() {
        return route::UNAVAILABLE;
    }
    let read = |i: i32| {
        let entry = sim.fms_entry(PILOT_PRIMARY, i);
        if !entry.known {
            return Fix {
                lat: f64::NAN,
                lon: f64::NAN,
                nav_ref: -1,
            };
        }
        Fix {
            lat: f64::from(entry.latitude),
            lon: f64::from(entry.longitude),
            nav_ref: entry.nav_ref,
        }
    };
    let count = sim.fms_count(PILOT_PRIMARY);
    let active = sim.fms_destination(PILOT_PRIMARY);
    let approach = sim.fms_count(PILOT_APPROACH);
    let gps = sim.gps_destination();
    route::estimate(
        active_distance_nm,
        knots,
        count,
        active,
        approach,
        gps,
        read,
    )
}

/// Note whether the aircraft is flying and advance the time-to-destination
/// estimate.
pub fn update_route(rt: &mut Runtime, dt: f64) {
    let sim = rt.sim.clone();
    rt.eis.in_air = rt.refs.on_ground.integer(&*sim) == 0;
    let gps = receivers(rt);
    let e = &mut rt.eis;
    // Guide table 2-3. Five simulated seconds after a known loss, not
    // on initial acquisition or a change between two healthy receivers.
    e.gps_recovery = if gps.solution == 0 {
        0.0
    } else if e.gps_seen && e.gps_solution == 0.0 {
        5.0
    } else {
        (e.gps_recovery - dt).max(0.0)
    };
    e.gps_seen |= gps.solution != 0;
    e.gps_sources = f64::from(gps.paths);
    e.gps_solution = f64::from(gps.solution);
    let need_route = e.editor.stage == 2 || e.submenu.contains(&Backup::System);
    if !e.in_air || !need_route || e.bad_gea || e.bad_flow {
        e.forecast = Forecast::default();
        return;
    }
    e.forecast.update(
        dt,
        gps.solution,
        e.gps_has_distance.integer(&*sim) == 1,
        e.gps_fromto.integer(&*sim),
        e.sequencing.integer(&*sim),
        f64::from(e.gps_distance.scalar(&*sim)),
        f64::from(rt.refs.groundspeed.scalar(&*sim)) * KNOTS_PER_MPS,
        |nm, knots| destination_hours(&*sim, nm, knots),
    );
}

/// Which of the plugin's pages a display should show now.
pub fn current_view(rt: &Runtime, pilot: bool) -> View {
    let sim = &*rt.sim;
    let e = &rt.eis;
    let f = &rt.flight;
    if e.registered == 0.0
        || e.selected == 0.0
        || f.enabled == 0.0
        || f.matched == 0.0
        || (f.active == 0.0 && rt.refs.paused.integer(sim) == 0)
        || !f.have_sample
        || rt.refs.replay.integer(sim) != 0
        || !engine::matches(rt)
        || e.killed.integer(sim) != 0
    {
        return View::Stock;
    }
    display_layout(rt, pilot)
}

/// Observe the physical display independently of the custom overlay.
/// This never draws or consumes keys.
fn display_layout(rt: &Runtime, pilot: bool) -> View {
    let sim = &*rt.sim;
    let e = &rt.eis;
    // The displays have independent supplies. BAT 2 can power the PFD
    // with the avionics master off and the main bus at zero (POH 7-72).
    let mut volts = [0.0_f32; 3];
    if sim.get_vf(e.bus.handle, 0, &mut volts) != 3
        || !powered(
            f64::from(max(volts[if pilot { 2 } else { 0 }], volts[1])),
            if pilot { &e.pilot_efis } else { &e.efis }.integer(sim),
            if pilot { &e.pfd_fail } else { &e.mfd_fail }.integer(sim),
        )
    {
        return View::Stock;
    }
    let mut title = [0_u8; 65];
    let mut rev = [0_i32; 2];
    if sim.get_vi(e.backup.handle, 0, &mut rev) != 2 {
        return View::Stock;
    }
    let single = rev[if pilot { 0 } else { 1 }] != 0;
    if !pilot && sim.get_b(e.page.handle, 0, &mut title[..64]) <= 0 && !single {
        return View::Stock;
    }
    layout(
        e.mode.integer(sim),
        if pilot { &e.pilot_overlay } else { &e.overlay }.integer(sim),
        &text(&title),
        single,
        pilot,
    )
}

/// Copy the key state to the published values and refresh the sheet.
pub fn sync_keys(rt: &mut Runtime) {
    let e = &mut rt.eis;
    e.assist_on = num(e.assist.on);
    e.declutter_on = num(e.declutter);
    e.fuel_stage = f64::from(e.editor.stage);
    update_wb(rt);
}

/// Forget which keys are held.
pub fn reset_keys(rt: &mut Runtime) {
    rt.cas.ann_test = false;
    let e = &mut rt.eis;
    e.assist = Assist::default();
    e.declutter = false;
    e.editor = wb::Editor::default();
    e.fuel_write_error = false;
    sync_keys(rt);
}

/// Disabling Field or entering replay does not reboot the X1000. Its
/// SENSOR selections and native menu survive, unlike a Field editor.
pub fn suspend(rt: &mut Runtime) {
    let e = &rt.eis;
    let (native, held, uncertain) = (e.keys.native, e.keys.pilot_held, e.keys.uncertain);
    let (selected, count) = (e.sensors.selected, e.sensors.transfers);
    reset(rt);
    let e = &mut rt.eis;
    e.keys.native = native;
    e.keys.pilot_held = held;
    e.keys.uncertain = uncertain;
    e.sensors.selected = selected;
    e.sensors.transfers = count;
}

/// Forget this flight's page state.
pub fn reset(rt: &mut Runtime) {
    reset_keys(rt);
    let e = &mut rt.eis;
    e.delays.reset();
    e.power = Default::default();
    e.flash_seconds = 0.0;
    e.last_baro = f64::NAN;
    e.forecast = Forecast::default();
    e.gps_sources = -1.0;
    e.gps_solution = -1.0;
    e.gps_seen = false;
    e.gps_recovery = 0.0;
    e.fuel_range_nm = -1.0;
    e.fuel_economy = -1.0;
    e.fuel_endurance_hr = -1.0;
    e.stats = data::Stats::default();
    e.meter = data::Totalizer::default();
    e.submenu = [Backup::Normal; 2];
    e.keys.native = [Native::Root; 2];
    e.keys.pilot_held = 0;
    e.keys.uncertain = false;
    e.sensors.reset();
    e.used_gal = f64::NAN;
}

/// Publish range, economy and endurance, or -1 for each that is unknown.
pub fn report_fuel(rt: &mut Runtime) {
    let value = |v: f64| if v.is_finite() && v >= 0.0 { v } else { -1.0 };
    let e = &mut rt.eis;
    e.fuel_range_nm = value(e.stats.range);
    e.fuel_economy = value(e.stats.economy);
    e.fuel_endurance_hr = value(e.stats.hours);
}

/// Start the totalizer from the fuel on board.
///
/// The simulator sets it at load to the aircraft file's default fill (half
/// of 56 gal), not to the fuel actually loaded, so a flight with full tanks
/// started at 28 gal. The Garmin system counts fuel used from the last time
/// the pilot set it (Cirrus Perspective pilot's guide, fuel calculations);
/// a flight that loads with fuel in the tanks stands for an aircraft whose
/// pilot set it at fuelling. Until the engine first runs or the pilot enters
/// a figure, the starting value follows the tanks, so a fuel load made after
/// the flight loads is picked up too. The power-up prompt still asks.
pub fn sync_totalizer(rt: &mut Runtime) {
    if rt.engine.models.totalizer_set {
        return;
    }
    if rt.flight.running != 0.0 {
        rt.engine.models.totalizer_set = true;
        return;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    let tanks = rt.flight.fuel_gal[0] + rt.flight.fuel_gal[1];
    let e = &rt.eis;
    if !(tanks > 0.0 && tanks <= 56.5) || e.bad_flow || e.bad_gea || !e.init_kg.writable(sim) {
        return;
    }
    if e.used_kg.scalar(sim).abs() > 0.001 || e.engine_kg.first(sim).abs() > 0.001 {
        // Already counting: the value belongs to whoever set it.
        rt.engine.models.totalizer_set = true;
        return;
    }
    let target = (tanks * 6.0 / LB_PER_KG) as f32;
    if (e.init_kg.scalar(sim) - target).abs() > 0.01 {
        sim.set_f(e.init_kg.handle, target);
    }
}

/// Read the fuel totalizer into the fuel statistics.
pub fn read_totalizer(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let knots = valid_speed(
        rt.eis.gps_solution as i32,
        f64::from(rt.refs.groundspeed.scalar(&*sim)) * KNOTS_PER_MPS,
    );
    let e = &mut rt.eis;
    let (initial, used) = e.meter.sample(
        f64::from(e.init_kg.scalar(&*sim)) * LB_PER_KG / 6.0,
        f64::from(e.used_kg.scalar(&*sim)) * LB_PER_KG / 6.0,
        !e.bad_gea && !e.bad_flow,
    );
    e.stats = if e.bad_flow && !e.bad_gea {
        // An isolated flow transducer failure flags its own instrument.
        data::Stats::default()
    } else {
        data::fuel(
            initial,
            used,
            if e.bad_gea { f64::NAN } else { rt.flight.gph },
            knots,
        )
    };
    e.used_gal = e.stats.used;
    report_fuel(rt);
}

/// GSU 1 power loss on a normal PFD. The generic ahrs_rev command does
/// not select the X1000 AHRS. Use the native SENSOR / AHRS2 / BACK keys
/// only at a known root, with both primary failure flags owned by Field.
/// The ADC is independent and remains on the pilot's selected channel.
fn transfer(rt: &mut Runtime, dt: f64) {
    let sim = &*rt.sim;
    let e = &mut rt.eis;
    let quiet = !e.keys.uncertain
        && e.keys.pilot_held == 0
        && e.keys.native[0] == Native::Root
        && e.submenu[0] == Backup::Normal
        && e.pilot_overlay.integer(sim) == 0
        && !rt.cas.cas.window_on(true)
        && rt.refs.paused.integer(sim) == 0
        && rt.refs.replay.integer(sim) == 0;
    if !e.sensors.primary_lost(sim, dt, quiet)
        || e.adc.integer(sim) != 6
        || e.adc2.integer(sim) != 0
        || rt.electrics.adahrs_fed != [0.0, 1.0]
    {
        return;
    }
    let mut rev = [0; 2];
    if sim.get_vi(e.backup.handle, 0, &mut rev) != 2
        || rev != [0; 2]
        || rt
            .electrics
            .consumers
            .iter()
            .filter(|c| {
                c.a == sr20g6_core::elec::Breaker::Adahrs1 && c.fault.owned && !c.fault.held
            })
            .count()
            != 2
        || current_view(rt, true) != View::Power
    {
        return;
    }
    let commands = [3, 7, 11].map(|i| sim.find_command(KEYS[PFD_FIRST + i - 1].command));
    if commands.iter().any(|command| command.is_null()) {
        return;
    }
    // During a plugin callback the re-entrant key handler passes events
    // through, so record the selection here. The simulator has no separate
    // readback. The flight test also checks the native highlighted keys.
    for command in commands {
        sim.command_once(command);
    }
    let sensors = &mut rt.eis.sensors;
    sensors.selected[0].press(7);
    sensors.transfers += 1;
}

/// Sample the display and the indications for this frame.
///
/// Only the frame loop advances detection and warning clocks: one frame can
/// draw several times (panel, pop-out, both eyes in VR).
pub fn sample_page(rt: &mut Runtime, dt: f64) {
    if rt.eis.registered == 0.0 {
        return;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    // ENGINE INSTR needs ESS 2 and a live GIA path. GPS receiver loss
    // alone must not invalidate engine data (POH 7-76). Bus volts and the
    // alternator and battery currents come from the aircraft's own
    // network, not from the simulator's three buses.
    let have_v = rt.electrics.ready != 0.0;
    let volts = rt.electrics.volts;
    let ess = have_v && volts[2] > 12.0;
    let m2 = have_v && volts[1] > 12.0;
    let e = &mut rt.eis;
    // POH 7-21. Follow a live change of the primary BARO setting and leave
    // local standby adjustments alone in between.
    let setting = f64::from(e.main_baro.scalar(sim));
    if !(ess || m2) || e.pfd_fail.integer(sim) == 6 || e.pilot_efis.integer(sim) == 6 {
        e.last_baro = f64::NAN;
    } else if setting > 20.0
        && setting < 35.0
        && setting != e.last_baro
        && e.standby_baro.writable(sim)
    {
        sim.set_f(e.standby_baro.handle, setting as f32);
        e.last_baro = setting;
    }
    e.bad_gea = !ess
        || e.gea.integer(sim) == 6
        || (e.gia1.integer(sim) == 6 && (!m2 || e.gia2.integer(sim) == 6));
    e.bad_flow = e.ff_fail.integer(sim) == 6;
    e.bad_qty = e.qty_fail.integer(sim) == 6
        || !(rt.flight.fuel_gal[0] + rt.flight.fuel_gal[1]).is_finite();
    e.bad_rpm = e.rpm_fail.integer(sim) == 6;
    e.bad_map = e.map_fail.integer(sim) == 6;
    e.bad_oil_p = e.oil_p_fail.integer(sim) == 6;
    e.bad_oil_t = e.oil_t_fail.integer(sim) == 6;
    e.bad_cht = e.cht_fail.integer(sim) == 6;
    e.bad_egt = e.egt_fail.integer(sim) == 6;
    let feeds = [
        ess && rt.electrics.adahrs_fed[0] != 0.0,
        m2 && rt.electrics.adahrs_fed[1] != 0.0,
    ];
    e.sensors
        .sample(sim, feeds, [e.adc, e.adc2], [e.oat1, e.oat2], setting);
    // Only a selected, working ADC can restore pressure-based figures.
    // Preserve direct engine measurements and the independent totalizer.
    let side = e.sensors.selected[0].adc;
    e.bad_adc = !e.sensors.air[side];
    e.bad_oat = !e.sensors.oat[side];
    // Sample once for all windows and both GDUs. When a backup side
    // retains air data it can still use the estimate independently.
    let f = &rt.flight;
    let powered = !e.bad_gea
        && !e.bad_rpm
        && !e.bad_map
        && !e.bad_flow
        && (0..2).any(|i| e.sensors.air[i] && e.sensors.oat[i]);
    let estimate = if powered && f.running == 1. && !f.cranking && f.power_pct.is_finite() {
        sr20g6_core::eis::indication::estimate(f.rpm, f.map_inhg, f.pa, f.oat, f.gph)
    } else {
        None
    };
    e.power.sample(estimate, dt);
    // The gauge follows the oil model: pressure builds after a start and
    // decays after a pump failure (engine/models.rs).
    let m = &rt.engine.models;
    e.oil_psi = if rt.refs.pump_fault.integer(sim) == 6 && m.oil_base_psi > 0.0 {
        m.oil_psi
    } else {
        cold_pressure(
            f64::from(e.pressure.first(sim)),
            rt.flight.rpm,
            rt.flight.oil_f,
        ) * m.oil_factor
    };
    for pilot in [true, false] {
        let unit = usize::from(!pilot);
        if rt.eis.submenu[unit] != Backup::Normal && current_view(rt, pilot) != View::BackupStrip {
            leave_backup(rt, pilot);
        }
        // Ordinary overlays can temporarily leave our view stock. Only
        // restart the native row for a new flight or a display reboot.
        let e = &mut rt.eis;
        if (if pilot { &e.pilot_overlay } else { &e.overlay }).integer(sim) < 0 {
            e.keys.native[unit] = Native::Root;
            if pilot {
                e.keys.uncertain = false;
                e.sensors.dual_seconds = 0.0;
            }
        }
    }
    transfer(rt, dt);
    update_route(rt, dt);
    let e = &mut rt.eis;
    for i in 0..3 {
        e.bus_v[i] = if have_v { volts[(i + 2) % 3] } else { f64::NAN };
        e.current_a[i] = if have_v {
            rt.electrics.amps[i]
        } else {
            f64::NAN
        };
    }
    sync_totalizer(rt);
    read_totalizer(rt);
    let e = &mut rt.eis;
    e.flash_seconds = (e.flash_seconds + dt) % 1.0;
    if e.bad_gea {
        e.delays.reset();
    } else {
        e.delays.update(
            dt,
            if e.bad_rpm { f64::NAN } else { rt.flight.rpm },
            e.current_a[0],
            e.current_a[1],
            e.current_a[2],
            e.bus_v[1],
        );
    }
    if e.bad_flow && e.editor.stage != 0 {
        // Keep the seat entries and drop any fuel figure not yet committed.
        e.editor.discard_fuel();
        e.fuel_write_error = false;
    }
    let e = &rt.eis;
    if (e.bad_gea && e.editor.stage != 0)
        || ((e.editor.stage != 0 || e.assist.on || e.declutter)
            && current_view(rt, false) != editor_view(rt))
    {
        reset_keys(rt);
    }
    let e = &mut rt.eis;
    let f = &rt.flight;
    if f.running == 0.0 || !e.assist_available() {
        e.assist = Assist::default();
    } else if e.assist.on {
        e.assist.sample(&f.egt_f, f.mixture, f.gph, dt);
    }
    if e.startup.advance(f64::from(e.flight_seconds.scalar(sim))) {
        check_startup(rt);
    }
    rt.eis.startup_stage = f64::from(rt.eis.startup.phase as i32);
    sync_keys(rt);
}

/// Whether the totalizer can be set now.
pub fn can_set_fuel(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    let e = &rt.eis;
    !e.bad_flow
        && !e.bad_gea
        && e.ff_fail.integer(sim) != 6
        && e.gea.integer(sim) != 6
        && e.init_kg.writable(sim)
        && e.stats.remaining.is_finite()
}

/// Open the fuel page, or the loading page when `direct`, on `view`.
pub fn open_editor(rt: &mut Runtime, direct: bool, view: View) {
    reset_keys(rt);
    import_plan(rt);
    let e = &mut rt.eis;
    e.forecast = Forecast::default();
    // The initial register is independent of the live flow indication.
    // Retain it for W&B now and for FUEL after the indication returns.
    let initial = f64::from(e.init_kg.scalar(&*rt.sim)) * LB_PER_KG / wb::FUEL_LB_PER_GAL;
    let saved = e.saved_plan;
    e.editor
        .open(initial, &saved, direct || e.bad_flow, view == View::Compact);
    sync_keys(rt);
}

/// Give the power-up fuel prompt once the displays are ready after a cold
/// start.
pub fn check_startup(rt: &mut Runtime) {
    let sim = rt.sim.clone();
    let sim = &*sim;
    let mut switches = [0_i32; 2];
    let cold = rt.flight.park != 0.0
        && rt.eis.avionics_master.integer(sim) == 0
        && sim.get_vi(rt.eis.battery_switches.handle, 0, &mut switches) == 2
        && switches[0] == 0
        && switches[1] == 0;
    let mut title = [0_u8; 65];
    let view = current_view(rt, false);
    if view == View::Compact {
        sim.get_b(rt.eis.page.handle, 0, &mut title[..64]);
    }
    let ready = text(&title).starts_with("NAV")
        && rt.eis.selected != 0.0
        && rt.eis.editor.stage == 0
        && can_set_fuel(rt);
    let overlay = if rt.eis.bus_v[1] > 12.0 {
        rt.eis.overlay.integer(sim)
    } else {
        -2
    };
    let firing = rt.flight.running != 0.0;
    let grounded = !rt.eis.in_air;
    if rt
        .eis
        .startup
        .prompt(cold, firing, grounded, overlay, view, ready)
    {
        open_editor(rt, false, view);
    }
}

/// Show or hide the weight-and-balance page.
pub fn toggle_wb(rt: &mut Runtime) {
    if rt.eis.editor.stage != 0 {
        reset_keys(rt);
        return;
    }
    let view = current_view(rt, false);
    if (view == View::Engine || view == View::Compact)
        && (can_set_fuel(rt) || (rt.eis.bad_flow && !rt.eis.bad_gea))
    {
        open_editor(rt, true, view);
    }
}

/// Set the totalizer to the fuel entered. Puts the old values back and
/// returns false when the simulator does not take the new ones.
pub fn commit_fuel(rt: &mut Runtime) -> bool {
    let proposed = rt.eis.editor.proposed;
    if !can_set_fuel(rt) || !proposed.is_finite() || proposed < 0.0 || proposed > 56.0 {
        return false;
    }
    let sim = rt.sim.clone();
    let sim = &*sim;
    let e = &rt.eis;
    let initial = e.init_kg.scalar(sim);
    let used = e.used_kg.scalar(sim);
    let engine = e.engine_kg.first(sim);
    if !(initial + used + engine).is_finite() {
        return false;
    }
    let requested = (proposed * 6.0 / LB_PER_KG) as f32;
    // Adjust only the ramp quantity. No counter or tank reset on this
    // page. A rejected write must leave both totals where they were.
    sim.set_f(e.init_kg.handle, requested);
    let ok = (e.init_kg.scalar(sim) - requested).abs() < 0.001
        && e.used_kg.scalar(sim) == used
        && e.engine_kg.first(sim) == engine;
    if !ok {
        sim.set_f(e.init_kg.handle, initial);
        if e.engine_kg.first(sim) != engine && e.engine_kg.writable(sim) {
            sim.set_vf(e.engine_kg.handle, 0, &[engine]);
        }
        if e.used_kg.scalar(sim) != used && e.used_kg.writable(sim) {
            sim.set_f(e.used_kg.handle, used);
        }
    }
    // The pilot's figure stands from now on.
    rt.engine.models.totalizer_set |= ok;
    read_totalizer(rt);
    ok
}

/// Act on a key code. True when the press is kept from the simulator.
pub fn handle_press(rt: &mut Runtime, code: i32) -> bool {
    let view = current_view(rt, false);
    if rt.eis.editor.stage != 0 && view == editor_view(rt) {
        if rt.eis.bad_flow && code == 7 {
            return true;
        }
        if rt.eis.editor.key(code) {
            // A loading-only review leaves the initial fuel and the fuel
            // already used alone. Passenger and tank masses are never
            // written.
            if rt.eis.editor.changed_fuel && !commit_fuel(rt) {
                rt.eis.fuel_write_error = true;
                rt.eis.editor.plan.verified = false;
                return true;
            }
            let e = &mut rt.eis;
            e.fuel_write_error = false;
            e.saved_plan = e.editor.plan;
            e.saved_plan.verified = true;
            e.editor = wb::Editor::default();
            // CONFIRM exits to NAV even when FUEL-W&B began on ENGINE.
            // Leave the underlying map alone for AUX and startup entries.
            if view == View::Engine {
                let back = rt.sim.find_command(KEYS[0].command);
                rt.sim.command_once(back);
            }
        } else if rt.eis.editor.stage == 0 {
            rt.eis.editor = wb::Editor::default();
        }
        return true;
    }
    if code == 9 && system_status(rt, view) {
        rt.cas.ann_test = !rt.cas.ann_test;
        return true;
    }
    if view != View::Engine {
        return false;
    }
    if code == 1 || code > 12 {
        if code == 1 {
            reset_keys(rt);
        }
        // The simulator's own ENGINE key switches between map and engine page.
        return false;
    }
    if code == 4 {
        let e = &mut rt.eis;
        e.declutter = !e.declutter;
        e.assist = Assist::default();
    } else if code == 6 {
        let e = &mut rt.eis;
        let f = &rt.flight;
        if !e.assist_available() || f.running == 0.0 {
            // A blank ASSIST key must not clear DCLTR.
            return true;
        }
        e.declutter = false;
        if !e.assist.on {
            e.assist.arm(&f.egt_f, f.mixture, f.gph);
        } else {
            e.assist = Assist::default();
        }
    } else if code == 11 && (can_set_fuel(rt) || (rt.eis.bad_flow && !rt.eis.bad_gea)) {
        open_editor(rt, false, view);
    }
    // Keep the simulator's fuel adjustments on 9, 10 and 11 away while their
    // labels are hidden.
    true
}

/// Cancel only this display's menu when reverting or losing power. A key
/// already held keeps its original owner until release.
pub(super) fn leave_backup(rt: &mut Runtime, pilot: bool) {
    let unit = usize::from(!pilot);
    rt.eis.submenu[unit] = Backup::Normal;
}

/// Dispatch independent PFD and MFD key rows. In reversion the stock ENGINE
/// key covers the attitude indicator with a six-cylinder page and puts RST
/// FUEL under Back. Never let the simulator enter that page from our menu.
fn bezel_press(rt: &mut Runtime, pilot: bool, code: i32) -> bool {
    let view = current_view(rt, pilot);
    let unit = usize::from(!pilot);
    if view != View::BackupStrip {
        leave_backup(rt, pilot);
    }
    if cas::shown_here(rt, pilot, view) {
        if code == 12 {
            if pilot {
                return !cas::key(rt);
            }
            if rt.cas.cas.has_alerts() {
                rt.cas.cas.press_on(false);
                return true;
            }
        }
        if rt.cas.cas.window_on(pilot) {
            if (13..=16).contains(&code) {
                return cas::turn(rt, pilot, (code - 13) as usize);
            }
            if !pilot && code == 18 {
                rt.cas.cas.dismiss(false);
                return true;
            }
        }
    }
    if view == View::Stock {
        // A pilot can still operate SENSOR with the comparison overlay
        // off, or while Field itself is disabled. Stay passive. Unknown
        // pages are never used to arm a later automatic key sequence.
        if rt.eis.registered != 0.0 && engine::matches(rt) {
            let native = display_layout(rt, pilot);
            if (pilot && native == View::Power)
                || (native == View::BackupStrip && rt.eis.mode.integer(&*rt.sim) == 0)
            {
                observe_key(rt, unit, code);
            }
        }
        return false;
    }
    if view != View::BackupStrip {
        if pilot && view == View::Power {
            observe_key(rt, unit, code);
        }
        return !pilot && handle_press(rt, code);
    }
    let e = &mut rt.eis;
    let row = &mut e.submenu[unit];
    if *row != Backup::Normal {
        match code {
            1 => *row = Backup::Engine,
            2 => *row = Backup::System,
            11 => *row = Backup::Normal,
            3..=10 => {} // blank keys
            _ => return false,
        }
        return true;
    }
    let native = &mut e.keys.native[unit];
    if *native == Native::Root && code == 1 {
        *row = Backup::Engine;
        return true;
    }
    observe_key(rt, unit, code);
    false
}

fn observe_key(rt: &mut Runtime, unit: usize, code: i32) {
    let e = &mut rt.eis;
    let native = &mut e.keys.native[unit];
    if *native == Native::Sensor {
        e.sensors.selected[unit].press(code);
    }
    *native = native.press(code);
}

/// A key event. Returns 1 to pass it on to the simulator, 0 to consume it.
pub fn key_event(rt: &mut Runtime, index: usize, phase: KeyPhase) -> i32 {
    let key = KEYS[index];
    if index >= PFD_FIRST {
        let mask = 1 << (index - PFD_FIRST);
        rt.eis.sensors.dual_seconds = 0.0;
        if phase == KeyPhase::End {
            rt.eis.keys.pilot_held &= !mask;
        } else {
            rt.eis.keys.pilot_held |= mask;
        }
        if phase == KeyPhase::Begin
            && index < PFD_FIRST + 12
            && current_view(rt, true) == View::Stock
        {
            rt.eis.keys.uncertain = true;
        }
    }
    if phase == KeyPhase::Begin {
        let consumed = if key.gcu_code != 0 {
            // The same keypad also tunes the transponder and radios.
            rt.eis.editor.stage != 0
                && rt.eis.gcu_mode.integer(&*rt.sim) == 0
                && handle_press(rt, key.gcu_code)
        } else {
            let pilot = index >= PFD_FIRST;
            let bezel = if pilot { index - PFD_FIRST } else { index };
            bezel_press(rt, pilot, bezel as i32 + 1)
        };
        rt.eis.keys.consumed[index] = consumed;
        sync_keys(rt);
    }
    let handled = rt.eis.keys.consumed[index];
    if phase == KeyPhase::End {
        rt.eis.keys.consumed[index] = false;
    }
    if handled { 0 } else { 1 }
}

/// Remove the key listeners and graphics.
pub fn stop(rt: &mut Runtime, host: &mut dyn Host) {
    host.release_keys();
    rt.eis.keys.consumed = [false; KEY_COUNT];
    reset(rt);
    host.release_graphics();
    rt.eis.registered = 0.0;
}

/// Bind datarefs, then create the graphics and key listeners.
pub fn start(rt: &mut Runtime, host: &mut dyn Host) {
    stop(rt, host);
    let sim = rt.sim.clone();
    let e = &mut rt.eis;
    for dataref in [
        &mut e.mode,
        &mut e.page,
        &mut e.overlay,
        &mut e.bus,
        &mut e.pilot_overlay,
        &mut e.pilot_efis,
        &mut e.pfd_fail,
        &mut e.mfd_fail,
        &mut e.battery_switches,
        &mut e.avionics_master,
        &mut e.flight_seconds,
        &mut e.backup,
        &mut e.killed,
        &mut e.efis,
        &mut e.gea,
        &mut e.main_baro,
        &mut e.standby_baro,
        &mut e.cht_fail,
        &mut e.egt_fail,
        &mut e.ff_fail,
        &mut e.qty_fail,
        &mut e.rpm_fail,
        &mut e.map_fail,
        &mut e.oil_t_fail,
        &mut e.oil_p_fail,
        &mut e.gps1,
        &mut e.gps2,
        &mut e.gia1,
        &mut e.gia2,
        &mut e.gps_fromto,
        &mut e.oat1,
        &mut e.oat2,
        &mut e.adc,
        &mut e.adc2,
        &mut e.pressure,
        &mut e.alternators,
        &mut e.batteries,
        &mut e.init_kg,
        &mut e.used_kg,
        &mut e.engine_kg,
        &mut e.stations,
        &mut e.gps_has_distance,
        &mut e.gps_distance,
        &mut e.sequencing,
        &mut e.gcu_mode,
    ] {
        if !dataref.bind(&*sim) {
            sim.log(&format!(
                "[SR20 G6] Retaining stock EIS, missing {}\n",
                dataref.name
            ));
            return;
        }
    }
    e.sensors.bind(&*sim);
    if !host.graphics() {
        stop(rt, host);
        sim.log("[SR20 G6] Display graphics unavailable, retaining stock EIS.\n");
        return;
    }
    for index in 0..KEYS.len() {
        if !host.intercept(index) {
            stop(rt, host);
            sim.log("[SR20 G6] Missing softkey, retaining stock EIS.\n");
            return;
        }
    }
    rt.eis.registered = 1.0;
}

#[cfg(test)]
mod tests;
