use super::*;
use crate::{
    runtime::testing,
    sim::{
        FmsEntry,
        fake::{FakeFms, FakeSim},
    },
};
use sr20g6_core::eis::Phase;
use std::rc::Rc;

const PAGE: &str = "sim/cockpit/g1000/g1000_n2_page";
const MODE: &str = "sim/cockpit/g1000/g1000_n2_eis";
const OVERLAY: &str = "sim/cockpit/g1000/g1000_n2_overlay";
const BUS: &str = "sim/cockpit2/electrical/bus_volts";
const BACKUP: &str = "sim/cockpit2/EFIS/G1000_reversionary_mode";
const INIT_KG: &str = "sim/cockpit2/fuel/fuel_totalizer_init_kg";
const USED_KG: &str = "sim/cockpit2/fuel/fuel_totalizer_sum_kg";
const ENGINE_KG: &str = "sim/cockpit2/fuel/fuel_totalizer_sum_engine_kg";
const STATIONS: &str = "sim/flightmodel/weight/m_stations";
const FLIGHT_SECONDS: &str = "sim/time/total_flight_time_sec";
const GROUND: &str = "sim/flightmodel/failures/onground_any";

#[derive(Default)]
struct FakeHost {
    refuse_graphics: bool,
    missing_key: Option<usize>,
    intercepted: Vec<usize>,
    graphics: bool,
    key_releases: u32,
    graphics_releases: u32,
}

impl Host for FakeHost {
    fn graphics(&mut self) -> bool {
        self.graphics = !self.refuse_graphics;
        self.graphics
    }
    fn release_graphics(&mut self) {
        self.graphics = false;
        self.graphics_releases += 1;
    }
    fn intercept(&mut self, index: usize) -> bool {
        if self.missing_key == Some(index) {
            return false;
        }
        self.intercepted.push(index);
        true
    }
    fn release_keys(&mut self) {
        self.intercepted.clear();
        self.key_releases += 1;
    }
}

/// A started plugin on a sampled SR20 G6 with every bus powered.
fn started() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = testing::runtime();
    start(&mut rt, &mut FakeHost::default());
    assert_eq!(rt.eis.registered, 1.0);
    rt.flight.matched = 1.0;
    rt.flight.active = 1.0;
    rt.flight.have_sample = true;
    rt.electrics.ready = 1.0;
    rt.electrics.volts = [28.0, 27.5, 27.0];
    rt.electrics.amps = [30.0, 5.0, 2.0];
    sim.with(BUS, |v| v.f[..3].copy_from_slice(&[28.0; 3]));
    (rt, sim)
}

fn show(sim: &FakeSim, mode: i32, title: &str) {
    sim.set_int(MODE, 0, mode);
    sim.with(PAGE, |v| v.b = title.as_bytes().to_vec());
}

/// Usable fuel on the totalizer and a payload in the stations.
fn fuelled(sim: &FakeSim) {
    sim.set_float(INIT_KG, 0, 100.0);
    sim.with(STATIONS, |v| v.f[..3].copy_from_slice(&[90.0, 0.0, 10.0]));
}

fn press(rt: &mut Runtime, index: usize) -> i32 {
    let begin = key_event(rt, index, KeyPhase::Begin);
    let end = key_event(rt, index, KeyPhase::End);
    assert_eq!(begin, end);
    begin
}

#[test]
fn the_key_table_matches_the_bezel_numbering() {
    assert_eq!(KEYS.len(), 38);
    assert_eq!(KEYS[0].command, "sim/GPS/g1000n3_softkey1");
    assert_eq!(KEYS[16].command, "sim/GPS/g1000n3_ent");
    assert_eq!(KEYS[18].command, "sim/GPS/g1000n3_cursor");
    assert_eq!(
        (KEYS[19].command, KEYS[19].gcu_code),
        ("sim/GPS/gcu478/0", 20)
    );
    assert_eq!(
        (KEYS[37].command, KEYS[37].gcu_code),
        ("sim/GPS/gcu478/outer_down", 16)
    );
    assert!(KEYS[..19].iter().all(|key| key.gcu_code == 0));
    assert!(KEYS[19..].iter().all(|key| key.gcu_code != 0));
}

#[test]
fn start_without_a_dataref_keeps_the_stock_display() {
    let (mut rt, sim) = testing::runtime();
    sim.missing.borrow_mut().push(PAGE.to_owned());
    let mut host = FakeHost::default();
    start(&mut rt, &mut host);
    assert_eq!(
        sim.logged.borrow().as_slice(),
        [format!("[SR20 G6] Retaining stock EIS, missing {PAGE}\n")]
    );
    assert!(host.intercepted.is_empty());
    assert!(!host.graphics);
    assert_eq!(rt.eis.registered, 0.0);
    assert!(rt.eis.mode.bound());
    assert!(!rt.eis.page.bound());
}

#[test]
fn start_without_graphics_keeps_the_stock_display() {
    let (mut rt, sim) = testing::runtime();
    let mut host = FakeHost {
        refuse_graphics: true,
        ..FakeHost::default()
    };
    start(&mut rt, &mut host);
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Display graphics unavailable, retaining stock EIS.\n"]
    );
    assert!(host.intercepted.is_empty());
    assert_eq!(host.graphics_releases, 2);
    assert_eq!(rt.eis.registered, 0.0);
}

#[test]
fn start_without_a_key_releases_everything() {
    let (mut rt, sim) = testing::runtime();
    let mut host = FakeHost {
        missing_key: Some(5),
        ..FakeHost::default()
    };
    start(&mut rt, &mut host);
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Missing softkey, retaining stock EIS.\n"]
    );
    assert!(host.intercepted.is_empty());
    assert_eq!(host.key_releases, 2);
    assert!(!host.graphics);
    assert_eq!(rt.eis.registered, 0.0);
}

#[test]
fn start_intercepts_every_key() {
    let (mut rt, sim) = testing::runtime();
    let mut host = FakeHost::default();
    start(&mut rt, &mut host);
    assert_eq!(rt.eis.registered, 1.0);
    assert!(host.graphics);
    assert_eq!(host.intercepted, (0..KEYS.len()).collect::<Vec<_>>());
    assert!(sim.logged.borrow().is_empty());
    stop(&mut rt, &mut host);
    assert_eq!(rt.eis.registered, 0.0);
    assert!(host.intercepted.is_empty());
    assert!(!host.graphics);
}

#[test]
fn current_view_follows_the_page() {
    let (mut rt, sim) = started();
    // A blank title keeps the stock display.
    assert_eq!(current_view(&rt, false), View::Stock);
    show(&sim, 0, "NAV MAP");
    assert_eq!(current_view(&rt, false), View::Compact);
    show(&sim, 3, "EIS - ENGINE");
    assert_eq!(current_view(&rt, false), View::Engine);
    show(&sim, 0, "EIS - ENGINE");
    assert_eq!(current_view(&rt, false), View::Stock);
    // The pilot's display draws its percent power field, or the strip in
    // reversion.
    assert_eq!(current_view(&rt, true), View::Power);
    sim.set_int(BACKUP, 0, 1);
    assert_eq!(current_view(&rt, true), View::BackupStrip);
    sim.set_int(BACKUP, 1, 1);
    assert_eq!(current_view(&rt, false), View::BackupStrip);
    sim.set_int(OVERLAY, 0, 1);
    assert_eq!(current_view(&rt, false), View::Stock);
    sim.set_int(OVERLAY, 0, 0);
    // No power, or a plugin that has not taken a sample, keeps it stock.
    sim.with(BUS, |v| v.f[..3].copy_from_slice(&[0.0; 3]));
    assert_eq!(current_view(&rt, false), View::Stock);
    sim.with(BUS, |v| v.f[..3].copy_from_slice(&[0.0, 0.0, 28.0]));
    assert_eq!(current_view(&rt, true), View::BackupStrip);
    rt.flight.have_sample = false;
    assert_eq!(current_view(&rt, true), View::Stock);
}

#[test]
fn a_failed_oil_pump_shows_the_decaying_pressure() {
    let (mut rt, sim) = started();
    sim.set_float("sim/cockpit2/engine/indicators/oil_pressure_psi", 0, 0.0);
    sim.set_int("sim/operation/failures/rel_oilpmp0", 0, 6);
    rt.engine.models.oil_base_psi = 60.0;
    rt.engine.models.oil_psi = 12.0;
    sample_page(&mut rt, 0.25);
    assert_eq!(rt.eis.oil_psi, 12.0);
}

#[test]
fn a_sample_fills_the_indications_and_failures() {
    let (mut rt, sim) = started();
    sim.set_int("sim/operation/failures/rel_RPM_ind_0", 0, 6);
    sim.set_int("sim/operation/failures/rel_FF_ind0", 0, 6);
    sim.set_float("sim/cockpit2/engine/indicators/oil_pressure_psi", 0, 50.0);
    sim.set_float(
        "sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot",
        0,
        29.5,
    );
    // The oil model's supply times gallery fill (engine/models.rs).
    rt.engine.models.oil_factor = 0.5;
    rt.electrics.adahrs_fed = [1.0, 0.0];
    sample_page(&mut rt, 0.25);
    let e = &rt.eis;
    assert!(e.bad_rpm && e.bad_flow);
    assert!(!e.bad_gea && !e.bad_map && !e.bad_egt && !e.bad_cht && !e.bad_qty);
    assert!(!e.bad_adc && !e.bad_oat);
    assert_eq!(e.oil_psi, 25.0);
    assert_eq!(e.bus_v, [27.0, 28.0, 27.5]);
    assert_eq!(e.current_a, [30.0, 5.0, 2.0]);
    assert_eq!(e.gps_sources, 3.0);
    assert_eq!(e.flash_seconds, 0.25);
    assert_eq!(e.last_baro, 29.5);
    let standby = sim.value("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_stby");
    assert_eq!((standby.f[0], standby.writes), (29.5, 1));
    // A failed flow sensor blanks the fuel figures.
    assert!(e.stats.remaining.is_nan());
    assert_eq!(e.fuel_endurance_hr, -1.0);
    // The same setting is not copied again.
    sample_page(&mut rt, 0.25);
    let standby = sim.value("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_stby");
    assert_eq!(standby.writes, 1);

    // Losing the essential bus loses the engine unit and the primary air data.
    rt.electrics.volts[2] = 0.0;
    sample_page(&mut rt, 0.25);
    assert!(rt.eis.bad_gea && rt.eis.bad_adc && rt.eis.bad_oat);
}

#[test]
fn the_startup_prompt_opens_the_fuel_page_once() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    rt.flight.park = 1.0;
    sim.set_int(GROUND, 0, 1);
    show(&sim, 0, "NAV MAP");
    let frame = |rt: &mut Runtime, seconds: f32, overlay: i32| {
        sim.set_float(FLIGHT_SECONDS, 0, seconds);
        sim.set_int(OVERLAY, 0, overlay);
        sample_page(rt, 0.1);
    };
    // The database page still covers the display.
    frame(&mut rt, 1.0, -1);
    assert_eq!(rt.eis.startup.phase, Phase::Database);
    assert_eq!(rt.eis.fuel_stage, 0.0);
    frame(&mut rt, 2.0, 0);
    assert_eq!(rt.eis.fuel_stage, 0.0);
    frame(&mut rt, 2.5, 0);
    assert_eq!(rt.eis.startup.phase, Phase::Done);
    assert_eq!(rt.eis.startup_stage, 3.0);
    assert_eq!(rt.eis.fuel_stage, 1.0);
    assert!(rt.eis.editor.from_map);
    assert!(rt.eis.saved_plan.valid);
    // It stays open on the map page and does not come back.
    frame(&mut rt, 3.0, 0);
    assert_eq!(rt.eis.fuel_stage, 1.0);
    reset_keys(&mut rt);
    frame(&mut rt, 4.0, 0);
    assert_eq!(rt.eis.fuel_stage, 0.0);
}

#[test]
fn a_fuel_entry_sets_the_totalizer() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    sim.set_float(USED_KG, 0, 20.0);
    show(&sim, 3, "ENGINE");
    sample_page(&mut rt, 0.1);
    assert!(can_set_fuel(&rt));
    // FUEL-W&B, then FULL, then ENT, then accept.
    assert_eq!(press(&mut rt, 10), 0);
    assert_eq!(rt.eis.fuel_stage, 1.0);
    assert_eq!(press(&mut rt, 1), 0);
    assert_eq!(rt.eis.editor.proposed, 56.0);
    assert_eq!(press(&mut rt, 16), 0);
    assert_eq!(rt.eis.fuel_stage, 2.0);
    assert!(rt.eis.wb_zfw > 0.0);
    assert_eq!(press(&mut rt, 10), 0);
    let requested = (56.0 * 6.0 / LB_PER_KG) as f32;
    assert_eq!(sim.value(INIT_KG).f[0], requested);
    assert_eq!(sim.value(USED_KG).f[0], 0.0);
    assert_eq!(sim.value(ENGINE_KG).writes, 1);
    assert!(!rt.eis.fuel_write_error);
    assert_eq!(rt.eis.fuel_stage, 0.0);
    assert!(rt.eis.saved_plan.verified);
    assert!((rt.eis.stats.remaining - 56.0).abs() < 1e-4);
    assert_eq!(rt.eis.used_gal, 0.0);
}

#[test]
fn the_totalizer_starts_from_the_fuel_on_board() {
    let (mut rt, sim) = started();
    // The simulator's load-time value: half of the aircraft file's 56 gal.
    let half = (28.0 * 6.0 / LB_PER_KG) as f32;
    sim.set_float(INIT_KG, 0, half);
    rt.flight.fuel_gal = [18.0, 18.0];
    sample_page(&mut rt, 0.1);
    assert!(
        (rt.eis.stats.remaining - 36.0).abs() < 1e-3,
        "{}",
        rt.eis.stats.remaining
    );
    // Fuel loaded after the flight starts is followed until the engine runs.
    rt.flight.fuel_gal = [28.0, 28.0];
    sample_page(&mut rt, 0.1);
    assert!((rt.eis.stats.remaining - 56.0).abs() < 1e-3);
    rt.flight.running = 1.0;
    sample_page(&mut rt, 0.1);
    rt.flight.running = 0.0;
    rt.flight.fuel_gal = [10.0, 10.0];
    sample_page(&mut rt, 0.1);
    assert!((rt.eis.stats.remaining - 56.0).abs() < 1e-3);

    // A totalizer already counting belongs to whoever set it.
    let (mut rt, sim) = started();
    sim.set_float(INIT_KG, 0, half);
    sim.set_float(USED_KG, 0, 1.0);
    rt.flight.fuel_gal = [18.0, 18.0];
    sample_page(&mut rt, 0.1);
    assert_eq!(sim.value(INIT_KG).f[0], half);
}

#[test]
fn a_refused_fuel_entry_keeps_the_page_open() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    show(&sim, 3, "ENGINE");
    sample_page(&mut rt, 0.1);
    press(&mut rt, 10);
    press(&mut rt, 2);
    assert_eq!(rt.eis.editor.proposed, 26.0);
    press(&mut rt, 16);
    // The simulator stops taking totalizer writes.
    sim.with(INIT_KG, |v| v.writable = false);
    assert_eq!(press(&mut rt, 10), 0);
    assert!(rt.eis.fuel_write_error);
    assert!(!rt.eis.editor.plan.verified);
    assert_eq!(rt.eis.fuel_stage, 2.0);
    assert_eq!(sim.value(INIT_KG).f[0], 100.0);
    assert_eq!(sim.value(USED_KG).writes, 0);
}

#[test]
fn keypad_keys_pass_through_without_an_entry() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    show(&sim, 3, "ENGINE");
    sample_page(&mut rt, 0.1);
    assert_eq!(press(&mut rt, 19), 1);
    // The engine page's own keys are kept, but not the ENGINE key.
    assert_eq!(press(&mut rt, 3), 0);
    assert_eq!(rt.eis.declutter_on, 1.0);
    assert_eq!(press(&mut rt, 0), 1);
    assert_eq!(rt.eis.declutter_on, 0.0);
    // With an entry open the keypad types, unless it tunes the radios.
    toggle_wb(&mut rt);
    assert_eq!(press(&mut rt, 19), 0);
    sim.set_int("sim/cockpit/g1000/gcu478_input_sel", 0, 1);
    assert_eq!(press(&mut rt, 19), 1);
    // Elsewhere every key goes to the simulator.
    reset_keys(&mut rt);
    show(&sim, 0, "NAV MAP");
    assert_eq!(press(&mut rt, 3), 1);
}

#[test]
fn a_held_key_stays_consumed_until_released() {
    let (mut rt, sim) = started();
    show(&sim, 3, "ENGINE");
    assert_eq!(key_event(&mut rt, 3, KeyPhase::Begin), 0);
    show(&sim, 0, "NAV MAP");
    assert_eq!(key_event(&mut rt, 3, KeyPhase::Continue), 0);
    assert_eq!(key_event(&mut rt, 3, KeyPhase::End), 0);
    assert!(!rt.eis.keys.consumed[3]);
}

#[test]
fn toggle_wb_opens_and_closes_the_loading_page() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    show(&sim, 0, "NAV MAP");
    toggle_wb(&mut rt);
    // No fuel figures yet.
    assert_eq!(rt.eis.fuel_stage, 0.0);
    sample_page(&mut rt, 0.1);
    toggle_wb(&mut rt);
    assert_eq!(rt.eis.fuel_stage, 2.0);
    assert!(rt.eis.editor.from_map);
    assert_eq!(rt.eis.wb_pilot, rt.eis.saved_plan.load[0]);
    toggle_wb(&mut rt);
    assert_eq!(rt.eis.fuel_stage, 0.0);
    assert_eq!(rt.eis.wb_zfw, 0.0);
}

#[test]
fn reset_forgets_the_flight() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    show(&sim, 3, "ENGINE");
    sample_page(&mut rt, 0.3);
    press(&mut rt, 3);
    rt.eis.fuel_write_error = true;
    assert!(rt.eis.fuel_endurance_hr != -1.0 || rt.eis.used_gal.is_finite());
    reset(&mut rt);
    let e = &rt.eis;
    assert!(!e.declutter && e.declutter_on == 0.0 && !e.fuel_write_error);
    assert_eq!(e.flash_seconds, 0.0);
    assert!(e.last_baro.is_nan() && e.used_gal.is_nan() && e.stats.remaining.is_nan());
    assert_eq!(e.gps_sources, -1.0);
    assert_eq!(
        (e.fuel_range_nm, e.fuel_economy, e.fuel_endurance_hr),
        (-1.0, -1.0, -1.0)
    );
    assert_eq!(e.wb_ete, -1.0);
}

fn entry(nav_ref: i32, latitude: f32, longitude: f32) -> FmsEntry {
    FmsEntry {
        known: true,
        nav_ref,
        latitude,
        longitude,
    }
}

fn plan(sim: &FakeSim) {
    *sim.fms.borrow_mut() = Some(FakeFms {
        plans: vec![
            vec![
                entry(10, 0.0, 0.0),
                entry(11, 0.0, 1.0),
                entry(12, 0.0, 2.0),
            ],
            Vec::new(),
            Vec::new(),
        ],
        destinations: vec![1],
        gps: 11,
    });
}

#[test]
fn the_route_estimate_reads_the_flight_plan() {
    let sim = FakeSim::new();
    assert!(destination_hours(&sim, 10.0, 100.0).is_nan());
    plan(&sim);
    let leg = route::leg_nm(
        &Fix {
            lat: 0.0,
            lon: 1.0,
            nav_ref: 11,
        },
        &Fix {
            lat: 0.0,
            lon: 2.0,
            nav_ref: 12,
        },
    );
    assert!((leg - 60.04).abs() < 0.01);
    assert_eq!(destination_hours(&sim, 10.0, 100.0), (10.0 + leg) / 100.0);
    assert!(destination_hours(&sim, f64::NAN, 100.0).is_nan());
    // A Direct-To off the plan.
    sim.fms.borrow_mut().as_mut().unwrap().gps = 40;
    assert!(destination_hours(&sim, 10.0, 100.0).is_nan());
    // An entry of unknown type.
    if let Some(fms) = sim.fms.borrow_mut().as_mut() {
        fms.gps = 11;
        fms.plans[0][2].known = false;
    }
    assert!(destination_hours(&sim, 10.0, 100.0).is_nan());
    // A loaded approach.
    if let Some(fms) = sim.fms.borrow_mut().as_mut() {
        fms.plans[0][2].known = true;
        fms.plans[2].push(entry(20, 0.0, 3.0));
    }
    assert!(destination_hours(&sim, 10.0, 100.0).is_nan());
}

#[test]
fn the_loading_page_estimates_time_to_the_destination() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    plan(&sim);
    show(&sim, 3, "ENGINE");
    sim.set_int("sim/cockpit2/radios/indicators/gps_has_dme", 0, 1);
    sim.set_int("sim/cockpit/radios/gps_fromto", 0, 1);
    sim.set_float(
        "sim/cockpit2/radios/indicators/gps_dme_distance_nm",
        0,
        10.0,
    );
    sim.set_float(
        "sim/flightmodel/position/groundspeed",
        0,
        (100.0 / KNOTS_PER_MPS) as f32,
    );
    rt.flight.gph = 10.0;
    sample_page(&mut rt, 0.1);
    // Nothing is estimated until the loading page is open.
    assert!(rt.eis.forecast.hours.is_nan());
    toggle_wb(&mut rt);
    sample_page(&mut rt, 0.1);
    let hours = rt.eis.forecast.hours;
    assert!((hours - 0.7004).abs() < 1e-3, "{hours}");
    assert_eq!(rt.eis.wb_ete, hours);
    assert_eq!(rt.eis.wb_estimated, 1.0);
    // On the ground the estimate is dropped.
    sim.set_int(GROUND, 0, 1);
    sample_page(&mut rt, 0.1);
    assert!(rt.eis.forecast.hours.is_nan());
    assert_eq!(rt.eis.wb_ete, -1.0);
}
