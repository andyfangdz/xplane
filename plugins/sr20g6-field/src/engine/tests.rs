use super::*;
use crate::{commands::Action, flight::RATED, runtime::testing::runtime, sim::fake::FakeSim};
use std::path::Path;

/// A folder of its own under the system's temporary folder, removed on drop.
struct Folder(PathBuf);

impl Folder {
    fn new(name: &str) -> Self {
        let path =
            std::env::temp_dir().join(format!("sr20g6-field-engine-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&path);
        std::fs::create_dir_all(&path).expect("temporary folder");
        Self(path)
    }

    fn file(&self) -> PathBuf {
        self.0.join("condition-v1.txt")
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

const SFC: [&str; 4] = [
    "sim/aircraft/overflow/SFC_best_pwr_lo_recip",
    "sim/aircraft/overflow/SFC_best_pwr_hi_recip",
    "sim/aircraft/overflow/SFC_best_eco_lo_recip",
    "sim/aircraft/overflow/SFC_best_eco_hi_recip",
];
const RATED_REF: &str = "sim/aircraft2/engine/max_power_limited_watts";

/// An engine running at 2500 RPM and 24 inHg at 4000 ft.
fn running(sim: &FakeSim) {
    sim.set_float("sim/operation/misc/frame_rate_period", 0, 0.05);
    sim.set_int("sim/flightmodel/engine/ENGN_running", 0, 1);
    sim.set_float(
        "sim/flightmodel/engine/ENGN_tacrad",
        0,
        (2500.0 / 9.549296586) as f32,
    );
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 0.8);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 0.9);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 24.0);
    sim.set_float(
        "sim/flightmodel/engine/ENGN_FF_",
        0,
        (10.0 / (LB_PER_KG * 600.0)) as f32,
    );
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 4000.0
    });
    sim.set_float("sim/weather/aircraft/temperature_ambient_deg_c", 0, 7.0);
    sim.set_float("sim/flightmodel/weight/m_total", 0, 1300.0);
    sim.set_float("sim/flightmodel/position/true_airspeed", 0, 60.0);
    sim.set_float("sim/flightmodel/position/indicated_airspeed", 0, 110.0);
    sim.set_float("sim/flightmodel/engine/ENGN_oil_temp_c", 0, 180.0);
    sim.set_float("sim/flightmodel/engine/ENGN_oil_press_psi", 0, 60.0);
    sim.set_float("sim/flightmodel/engine/ENGN_fuel_press_psi", 0, 25.0);
    for n in 0..4 {
        sim.set_float("sim/flightmodel2/engines/CHT_CYL_cel", n, 180.0);
        sim.set_float("sim/flightmodel2/engines/EGT_CYL_cel", n, 700.0);
    }
    sim.set_float("sim/flightmodel/weight/m_fuel", 0, 40.0);
    sim.set_float("sim/flightmodel/weight/m_fuel", 1, 40.0);
    sim.set_float("sim/flightmodel2/engines/prop_pitch_deg", 0, 15.0);
    sim.set_float("sim/aircraft/prop/acf_min_pitch", 0, 10.0);
    sim.set_float("sim/aircraft/prop/acf_max_pitch", 0, 30.0);
    sim.set_float(RATED_REF, 0, RATED as f32);
    sim.set_float(
        "sim/cockpit2/engine/indicators/power_watts",
        0,
        (0.6 * RATED) as f32,
    );
    for name in SFC {
        sim.set_float(name, 0, 4.0e-7);
    }
}

fn started(folder: &Folder) -> (Runtime, std::rc::Rc<FakeSim>, Board) {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(start(&mut rt, folder.file(), &mut board, &mut commands));
    (rt, sim, board)
}

#[test]
fn start_publishes_the_fields_and_commands() {
    let folder = Folder::new("start");
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(start(&mut rt, folder.file(), &mut board, &mut commands));
    assert_eq!(
        rt.flight.state_file.as_deref(),
        Some(folder.file().as_path())
    );
    assert_eq!(board.entries()[0].key, "version");
    assert_eq!(board.read(&rt, "version"), Some(124.0));
    // The engine's own values come first; the electrical and systems values follow.
    assert_eq!(board.entries()[fields().len() - 1].key, "flaps_pct");
    assert!(board.len() > fields().len());
    assert_eq!(commands.action("compare"), Some(Action::Panel(5)));
    assert!(rt.instruments.available);
    assert!(rt.engine.wing.efficiency.bound());
    assert_eq!(
        sim.logged.borrow().last().map(String::as_str),
        Some("[SR20 G6] Field Edition 1.24 loaded\n")
    );

    // A second start finds every name taken.
    assert!(!start(&mut rt, folder.file(), &mut board, &mut commands));
}

#[test]
fn start_refuses_without_a_required_dataref() {
    let (mut rt, sim) = runtime();
    sim.missing
        .borrow_mut()
        .push("sim/flightmodel/weight/m_total".into());
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(!start(
        &mut rt,
        PathBuf::from("unused"),
        &mut board,
        &mut commands
    ));
    assert!(board.is_empty());
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Missing sim/flightmodel/weight/m_total\n"]
    );
}

#[test]
fn read_only_optional_datarefs_are_left_alone() {
    let folder = Folder::new("optional");
    let (mut rt, sim) = runtime();
    sim.with("sim/aircraft/engine/acf_mpmax", |v| v.writable = false);
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(start(&mut rt, folder.file(), &mut board, &mut commands));
    assert!(!rt.engine.intake_air.reference.bound());
    assert!(rt.engine.windmill.friction.bound());
}

#[test]
fn sample_accepts_a_running_engine() {
    let (mut rt, sim) = runtime();
    running(&sim);
    assert!(sample(&mut rt));
    let f = &rt.flight;
    assert_eq!(f.running, 1.0);
    assert!((f.rpm - 2500.0).abs() < 0.01);
    assert!((f.gph - 10.0).abs() < 1e-5);
    assert_eq!(f.pa, 4000.0);
    assert!((f.lb - 1300.0 * LB_PER_KG).abs() < 1e-9);
    assert_eq!(f.ias, 110.0);
    assert_eq!(f.cht_f, [356.0; 4]);
    assert!((f.fuel_gal[0] - 40.0 * LB_PER_KG / 6.0).abs() < 1e-9);
    assert!((f.power_pct - 60.0).abs() < 1e-4);
    assert_eq!(f.park, 0.0);
}

#[test]
fn sample_uses_the_calibrated_airspeed_while_it_is_held() {
    let (mut rt, sim) = runtime();
    running(&sim);
    rt.instruments.owned = 1.0;
    rt.instruments.calibrated = 97.5;
    assert!(sample(&mut rt));
    assert_eq!(rt.flight.ias, 97.5);
}

#[test]
fn sample_rejects_unusable_frames() {
    type Spoil = fn(&mut Runtime, &FakeSim);
    let cases: [(&str, Spoil); 7] = [
        ("starter unreadable", |rt, _| rt.refs.starter.unbind()),
        ("key unreadable", |rt, _| rt.refs.key_position.unbind()),
        ("oil pressure", |_, sim| {
            sim.set_float("sim/flightmodel/engine/ENGN_oil_press_psi", 0, f32::NAN)
        }),
        ("cylinder head", |_, sim| {
            sim.set_float("sim/flightmodel2/engines/CHT_CYL_cel", 2, f32::INFINITY)
        }),
        ("no mass", |_, sim| {
            sim.set_float("sim/flightmodel/weight/m_total", 0, 0.0)
        }),
        ("mixture", |_, sim| {
            sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.2)
        }),
        ("reverse rotation", |_, sim| {
            sim.set_int("sim/flightmodel/engine/ENGN_running", 0, 0);
            sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, -10.0);
        }),
    ];
    for (name, spoil) in cases {
        let (mut rt, sim) = runtime();
        running(&sim);
        spoil(&mut rt, &sim);
        assert!(!sample(&mut rt), "{name}");
    }
}

#[test]
fn a_stopped_propeller_rocking_back_counts_as_stopped() {
    let (mut rt, sim) = runtime();
    running(&sim);
    sim.set_int("sim/flightmodel/engine/ENGN_running", 0, 0);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, -1.0);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    assert!(sample(&mut rt));
    assert_eq!(rt.flight.rpm, 0.0);
    assert_eq!(rt.flight.park, 1.0);
}

#[test]
fn a_running_frame_drives_the_engine_and_publishes_it() {
    let folder = Folder::new("running");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);

    assert_eq!(board.read(&rt, "active"), Some(1.0));
    assert_eq!(board.read(&rt, "aircraft_match"), Some(1.0));
    assert_eq!(board.read(&rt, "coupled"), Some(1.0));
    assert!((board.read(&rt, "rpm").unwrap() - 2500.0).abs() < 0.01);
    assert_eq!(board.read(&rt, "deck"), Some(1.0));
    assert!(rt.flight.have_sample && rt.flight.loaded && rt.flight.dirty);
    assert!(!rt.flight.bad_state);

    // The overrides are held and the engine side follows the lever.
    assert_eq!(
        sim.value("sim/operation/override/override_throttles").i[0],
        1
    );
    assert_eq!(
        sim.value("sim/operation/override/override_prop_pitch").i[0],
        1
    );
    let opening = sim.value("sim/flightmodel/engine/ENGN_thro_use");
    assert_eq!(opening.writes, 1);
    assert_eq!(opening.f[0], (0.8_f64 / 0.875) as f32);
    assert_eq!(
        sim.value("sim/flightmodel/engine/POINT_pitch_deg_use")
            .writes,
        1
    );
    assert_eq!(board.read(&rt, "governor_rpm"), Some(2500.0));

    // The power limit and fuel map are written.
    let rated = sim.value(RATED_REF);
    assert_eq!(rated.writes, 1);
    assert_eq!(rated.f[0], rt.engine.written);
    assert!(SFC.iter().all(|name| sim.value(name).writes == 1));
    assert!(board.read(&rt, "bsfc_ratio").unwrap() > 1.0);
    assert_eq!(board.read(&rt, "cruise_valid"), Some(1.0));
}

#[test]
fn pause_holds_everything_as_it_stands() {
    let folder = Folder::new("pause");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    let written = rt.engine.written;
    let hours = rt.flight.condition.hours;
    let opening = sim.value("sim/flightmodel/engine/ENGN_thro_use").writes;
    sim.set_int("sim/time/paused", 0, 1);
    for _ in 0..10 {
        flight_loop(&mut rt);
    }
    // Overrides, power limit and fuel map stay; nothing advances.
    assert_eq!((rt.flight.active, rt.flight.coupled), (1.0, 1.0));
    assert!(rt.flight.have_sample);
    assert_eq!(
        sim.value("sim/operation/override/override_throttles").i[0],
        1
    );
    assert_eq!(sim.value(RATED_REF).f[0], written);
    assert!(SFC.iter().all(|name| sim.value(name).f[0] != 4.0e-7));
    assert_eq!(rt.flight.condition.hours, hours);
    assert_eq!(
        sim.value("sim/flightmodel/engine/ENGN_thro_use").writes,
        opening
    );
    // Resumed: the next frame carries on from the held state.
    sim.set_int("sim/time/paused", 0, 0);
    flight_loop(&mut rt);
    assert_eq!(rt.flight.active, 1.0);
    assert!(rt.flight.condition.hours > hours);
}

#[test]
fn the_step_follows_simulated_time() {
    let folder = Folder::new("speed");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    let at = |rt: &Runtime| rt.flight.condition.hours;
    let before = at(&rt);
    flight_loop(&mut rt);
    let once = at(&rt) - before;
    sim.set_float("sim/time/sim_speed_actual", 0, 4.0);
    let before = at(&rt);
    flight_loop(&mut rt);
    let fourfold = at(&rt) - before;
    assert!((fourfold / once - 4.0).abs() < 1e-6, "{once} {fourfold}");
    // 0.05 s at 32x is 1.6 s: rejected as a hitch, without forgetting the flight.
    sim.set_float("sim/time/sim_speed_actual", 0, 32.0);
    flight_loop(&mut rt);
    assert!(rt.flight.have_sample && rt.flight.active == 0.0);
}

#[test]
fn the_running_clock_sets_the_step() {
    let folder = Folder::new("clock");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    let clock = "sim/time/total_running_time_sec";
    sim.set_float(clock, 0, 100.0);
    flight_loop(&mut rt);
    let at = |rt: &Runtime| rt.flight.condition.hours * 3600.0;
    // A slowed or accelerated simulator: 0.2 simulated seconds whatever
    // the frame period says.
    let before = at(&rt);
    sim.set_float(clock, 0, 100.2);
    flight_loop(&mut rt);
    assert!(
        (at(&rt) - before - 0.2).abs() < 1e-4,
        "{}",
        at(&rt) - before
    );
    // No simulated time: everything holds, nothing is released.
    let written = rt.engine.written;
    let before = at(&rt);
    flight_loop(&mut rt);
    assert_eq!(at(&rt), before);
    assert_eq!(rt.engine.written, written);
    assert!(rt.flight.have_sample && rt.flight.active == 1.0);
}

#[test]
fn overrides_held_by_another_writer_leave_the_rest_running() {
    let folder = Folder::new("overrides");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_int("sim/operation/override/override_throttles", 0, 1);
    flight_loop(&mut rt);
    // The governor stands down; the power limit and fuel map still work.
    assert_eq!((rt.flight.active, rt.flight.coupled), (1.0, 0.0));
    assert_eq!(board.read(&rt, "conflict"), Some(1.0));
    assert!(rt.engine.written != 0.0);
    assert!(
        sim.logged
            .borrow()
            .iter()
            .any(|line| line.contains("throttle and propeller overrides"))
    );
    // Let go: two seconds later the plugin takes the overrides back.
    sim.set_int("sim/operation/override/override_throttles", 0, 0);
    for _ in 0..30 {
        flight_loop(&mut rt);
    }
    assert_eq!(rt.flight.coupled, 0.0);
    for _ in 0..20 {
        flight_loop(&mut rt);
    }
    assert_eq!(rt.flight.coupled, 1.0);
    assert_eq!(board.read(&rt, "conflict"), Some(0.0));
    assert!(
        sim.logged
            .borrow()
            .iter()
            .any(|line| line.contains("let go"))
    );
}

#[test]
fn an_override_released_by_another_writer_frees_both_until_they_are_quiet() {
    for taken in ["override_throttles", "override_prop_pitch"] {
        let folder = Folder::new(taken);
        let (mut rt, sim, _) = started(&folder);
        running(&sim);
        flight_loop(&mut rt);
        assert_eq!(rt.flight.coupled, 1.0);
        sim.set_int(&format!("sim/operation/override/{taken}"), 0, 0);
        flight_loop(&mut rt);
        assert_eq!((rt.flight.active, rt.flight.coupled), (1.0, 0.0));
        for name in ["override_throttles", "override_prop_pitch"] {
            let held = sim.value(&format!("sim/operation/override/{name}")).i[0];
            assert_eq!(held, 0, "{name} left behind after {taken}");
        }
        for _ in 0..50 {
            flight_loop(&mut rt);
        }
        assert_eq!(rt.flight.coupled, 1.0, "{taken}");
    }
}

#[test]
fn the_plugin_takes_back_only_the_engine_failure_it_raised() {
    const FAILURE: &str = "sim/operation/failures/rel_engfai0";
    let folder = Folder::new("seizure");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_int(FAILURE, 0, 0);
    models::bind(&mut rt);
    flight_loop(&mut rt);
    rt.engine.models.oil.seized = true;
    flight_loop(&mut rt);
    assert_eq!(sim.value(FAILURE).i[0], 6);
    assert!(board.write(&mut rt, "enabled", 0.0));
    assert_eq!(sim.value(FAILURE).i[0], 0);
    // Somebody else's failure stays, through a disable and a new flight.
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_int(FAILURE, 0, 6);
    models::bind(&mut rt);
    flight_loop(&mut rt);
    assert!(board.write(&mut rt, "enabled", 0.0));
    message(&mut rt, Message::AirportLoaded);
    assert_eq!(sim.value(FAILURE).i[0], 6);
}

#[test]
fn only_the_oil_model_wears_the_engine_after_a_pump_failure() {
    const LUBRICATION: &str = "sim/flightmodel/engine/ENGN_oil_lube_rat";
    const PUMP: &str = "sim/operation/failures/rel_oilpmp0";
    let folder = Folder::new("lubrication");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_float(LUBRICATION, 0, 0.8);
    models::bind(&mut rt);
    // The simulator's own ratio is left alone while its pump works.
    flight_loop(&mut rt);
    assert_eq!(sim.value(LUBRICATION).f[0], 0.8);
    sim.set_int(PUMP, 0, 6);
    flight_loop(&mut rt);
    assert_eq!(sim.value(LUBRICATION).f[0], 1.0);
    // Switched off, the simulator's engine wears as it likes.
    assert!(board.write(&mut rt, "enabled", 0.0));
    sim.set_float(LUBRICATION, 0, 0.7);
    flight_loop(&mut rt);
    assert_eq!(sim.value(LUBRICATION).f[0], 0.7);
}

#[test]
fn a_blocked_filter_closes_the_opening_and_alternate_air_restores_it() {
    let folder = Folder::new("induction");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_float("laminar/sr22/alt_air_pull", 0, 0.0);
    assert!(board.write(&mut rt, "fault/induction_block", 1.0));
    flight_loop(&mut rt);
    let open = (0.8_f64 / 0.875) as f32;
    let blocked = sim.value("sim/flightmodel/engine/ENGN_thro_use").f[0];
    assert!((blocked - open * 0.15).abs() < 1e-5, "{blocked}");
    sim.set_float("laminar/sr22/alt_air_pull", 0, 1.0);
    flight_loop(&mut rt);
    assert_eq!(sim.value("sim/flightmodel/engine/ENGN_thro_use").f[0], open);
    assert_eq!(rt.flight.bypassed, 1.0);
    assert_eq!(board.read(&rt, "alt_air"), Some(1.0));
}

#[test]
fn a_dead_magneto_shows_on_its_side_only() {
    let folder = Folder::new("magneto");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 3);
    assert!(board.write(&mut rt, "fault/magneto", 2.0));
    flight_loop(&mut rt);
    let both = rt.engine.written;
    // Right magneto only: no cylinder fires on the plugin's side.
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 1);
    flight_loop(&mut rt);
    assert_eq!(board.read(&rt, "dead_cylinders"), Some(4.0));
    assert!(rt.engine.written < 0.05 * both);
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 2);
    flight_loop(&mut rt);
    assert_eq!(board.read(&rt, "dead_cylinders"), Some(0.0));
}

#[test]
fn replay_forgets_the_sample() {
    let folder = Folder::new("replay");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    rt.flight.restricted = 1.0;
    sim.set_int("sim/operation/prefs/replay_mode", 0, 1);
    flight_loop(&mut rt);
    assert_eq!(rt.flight.active, 0.0);
    assert!(!rt.flight.have_sample);
    assert_eq!(rt.flight.restricted, 0.0);
}

#[test]
fn another_aircraft_is_never_restored_over() {
    let folder = Folder::new("other");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    let written = rt.engine.written;
    *sim.aircraft.borrow_mut() = "C172.acf".into();
    flight_loop(&mut rt);

    assert_eq!(rt.flight.matched, 0.0);
    assert_eq!(rt.flight.active, 0.0);
    assert!(!rt.flight.have_sample);
    assert_eq!(rt.engine.written, 0.0);
    assert_eq!(sim.value(RATED_REF).f[0], written);
    assert!(SFC.iter().all(|name| sim.value(name).writes == 1));
}

#[test]
fn another_writer_on_the_power_limit_suspends_the_derate() {
    let folder = Folder::new("conflict");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    sim.set_float(RATED_REF, 0, 150_000.0);
    flight_loop(&mut rt);
    assert!(rt.engine.conflict);
    assert_eq!(rt.engine.written, 0.0);
    assert_eq!(sim.value(RATED_REF).f[0], 150_000.0);
    enable(&mut rt);
    assert!(!rt.engine.conflict);
}

#[test]
fn spare_columns_are_blanked_and_put_back() {
    let folder = Folder::new("columns");
    let (mut rt, sim, _board) = started(&folder);
    running(&sim);
    let gauge = "sim/cockpit2/engine/indicators/CHT_CYL_deg_cel";
    sim.set_float(gauge, 4, 120.0);
    sim.set_float(gauge, 5, 121.0);
    flight_loop(&mut rt);
    display(&mut rt);
    let blank = SpareColumns::BLANK;
    assert_eq!(&sim.value(gauge).f[4..6], &[blank, blank]);
    sim.set_int("sim/operation/prefs/replay_mode", 0, 1);
    flight_loop(&mut rt);
    assert_eq!(&sim.value(gauge).f[4..6], &[120.0, 121.0]);
    assert!(!rt.engine.head.applied);
}

#[test]
fn tune_values_accept_only_zero_to_four() {
    let folder = Folder::new("tune");
    let (mut rt, _sim, board) = started(&folder);
    assert!(board.write(&mut rt, "tune/peak_lever", 2.0));
    assert_eq!(rt.flight.tune.peak_lever, 2.0);
    for bad in [4.5, -0.25, f32::NAN, f32::INFINITY] {
        assert!(board.write(&mut rt, "tune/peak_lever", bad));
        assert_eq!(rt.flight.tune.peak_lever, 2.0);
    }
    assert!(board.write(&mut rt, "tune/wing_e", 1.25));
    assert_eq!(rt.engine.wing.factor, 1.25);
    assert_eq!(board.read(&rt, "tune/wing_e"), Some(1.25));
    assert!(!board.write(&mut rt, "rpm", 1.0));
    assert!(!board.write(&mut rt, "wing_e", 1.0));
}

#[test]
fn switching_off_hands_everything_back() {
    let folder = Folder::new("enabled");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    flight_loop(&mut rt);
    rt.flight.warm_intake.film = 0.2;
    assert!(board.write(&mut rt, "enabled", 0.4));
    assert_eq!(rt.flight.enabled, 0.0);
    assert_eq!(rt.flight.active, 0.0);
    assert_eq!(rt.flight.coupled, 0.0);
    assert!(!rt.flight.have_sample);
    assert_eq!(rt.flight.warm_intake.film, 0.0);
    // The condition was saved on the way out.
    assert!(!rt.flight.dirty);
    assert!(folder.file().exists());

    flight_loop(&mut rt);
    assert_eq!(rt.flight.active, 0.0);
    assert!(board.write(&mut rt, "enabled", 0.5));
    assert_eq!(rt.flight.enabled, 1.0);
    flight_loop(&mut rt);
    assert_eq!(rt.flight.active, 1.0);
}

fn read_back(path: &Path) -> Runtime {
    let (mut rt, _sim) = runtime();
    rt.flight.state_file = Some(path.to_path_buf());
    load_state(&mut rt);
    rt
}

#[test]
fn condition_survives_a_save_and_load() {
    let folder = Folder::new("roundtrip");
    let (mut rt, _sim) = runtime();
    rt.flight.state_file = Some(folder.file());
    rt.flight.loaded = true;
    rt.flight.dirty = true;
    rt.flight.unsaved = 30.0;
    rt.flight.condition = Condition {
        hours: 12.345678901234567,
        inspection_hours: 2.5,
        oil_qt: 6.1,
        fouling: 0.1,
        wear: 0.02,
    };
    save(&mut rt);
    assert_eq!(rt.flight.state_ok, 1.0);
    assert!(!rt.flight.dirty);
    assert_eq!(rt.flight.unsaved, 0.0);
    let text = std::fs::read_to_string(folder.file()).unwrap();
    assert_eq!(text.replace("\r\n", "\n"), rt.flight.condition.record());
    assert!(!folder.0.join("condition-v1.txt.tmp").exists());

    let back = read_back(&folder.file());
    assert!(back.flight.loaded && !back.flight.bad_state);
    assert_eq!(back.flight.condition, rt.flight.condition);
}

#[test]
fn a_missing_file_keeps_the_defaults() {
    let folder = Folder::new("missing");
    let back = read_back(&folder.file());
    assert!(back.flight.loaded && !back.flight.bad_state);
    assert_eq!(back.flight.state_ok, 1.0);
    assert_eq!(back.flight.condition, Condition::default());
}

#[test]
fn an_unreadable_file_is_preserved() {
    let folder = Folder::new("unreadable");
    std::fs::write(folder.file(), "1 2 3\n").unwrap();
    let (mut rt, sim) = runtime();
    rt.flight.state_file = Some(folder.file());
    load_state(&mut rt);
    assert!(rt.flight.bad_state);
    assert_eq!(rt.flight.state_ok, 0.0);
    assert_eq!(rt.flight.condition, Condition::default());
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Invalid condition file preserved. Persistence suspended.\n"]
    );
    rt.flight.dirty = true;
    save(&mut rt);
    assert_eq!(std::fs::read_to_string(folder.file()).unwrap(), "1 2 3\n");
}

#[test]
fn a_failed_save_is_reported_and_retried() {
    let folder = Folder::new("unwritable");
    let (mut rt, sim) = runtime();
    rt.flight.state_file = Some(folder.0.join("absent").join("condition-v1.txt"));
    rt.flight.loaded = true;
    rt.flight.dirty = true;
    save(&mut rt);
    assert_eq!(rt.flight.state_ok, 0.0);
    assert!(rt.flight.dirty);
    assert_eq!(
        sim.logged.borrow().as_slice(),
        ["[SR20 G6] Could not save condition file.\n"]
    );
}

#[test]
fn messages_about_the_users_aircraft_forget_the_flight() {
    let (mut rt, _sim) = runtime();
    let prime = |rt: &mut Runtime| {
        rt.flight.have_sample = true;
        rt.flight.matched = 1.0;
        rt.flight.engine_transients.prime_s = 3.0;
        rt.flight.warm_intake.film = 0.2;
        rt.eis.saved_plan.valid = true;
    };
    prime(&mut rt);
    message(&mut rt, Message::PlaneLoaded { user: false });
    message(&mut rt, Message::PlaneUnloaded { user: false });
    assert!(rt.flight.have_sample);
    assert_eq!(rt.flight.engine_transients.prime_s, 3.0);

    for event in [
        Message::AirportLoaded,
        Message::PlaneLoaded { user: true },
        Message::PlaneUnloaded { user: true },
    ] {
        prime(&mut rt);
        message(&mut rt, event);
        assert!(!rt.flight.have_sample, "{event:?}");
        assert_eq!(rt.flight.matched, 0.0);
        assert_eq!(rt.flight.engine_transients.prime_s, 0.0);
        assert_eq!(rt.flight.warm_intake.film, 0.0);
        assert!(!rt.eis.saved_plan.valid);
    }
}
