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

#[test]
fn the_engine_indicator_never_modifies_engine_or_maintenance_power() {
    let (mut rt, sim) = started();
    rt.electrics.adahrs_fed = [1.; 2];
    let f = &mut rt.flight;
    f.running = 1.;
    f.rpm = 2500.;
    f.oat = 15.;
    f.map_inhg = 20.;
    f.gph = 11.;
    f.pa = 0.;
    f.power_pct = 48.;
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power_available());
    assert_eq!(rt.eis.power.value(), Some(51.743));
    rt.flight.map_inhg = 24.;
    sample_page(&mut rt, 0.05);
    assert!((51.743..55.).contains(&rt.eis.power.value().unwrap()));
    assert_eq!(rt.flight.power_pct, 48.);
    let map = rt.eis.map_fail.name;
    sim.set_int(map, 0, 6);
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().is_none() && !rt.eis.power_available());
    sim.set_int(map, 0, 0);
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().unwrap() > 68.);
    let ff = rt.eis.ff_fail.name;
    sim.set_int(ff, 0, 6);
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().is_none() && rt.eis.power_available());
    assert_eq!(rt.eis.power_value(rt.flight.power_pct, false), 48.);
    sim.set_int(ff, 0, 0);
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().is_some());
    rt.flight.gph = 0.;
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().is_none());
    rt.flight.gph = 11.;
    sample_page(&mut rt, 0.05);
    assert!(rt.eis.power.value().is_some());
    reset(&mut rt);
    assert!(rt.eis.power.value().is_none());
    assert_eq!(rt.flight.power_pct, 48.);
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
    assert_eq!(KEYS.len(), 56);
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
    for i in 0..18 {
        assert_eq!(
            KEYS[i].command.replace("g1000n3", "g1000n1"),
            KEYS[PFD_FIRST + i].command
        );
    }
    assert!(KEYS[19..PFD_FIRST].iter().all(|key| key.gcu_code != 0));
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
fn annunciator_test_only_uses_mfd_status_softkey_nine() {
    let (mut rt, sim) = started();
    for title in [
        "NAV - DEFAULT NAV",
        "AUX - GPS STATUS",
        "AUX - SYSTEM SETUP",
        "",
    ] {
        show(&sim, 0, title);
        assert_eq!(press(&mut rt, 8), 1);
        assert!(!rt.cas.ann_test);
    }
    show(&sim, 0, "AUX - SYSTEM STATUS");
    assert_eq!(press(&mut rt, PFD_FIRST + 8), 1);
    assert_eq!(press(&mut rt, 7), 1);
    assert!(!rt.cas.ann_test);
    let frame = crate::eis::pages::draw(&mut rt, false).unwrap();
    assert_eq!(frame.extra, [[629, 93, 992, 117], [683, 742, 768, 768]]);
    let keys = frame.scene.softkeys.unwrap();
    assert_eq!(keys[8].label, "ANN TEST");
    assert!(!keys[8].lit);
    assert_eq!(key_event(&mut rt, 8, KeyPhase::Begin), 0);
    assert!(rt.cas.ann_test);
    let frame = crate::eis::pages::draw(&mut rt, false).unwrap();
    assert!(frame.scene.softkeys.unwrap()[8].lit);
    // Changing the page while held must still consume the release.
    show(&sim, 0, "AUX - GPS STATUS");
    cas::hold(&mut rt);
    assert!(!rt.cas.ann_test);
    assert_eq!(key_event(&mut rt, 8, KeyPhase::End), 0);
    let frame = crate::eis::pages::draw(&mut rt, false).unwrap();
    assert!(frame.extra.is_empty() && frame.scene.softkeys.is_none());
}

#[test]
fn annunciator_test_releases_on_cancel_power_reversion_or_interruption() {
    for reason in 0..8 {
        let (mut rt, sim) = started();
        show(&sim, 0, "AUX - SYSTEM STATUS");
        assert_eq!(press(&mut rt, 8), 0);
        assert!(rt.cas.ann_test);
        match reason {
            0 => assert_eq!(press(&mut rt, 8), 0),
            1 => sim.set_int(BACKUP, 1, 1),
            2 => sim.set_int(OVERLAY, 0, 2),
            3 => sim.with(BUS, |v| v.f[..3].fill(0.)),
            4 => rt.flight.enabled = 0.,
            5 => sim.set_int(rt.refs.replay.name, 0, 1),
            6 => reset(&mut rt),
            _ => sim.set_int(rt.eis.mfd_fail.name, 0, 6),
        }
        cas::hold(&mut rt);
        assert!(!rt.cas.ann_test, "reason {reason}");
        assert!(sim.pressed.borrow().is_empty());
    }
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
fn cold_eis_applies_gallery_and_supply_after_the_pump_curve() {
    let (mut rt, sim) = started();
    let pressure = "sim/cockpit2/engine/indicators/oil_pressure_psi";
    sim.set_float(pressure, 0, 66.0);
    rt.flight.rpm = 1600.0;
    rt.flight.oil_f = 62.6;
    rt.engine.models.oil_factor = 1.0;
    sample_page(&mut rt, 0.25);
    assert!((rt.eis.oil_psi - 102.).abs() < 1.);
    rt.engine.models.oil_factor = 0.2;
    sample_page(&mut rt, 0.25);
    assert!(rt.eis.oil_psi < 21.);
    rt.engine.models.oil_factor = 1.;
    sim.set_float(pressure, 0, 24.);
    sample_page(&mut rt, 0.25);
    assert_eq!(rt.eis.oil_psi, 24.);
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
    sim.set_float(ENGINE_KG, 0, 20.0);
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
    for name in [USED_KG, ENGINE_KG] {
        assert_eq!(sim.value(name).f[0], 20.0);
        assert_eq!(sim.value(name).writes, 0);
    }
    assert!(!rt.eis.fuel_write_error);
    assert_eq!(rt.eis.fuel_stage, 0.0);
    assert!(rt.eis.saved_plan.verified);
    let used = 20.0 * LB_PER_KG / 6.0;
    assert!((rt.eis.stats.remaining - (56.0 - used)).abs() < 1e-4);
    assert_eq!(rt.eis.used_gal, used);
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
fn five_second_integrity_indication_requires_a_loss_and_new_solution() {
    let (mut rt, sim) = started();
    let primary = rt.eis.gps1.name;
    sim.set_int(primary, 0, 6);
    sample_page(&mut rt, 0.1);
    sim.set_int(primary, 0, 0);
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.gps_recovery, 0.0);
    sim.set_int(rt.eis.gps2.name, 0, 6);
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.gps_recovery, 0.0);
    for _ in 0..2 {
        sim.set_int(primary, 0, 6);
        sample_page(&mut rt, 0.1);
        assert_eq!(rt.eis.gps_recovery, 0.0);
        sim.set_int(primary, 0, 0);
        sample_page(&mut rt, 0.1);
        assert_eq!(rt.eis.gps_recovery, 5.0);
        sim.set_int(rt.eis.gps2.name, 0, 0);
        for _ in 0..19 {
            sample_page(&mut rt, 0.25);
        }
        assert_eq!(rt.eis.gps_recovery, 0.25);
    }
    sample_page(&mut rt, 0.25);
    assert_eq!(rt.eis.gps_recovery, 0.0);
    reset(&mut rt);
    assert!(!rt.eis.gps_seen);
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
    // The X1000 can keep the active leg during an externally imposed
    // primary outage. GPS 2 still exists but no longer validates that leg.
    let primary = rt.eis.gps1.name;
    sim.set_int(primary, 0, 6);
    sample_page(&mut rt, 0.1);
    assert_eq!((rt.eis.gps_sources, rt.eis.gps_solution), (2.0, 0.0));
    assert_eq!(rt.eis.wb_ete, -1.0);
    assert_eq!(rt.eis.wb_estimated, 0.0);
    assert_eq!(rt.eis.fuel_range_nm, -1.0);
    assert!(rt.eis.fuel_endurance_hr > 0.0);
    sim.set_int(primary, 0, 0);
    rt.electrics.fault[crate::electrics::Fault::Gps1 as usize] = 1.0;
    sample_page(&mut rt, 0.1);
    assert_eq!((rt.eis.gps_sources, rt.eis.gps_solution), (2.0, 2.0));
    assert_eq!(rt.eis.wb_ete, hours);
    assert!(rt.eis.fuel_range_nm > 0.0);
    sim.set_int(rt.eis.gps2.name, 0, 6);
    sample_page(&mut rt, 0.1);
    assert_eq!((rt.eis.gps_sources, rt.eis.gps_solution), (0.0, 0.0));
    assert_eq!(rt.eis.wb_ete, -1.0);
    sim.set_int(rt.eis.gps2.name, 0, 0);
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.wb_ete, hours);
    // On the ground the estimate is dropped.
    sim.set_int(GROUND, 0, 1);
    sample_page(&mut rt, 0.1);
    assert!(rt.eis.forecast.hours.is_nan());
    assert_eq!(rt.eis.wb_ete, -1.0);
}

#[test]
fn combined_displays_own_independent_engine_and_system_menus() {
    let (mut rt, sim) = started();
    show(&sim, 0, "NAV - DEFAULT NAV");
    assert_eq!(press(&mut rt, PFD_FIRST), 1);
    assert_eq!(press(&mut rt, 0), 1);
    for i in 0..2 {
        sim.set_int(BACKUP, i, 1);
    }
    for first in [PFD_FIRST, 0] {
        let unit = usize::from(first == 0);
        assert_eq!(press(&mut rt, first), 0);
        assert_eq!(rt.eis.submenu[unit], Backup::Engine);
        assert_eq!(press(&mut rt, first + 1), 0);
        assert_eq!(rt.eis.submenu[unit], Backup::System);
        for i in 2..10 {
            assert_eq!(press(&mut rt, first + i), 0);
        }
        for i in 11..18 {
            assert_eq!(press(&mut rt, first + i), 1);
        }
        assert_eq!(rt.eis.submenu[unit], Backup::System);
    }
    assert_eq!(rt.eis.submenu, [Backup::System; 2]);
    assert_eq!(press(&mut rt, 0), 0);
    assert_eq!(rt.eis.submenu, [Backup::System, Backup::Engine]);
    assert_eq!(press(&mut rt, PFD_FIRST + 10), 0);
    assert_eq!(rt.eis.submenu, [Backup::Normal, Backup::Engine]);
    assert_eq!(press(&mut rt, 10), 0);
    assert_eq!(rt.eis.submenu, [Backup::Normal; 2]);
    for name in [INIT_KG, USED_KG, ENGINE_KG] {
        assert_eq!(sim.value(name).writes, 0);
    }
}

#[test]
fn back_returns_to_the_native_parent_and_clr_leaves_the_row_alone() {
    for base in [0, PFD_FIRST] {
        let (mut rt, sim) = started();
        show(&sim, 0, "PFD - PFD");
        sim.set_int(BACKUP, usize::from(base == 0), 1);
        for child in [1, 3, 9] {
            for code in [4, child, 11, 18, 1, 11, 11] {
                assert_eq!(press(&mut rt, base + code - 1), 1, "native code {code}");
            }
            assert_eq!(press(&mut rt, base), 0, "root engine");
            assert_eq!(press(&mut rt, base + 10), 0, "back");
        }
    }
}

#[test]
fn inset_off_and_four_transponder_digits_expose_the_root_engine_key() {
    for base in [0, PFD_FIRST] {
        let (mut rt, sim) = started();
        show(&sim, 0, "PFD - PFD");
        sim.set_int(BACKUP, usize::from(base == 0), 1);
        for keys in [&[2, 1][..], &[8, 8, 2, 3, 1, 1], &[8, 8, 2, 10, 2, 3, 1, 1]] {
            for code in keys {
                assert_eq!(press(&mut rt, base + code - 1), 1);
            }
            assert_eq!(press(&mut rt, base), 0, "root engine");
            assert_eq!(press(&mut rt, base + 10), 0);
        }
    }
}

#[test]
fn native_pfd_menus_persist_across_reversion_and_normal_mfd_keys_stay_independent() {
    let (mut rt, sim) = started();
    show(&sim, 0, "NAV - DEFAULT NAV");
    assert_eq!(press(&mut rt, PFD_FIRST + 3), 1); // PFD before backup
    sim.set_int(BACKUP, 0, 1);
    sim.set_int(BACKUP, 1, 1);
    assert_eq!(press(&mut rt, PFD_FIRST), 1); // SYN VIS
    assert_eq!(press(&mut rt, 3), 1); // PFD on the MFD
    assert_eq!(press(&mut rt, 2), 1); // WIND
    sim.set_int(BACKUP, 0, 0);
    sim.set_int(BACKUP, 1, 0);
    sample_page(&mut rt, 0.1);
    assert_eq!(press(&mut rt, 10), 1); // native MAP, unrelated
    assert_eq!(press(&mut rt, PFD_FIRST + 10), 1);
    assert_eq!(press(&mut rt, PFD_FIRST + 10), 1);
    sim.set_int(BACKUP, 0, 1);
    sim.set_int(BACKUP, 1, 1);
    assert_eq!(press(&mut rt, PFD_FIRST), 0);
    assert_eq!(press(&mut rt, 10), 1); // WIND -> PFD
    assert_eq!(press(&mut rt, 0), 1); // SYN VIS
    assert_eq!(press(&mut rt, 10), 1);
    assert_eq!(press(&mut rt, 10), 1);
    assert_eq!(press(&mut rt, 0), 0);
    assert_eq!(rt.eis.submenu, [Backup::Engine; 2]);
}

#[test]
fn underlying_keys_and_held_presses_keep_their_owner_across_display_changes() {
    let (mut rt, sim) = started();
    sim.set_int(BACKUP, 0, 1);
    // INSET OFF exits directly. SYN VIS takes two BACK presses.
    for keys in [&[2, 1][..], &[3, 1, 11], &[4, 1, 11, 11], &[8, 1, 11]] {
        for code in keys {
            assert_eq!(press(&mut rt, PFD_FIRST + code - 1), 1);
        }
        assert_eq!(rt.eis.keys.native[0], Native::Root);
    }
    assert_eq!(key_event(&mut rt, PFD_FIRST, KeyPhase::Begin), 0);
    assert_eq!(rt.eis.submenu[0], Backup::Engine);
    sim.set_int(BACKUP, 0, 0);
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.submenu, [Backup::Normal; 2]);
    assert_eq!(key_event(&mut rt, PFD_FIRST, KeyPhase::Continue), 0);
    assert_eq!(key_event(&mut rt, PFD_FIRST, KeyPhase::End), 0);
    assert_eq!(press(&mut rt, PFD_FIRST), 1);
    sim.set_int(BACKUP, 1, 1);
    assert_eq!(press(&mut rt, 0), 0);
    sim.with(BUS, |v| v.f[..3].fill(0.0));
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.submenu, [Backup::Normal; 2]);
    assert_eq!(press(&mut rt, 0), 1);
}

#[test]
fn selections_live_on_their_own_gdu_and_only_on_sensor_keys() {
    let (mut rt, sim) = started();
    let key = |rt: &mut Runtime, base: usize, k: usize| {
        assert_eq!(press(rt, base + k - 1), 1);
    };
    rt.electrics.adahrs_fed = [1.0; 2];
    show(&sim, 0, "NAV - DEFAULT NAV");
    for k in [4, 7, 11] {
        key(&mut rt, PFD_FIRST, k);
    }
    assert_eq!(rt.eis.sensors.selected[0], Default::default());
    for k in [3, 4, 7, 11] {
        key(&mut rt, PFD_FIRST, k);
    }
    sim.set_int("sim/operation/failures/rel_adc_comp", 0, 6);
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.missing_air(false), (false, false));
    assert_eq!(rt.eis.missing_air(true), (true, true));
    for i in 0..2 {
        sim.set_int(BACKUP, i, 1);
    }
    for k in [3, 4, 6, 11] {
        key(&mut rt, 0, k);
    }
    sample_page(&mut rt, 0.1);
    assert_eq!(rt.eis.missing_air(true), (false, false));
    assert_eq!(
        rt.eis.sensors.selected.map(|s| (s.adc, s.ahrs)),
        [(1, 1), (1, 0)]
    );
    // Engine submenu keys have other meanings even in reversion.
    for k in [1, 3, 6, 11] {
        assert_eq!(press(&mut rt, PFD_FIRST + k - 1), 0);
    }
    assert_eq!(
        rt.eis.sensors.selected.map(|s| (s.adc, s.ahrs)),
        [(1, 1), (1, 0)]
    );
    reset_keys(&mut rt);
    assert_eq!(rt.eis.sensors.selected[0].adc, 1);
    reset(&mut rt);
    assert_eq!(rt.eis.sensors.selected, [Default::default(); 2]);
}

#[test]
fn pilot_native_row_survives_hidden_instruments_and_field_suspension() {
    let (mut rt, sim) = started();
    let key = |rt: &mut Runtime, base: usize, k: usize| {
        assert_eq!(press(rt, base + k - 1), 1);
    };
    for k in [3, 4, 7] {
        key(&mut rt, PFD_FIRST, k);
    }
    rt.eis.selected = 0.0;
    key(&mut rt, PFD_FIRST, 3);
    assert_eq!(rt.eis.sensors.selected[0].adc, 0);
    key(&mut rt, PFD_FIRST, 4);
    rt.eis.selected = 1.0;
    rt.flight.enabled = 0.0;
    for _ in 0..3 {
        suspend(&mut rt);
        assert_eq!(rt.eis.sensors.selected[0].adc, 1);
        assert_eq!(rt.eis.sensors.selected[0].ahrs, 1);
        assert_eq!(rt.eis.keys.native[0], Native::Sensor);
    }
    key(&mut rt, PFD_FIRST, 6);
    suspend(&mut rt);
    assert_eq!(rt.eis.sensors.selected[0].ahrs, 0);
    sim.set_int(BACKUP, 1, 1);
    for k in [3, 7, 11] {
        key(&mut rt, 0, k);
    }
    rt.flight.enabled = 1.0;
    assert_eq!(
        rt.eis.sensors.selected.map(|s| (s.adc, s.ahrs)),
        [(1, 0), (0, 1)]
    );
    assert!(rt.eis.keys.uncertain);
    assert!(sim.pressed.borrow().is_empty());
    sim.set_int(rt.eis.pfd_fail.name, 0, 6);
    key(&mut rt, PFD_FIRST, 3);
    assert_eq!(rt.eis.sensors.selected[0].adc, 1);
    reset(&mut rt);
    assert_eq!(rt.eis.sensors.selected, [Default::default(); 2]);
    assert!(!rt.eis.keys.uncertain);
}

const PILOT_PAGE: &str = "sim/cockpit/g1000/g1000_n1_page";
const SPIN: &str = "sim/cockpit/gyros/gyr_spin";

fn dual_aligned() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = started();
    rt.electrics.adahrs_fed = [1.0; 2];
    sim.with(PILOT_PAGE, |v| v.b = b"PFD - PFD".to_vec());
    sim.with(SPIN, |v| v.f[..2].fill(0.987));
    for _ in 0..12 {
        sample_page(&mut rt, 0.1);
    }
    assert!(rt.eis.sensors.dual_seconds >= 1.0);
    (rt, sim)
}

fn lose_primary(rt: &mut Runtime, sim: &FakeSim, owned: bool) {
    rt.electrics.adahrs_fed[0] = 0.0;
    for c in &mut rt.electrics.consumers {
        if c.a == sr20g6_core::elec::Breaker::Adahrs1 {
            c.fault.owned = owned;
            sim.set_int(c.fault.path, 0, 6);
        }
    }
    sim.set_float(SPIN, 0, 0.0);
    sim.set_int("sim/cockpit/gyros/gyr_flag", 0, 1);
    sample_page(rt, 0.1);
}

#[test]
fn primary_power_loss_transfers_only_attitude_once_and_respects_the_next_pilot_selection() {
    let (mut rt, sim) = dual_aligned();
    lose_primary(&mut rt, &sim, true);
    let selected = rt.eis.sensors.selected[0];
    assert_eq!((selected.adc, selected.ahrs), (0, 1));
    assert_eq!(rt.eis.sensors.selected[1], Default::default());
    assert!(rt.eis.bad_adc && rt.eis.bad_oat);
    assert_eq!(rt.eis.sensors.transfers, 1);
    assert_eq!(
        *sim.pressed.borrow(),
        [3, 7, 11].map(|k| KEYS[PFD_FIRST + k - 1].command)
    );
    for k in [3, 6, 11] {
        assert_eq!(press(&mut rt, PFD_FIRST + k - 1), 1);
    }
    for _ in 0..25 {
        sample_page(&mut rt, 0.1);
    }
    assert_eq!(rt.eis.sensors.selected, [Default::default(); 2]);
    assert_eq!(sim.pressed.borrow().len(), 3);
    reset(&mut rt);
    assert_eq!(rt.eis.sensors.transfers, 0);
}

#[test]
fn uncertain_frames_never_send_a_partial_or_delayed_sequence() {
    for guard in 0..17 {
        let (mut rt, sim) = dual_aligned();
        match guard {
            0 => sim.set_float(SPIN, 1, 0.81),
            1 => sim.set_int("sim/cockpit/gyros/gyr_flag", 1, 1),
            2 => sim.set_int("sim/graphics/VR/enabled", 0, 1),
            3 => sim.with(PILOT_PAGE, |v| v.b = b"FPL - ACTIVE FLIGHT PLAN".to_vec()),
            4 => rt.eis.keys.native[0] = Native::Sensor,
            5 => rt.eis.keys.native[0] = Native::Code(2),
            6 => rt.eis.keys.uncertain = true,
            7 => rt.eis.keys.pilot_held = 1,
            8 => rt.eis.sensors.dual_seconds = 0.99,
            9 => sim.set_int(BACKUP, 0, 1),
            10 => sim.set_int("sim/cockpit/g1000/g1000_n1_overlay", 0, 2),
            11 => sim.set_int("sim/operation/failures/rel_g_arthorz_2", 0, 6),
            12 => sim.set_int("sim/operation/failures/rel_adc_comp_2", 0, 6),
            13 => sim
                .missing
                .borrow_mut()
                .push(KEYS[PFD_FIRST + 10].command.into()),
            14 => sim.set_int("sim/time/paused", 0, 1),
            15 => rt.eis.sensors.selected[0].press(7),
            _ => {} // external power loss not owned by Field
        }
        lose_primary(&mut rt, &sim, guard != 16);
        rt.eis.keys.native[0] = Native::Root;
        sim.set_float(SPIN, 1, 0.987);
        sim.set_int(BACKUP, 0, 0);
        for _ in 0..20 {
            sample_page(&mut rt, 0.1);
        }
        assert_eq!(rt.eis.sensors.transfers, 0, "guard {guard}");
        assert!(sim.pressed.borrow().is_empty(), "guard {guard}");
    }
}

#[test]
fn loss_of_engine_data_holds_the_count_and_air_data_loss_only_removes_power() {
    let (mut rt, sim) = started();
    rt.electrics.adahrs_fed = [1.0, 1.0];
    rt.flight.running = 1.0;
    rt.flight.gph = 10.0;
    sim.set_float(INIT_KG, 0, 100.0);
    sim.set_float(USED_KG, 0, 5.0);
    sample_page(&mut rt, 0.1);
    let saved = rt.eis.stats;
    assert!(saved.hours > 0.0 && rt.eis.power_available());
    sim.set_int("sim/operation/failures/rel_g_gea", 0, 6);
    for used in [6., 7., 8.] {
        sim.set_float(USED_KG, 0, used);
        sample_page(&mut rt, 0.1);
        let held = rt.eis.stats;
        assert_eq!((held.used, held.remaining), (saved.used, saved.remaining));
        assert!(held.economy.is_nan() && held.hours.is_nan() && held.range.is_nan());
        assert!(!can_set_fuel(&rt) && !rt.eis.power_available());
    }
    sim.set_int("sim/operation/failures/rel_g_gea", 0, 0);
    sample_page(&mut rt, 0.1);
    assert!((rt.eis.stats.used - saved.used).abs() < 1e-8 && rt.eis.power_available());
    sim.set_float(USED_KG, 0, 9.);
    sim.set_int("sim/operation/failures/rel_adc_comp", 0, 6);
    sample_page(&mut rt, 0.1);
    assert!(!rt.eis.power_available() && rt.eis.bad_oat);
    assert_eq!(rt.eis.sensors.comparison.missing, 3);
    assert_eq!(press(&mut rt, PFD_FIRST + 2), 1);
    assert_eq!(press(&mut rt, PFD_FIRST + 3), 1);
    assert_eq!(press(&mut rt, PFD_FIRST + 10), 1);
    sample_page(&mut rt, 0.1);
    assert!(rt.eis.power_available() && !rt.eis.bad_oat);
    assert_eq!(rt.eis.missing_air(true), (true, true));
    sim.set_int("sim/operation/failures/rel_adc_comp_2", 0, 6);
    sample_page(&mut rt, 0.1);
    assert!(!rt.eis.power_available() && !rt.eis.bad_map && !rt.eis.bad_rpm);
    assert!((rt.eis.used_gal - LB_PER_KG).abs() < 1e-8 && rt.eis.stats.hours.is_finite());
    assert_eq!(sim.value(USED_KG).writes, 0);
    reset(&mut rt);
    read_totalizer(&mut rt);
    assert!((rt.eis.used_gal - 1.5 * LB_PER_KG).abs() < 1e-8);
}

#[test]
fn loss_of_flow_drops_a_pending_fuel_change_but_keeps_load_edits() {
    let (mut rt, sim) = started();
    fuelled(&sim);
    sim.set_float(USED_KG, 0, 10.0);
    show(&sim, 3, "ENGINE");
    sample_page(&mut rt, 0.1);
    let original = 100.0 * LB_PER_KG / 6.0;
    assert_eq!(press(&mut rt, 10), 0);
    assert_eq!(press(&mut rt, 2), 0); // Tabs, only staged
    assert_eq!(press(&mut rt, 10), 0);
    assert_eq!(rt.eis.editor.proposed, 26.0);
    rt.eis.editor.plan.load[0] = 175.0;
    for already_open in [true, false] {
        sim.set_int("sim/operation/failures/rel_FF_ind0", 0, 6);
        sample_page(&mut rt, 0.1);
        if !already_open {
            assert_eq!(press(&mut rt, 10), 0); // Direct to W&B while failed
            assert_eq!(rt.eis.fuel_stage, 2.0);
        }
        assert!(rt.eis.bad_flow && !rt.eis.editor.changed_fuel);
        let pilot = rt.eis.editor.plan.load[0];
        if already_open {
            assert_eq!(pilot, 175.0);
        }
        assert!(rt.eis.sheet_result.current.lb.is_nan());
        assert!((rt.eis.wb_ramp - rt.eis.wb_zfw - original * 6.0).abs() < 0.001);
        assert_eq!(press(&mut rt, 6), 0);
        assert_eq!(rt.eis.fuel_stage, 2.0);
        sim.set_int("sim/operation/failures/rel_FF_ind0", 0, 0);
        sample_page(&mut rt, 0.1);
        assert_eq!(press(&mut rt, 6), 0);
        assert_eq!(rt.eis.fuel_stage, 1.0);
        assert_eq!(rt.eis.editor.plan.load[0], pilot);
        assert!((rt.eis.editor.proposed - original).abs() < 1e-6);
        assert!((rt.eis.editor.prior_fuel - original).abs() < 1e-6);
        assert_eq!(press(&mut rt, 1), 0); // Full, then Undo
        assert_eq!(press(&mut rt, 9), 0);
        assert!(!rt.eis.editor.changed_fuel);
        assert!((rt.eis.editor.proposed - original).abs() < 1e-6);
        assert_eq!(press(&mut rt, 17), 0); // CLR
        assert_eq!(rt.eis.fuel_stage, 0.0);
    }
    assert_eq!(sim.value(INIT_KG).writes, 0);
    assert_eq!(sim.value(USED_KG).writes, 0);
}

#[test]
fn blank_assist_key_does_not_change_declutter() {
    for channel in ["rel_FF_ind0", "rel_EGT_ind_0", "rel_g_gea"] {
        let (mut rt, sim) = started();
        rt.flight.running = 1.0;
        show(&sim, 3, "ENGINE");
        sim.set_int(&format!("sim/operation/failures/{channel}"), 0, 6);
        sample_page(&mut rt, 0.1);
        assert!(!rt.eis.assist_available());
        assert_eq!(press(&mut rt, 3), 0);
        assert!(rt.eis.declutter);
        assert_eq!(press(&mut rt, 5), 0);
        assert!(rt.eis.declutter && !rt.eis.assist.on);
    }
}
