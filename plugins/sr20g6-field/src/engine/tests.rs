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
    assert_eq!(board.read(&rt, "version"), Some(139.0));
    // The engine's own values come first; the electrical and systems values follow.
    assert_eq!(board.entries()[fields().len() - 1].key, "flaps_pct");
    assert!(board.len() > fields().len());
    assert_eq!(commands.action("compare"), Some(Action::Panel(5)));
    assert!(rt.instruments.available);
    assert!(rt.engine.wing.efficiency.bound());
    assert_eq!(
        sim.logged.borrow().last().map(String::as_str),
        Some("[SR20 G6] Field Edition 1.39 loaded\n")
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
fn parked_recoil_keeps_the_systems_running_but_prevents_service() {
    let (mut rt, sim) = runtime();
    running(&sim);
    let running = "sim/flightmodel/engine/ENGN_running";
    let tach = "sim/flightmodel/engine/ENGN_tacrad";
    let key = "sim/cockpit2/engine/actuators/ignition_key";
    let starter = "sim/cockpit2/engine/actuators/starter_hit";
    sim.set_int(running, 0, 0);
    sim.set_int(key, 0, 0);
    sim.set_int(starter, 0, 0);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
    for rpm in [-9.55, -41.5, -53.76, -99.] {
        sim.set_float(tach, 0, rpm / 9.549_296);
        assert!(sample(&mut rt));
        assert_eq!(rt.flight.rpm, 0.);
        assert_eq!(rt.flight.park, 0.);
    }
    sim.set_float(tach, 0, -11.);
    assert!(!sample(&mut rt));
    sim.set_float(tach, 0, -6.);
    for (name, value) in [(running, 1), (key, 3), (starter, 1)] {
        sim.set_int(name, 0, value);
        assert!(!sample(&mut rt));
        sim.set_int(name, 0, 0);
    }
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 1.);
    assert!(!sample(&mut rt));
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
    // With mixture at cutoff, ignition can remain on while the engine
    // runs down. A negative sample must not reset the EGT or breaker state.
    sim.set_int(key, 0, 3);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 0.);
    sim.set_float(tach, 0, -43.74 / 9.549_296);
    assert!(sample(&mut rt));
    assert_eq!(rt.flight.rpm, 0.);
    assert_eq!(rt.flight.park, 0.);
    // The dataref is single-precision. Use a value above cutoff.
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 0.02);
    assert!(!sample(&mut rt));
    sim.set_int(key, 0, 0);
    sim.set_float(tach, 0, -0.000024);
    assert!(sample(&mut rt));
    assert_eq!(rt.flight.rpm, 0.0);
    assert_eq!(rt.flight.park, 1.0);
}

#[test]
fn parked_map_tracks_local_pressure_without_changing_the_engine_channel() {
    use crate::eis::pages::{EngineFrame, indications};
    let folder = Folder::new("manifold");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    rt.eis.registered = 1.0;
    sim.set_int("sim/flightmodel/engine/ENGN_running", 0, 0);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, -0.000024);
    let mut frame = EngineFrame::default();
    for local in [29.731, 25.63, 30.47, 18.48] {
        let raw = (local * 28.92 / 29.92) as f32;
        sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, raw);
        sim.set_float(
            "sim/weather/aircraft/barometer_current_pas",
            0,
            (local * 3386.39) as f32,
        );
        assert!(sample(&mut rt));
        assert_eq!(rt.flight.park, 1.0);
        assert_eq!(board.read(&rt, "map_inhg"), Some(f64::from(raw)));
        for _ in 0..6 {
            rt.flight.update_map_rest(0.05);
        }
        indications(&rt, &mut frame, 0.0);
        assert!((f64::from(frame.values[2]) - local).abs() < 0.00001);
        assert!((board.read(&rt, "eis_map_inhg").unwrap() - local).abs() < 0.00001);
    }
    for (map, gea) in [(true, false), (false, true)] {
        rt.eis.bad_map = map;
        rt.eis.bad_gea = gea;
        indications(&rt, &mut frame, 0.0);
        assert!(frame.values[2].is_nan());
        assert_eq!(board.read(&rt, "eis_map_inhg"), Some(-1.));
    }
}

#[test]
fn parked_map_rejects_motion_cranking_missing_pressure_and_other_manifold_values() {
    let folder = Folder::new("manifold_raw");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    rt.eis.registered = 1.0;
    let engine = "sim/flightmodel/engine/ENGN_running";
    let tach = "sim/flightmodel/engine/ENGN_tacrad";
    let ground = "sim/flightmodel/failures/onground_any";
    let speed = "sim/flightmodel/position/groundspeed";
    let starter = "sim/cockpit2/engine/actuators/starter_hit";
    let ambient = "sim/weather/aircraft/barometer_current_pas";
    let mp = "sim/flightmodel/engine/ENGN_MPR";
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 0);
    sim.set_int(engine, 0, 0);
    sim.set_int(ground, 0, 1);
    sim.set_float(tach, 0, 0.);
    sim.set_float(speed, 0, 0.);
    sim.set_float(mp, 0, 28.92);
    sim.set_float(ambient, 0, 101_325.);
    let raw = |rt: &mut Runtime| {
        assert!(sample(rt));
        for _ in 0..8 {
            rt.flight.update_map_rest(0.05);
        }
        assert_eq!(board.read(rt, "eis_map_inhg"), Some(rt.flight.map_inhg));
    };
    for (key, value, reset) in [(starter, 1, 0), (engine, 1, 0), (ground, 0, 1)] {
        assert!(sample(&mut rt));
        for _ in 0..6 {
            rt.flight.update_map_rest(0.05);
        }
        assert!(board.read(&rt, "eis_map_inhg").unwrap() > 29.9);
        sim.set_int(key, 0, value);
        raw(&mut rt);
        sim.set_int(key, 0, reset);
    }
    for rpm in [-54., -1.1, 1.1, 175., 735., 2500.] {
        sim.set_float(tach, 0, rpm / 9.549_296);
        raw(&mut rt);
    }
    sim.set_float(tach, 0, 0.);
    sim.set_float(speed, 0, 0.25);
    raw(&mut rt);
    sim.set_float(speed, 0, 0.);
    for v in [0., 9.2, 22., 28.8, 29.02, 29.92] {
        sim.set_float(mp, 0, v);
        raw(&mut rt);
    }
    sim.set_float(mp, 0, 28.92);
    for v in [0., f32::NAN, f32::INFINITY, 140_000.] {
        sim.set_float(ambient, 0, v);
        raw(&mut rt);
    }
    sim.set_float(ambient, 0, 101_325.);
    rt.instruments.pressure.unbind();
    raw(&mut rt);
    rt.eis.registered = 0.;
    assert_eq!(board.read(&rt, "eis_map_inhg"), Some(-1.));
}

#[test]
fn stopped_map_only_recognizes_the_observed_lower_pressure_range() {
    let mut f = crate::flight::Flight {
        park: 1.,
        ..Default::default()
    };
    for (local, raw, known) in [
        (24.86892, 23.74522, true),
        (25.62461, 24.65055, true),
        (25.62461, 24.60, false),
        (23.0, 21.5, false),
        (29.92, 29.804, false),
    ] {
        f.parked_pressure_pa = Some(local * 3386.39);
        f.map_inhg = raw;
        for _ in 0..8 {
            f.update_map_rest(0.05);
        }
        let expected = if known { local } else { raw };
        assert!((f.indicated_map_inhg() - expected).abs() < 0.00001);
        assert_eq!(f.map_inhg, raw);
    }
}

#[test]
fn stopped_map_delay_tracks_simulated_seconds_and_drops_invalid_inputs() {
    let mut flight = crate::flight::Flight {
        park: 1.,
        map_inhg: 24.65055,
        parked_pressure_pa: Some(86774.91),
        ..Default::default()
    };
    for (n, hz) in [20., 30., 60., 144., 240.].into_iter().enumerate() {
        let dt = 1. / hz;
        let mut elapsed = 0.;
        while elapsed < 0.5 {
            flight.update_map_rest(dt);
            elapsed += dt;
            if elapsed < 0.25 {
                assert_eq!(flight.indicated_map_inhg(), flight.map_inhg);
            } else {
                assert!((flight.indicated_map_inhg() - 25.62461).abs() < 0.0001);
            }
        }
        assert_eq!(flight.map_rests, (n + 1) as f64);
        flight.parked_pressure_pa = None;
        assert_eq!(flight.indicated_map_inhg(), flight.map_inhg);
        flight.update_map_rest(dt);
        flight.parked_pressure_pa = Some(86774.91);
        assert_eq!(flight.indicated_map_inhg(), flight.map_inhg);
    }
}

#[test]
fn parked_map_requires_continuous_stillness_during_recoil_at_elevation() {
    let folder = Folder::new("map_motion");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    rt.eis.registered = 1.0;
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 0);
    sim.set_int("sim/flightmodel/engine/ENGN_running", 0, 0);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
    sim.set_float("sim/weather/aircraft/barometer_current_pas", 0, 86774.91);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 24.65055);
    let observe = |rt: &mut Runtime, rpm: f32, dt: f64, expected: f64| {
        sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, rpm / 9.549_296);
        assert!(sample(rt));
        rt.flight.update_map_rest(dt);
        assert!((board.read(rt, "eis_map_inhg").unwrap() - expected).abs() < 0.0001);
        assert!((rt.flight.map_inhg - 24.65055).abs() < 0.00001);
    };
    for rpm in [-6.1, -0.1, 0.8, 3.2, 0.1, -1.8, 0.7, -0.6] {
        observe(&mut rt, rpm, 0.22, 24.65055);
    }
    observe(&mut rt, 0., f64::NAN, 24.65055);
    for _ in 0..4 {
        observe(&mut rt, 0., 0.05, 24.65055);
    }
    assert_eq!(board.read(&rt, "eis_map_rests"), Some(0.0));
    for _ in 0..40 {
        observe(&mut rt, 0., 0.05, 25.62461);
    }
    assert_eq!(board.read(&rt, "eis_map_rests"), Some(1.0));
    observe(&mut rt, -1.2, 0.01, 24.65055);
    observe(&mut rt, 0., 0.04, 24.65055);
    release(&mut rt);
    assert_eq!(rt.flight.map_rest_s, 0.0);
    message(&mut rt, Message::AirportLoaded);
    assert_eq!(board.read(&rt, "eis_map_rests"), Some(0.0));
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

fn ground_run(sim: &FakeSim) {
    running(sim);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
    sim.set_float("sim/aircraft/engine/acf_mpmax", 0, 28.92);
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 0.125);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 12.935);
    sim.set_float("sim/flightmodel/engine/ENGN_oil_temp_c", 0, 70.);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 1213. / 9.549_296);
    sim.set_float("sim/weather/aircraft/temperature_ambient_deg_c", 0, 20.);
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 178.
    });
    for name in SFC {
        sim.set_float(name, 0, 8e-8);
    }
}

#[test]
fn ground_enrichment_reaches_charge_and_releases_on_advance() {
    let folder = Folder::new("ground-charge");
    let (mut rt, sim, board) = started(&folder);
    ground_run(&sim);
    for _ in 0..100 {
        // 2.774 gal/h at the previous saturated 2x setting.
        let actual = 2.774 * f64::from(sim.value(SFC[0]).f[0]) / 1.6e-7;
        sim.set_float(
            "sim/flightmodel/engine/ENGN_FF_",
            0,
            (actual / (LB_PER_KG * 600.)) as f32,
        );
        flight_loop(&mut rt);
    }
    assert!(board.read(&rt, "ground_map_scale").unwrap() > 1.17);
    assert!((3.10..3.31).contains(&rt.flight.gph), "{}", rt.flight.gph);
    assert!((2.2..2.6).contains(&rt.engine.enrichment));
    assert_eq!(sim.value(RATED_REF).writes, 0);
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 1.);
    flight_loop(&mut rt);
    assert_eq!(board.read(&rt, "ground_map_scale"), Some(1.));
    assert!(rt.engine.enrichment <= 2.);
    release(&mut rt);
    assert_eq!(sim.value("sim/aircraft/engine/acf_mpmax").f[0], 28.92);
    for name in SFC {
        assert_eq!(sim.value(name).f[0], 8e-8);
    }
}

#[test]
fn descent_charge_does_not_carry_into_power_or_abnormal_conditions() {
    let folder = Folder::new("descent-charge");
    let (mut rt, sim, b) = started(&folder);
    running(&sim);
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 3);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 0);
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 1700.
    });
    sim.set_float("sim/weather/aircraft/temperature_ambient_deg_c", 0, 19.);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 2490. / 9.549_296);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.);
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 0.36);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 11.6);
    sim.set_float(
        "sim/cockpit2/engine/indicators/power_watts",
        0,
        (0.18 * RATED) as f32,
    );
    for name in SFC {
        sim.set_float(name, 0, 8e-8);
    }
    for _ in 0..120 {
        let measured = 2.79 * f64::from(sim.value(SFC[0]).f[0]) / 8e-8;
        sim.set_float(
            "sim/flightmodel/engine/ENGN_FF_",
            0,
            (measured / (LB_PER_KG * 600.)) as f32,
        );
        flight_loop(&mut rt);
        assert_eq!(rt.flight.deck_weight, 0.);
        assert!((f64::from(sim.value(RATED_REF).f[0]) - RATED).abs() < 1.);
    }
    let flow = b.read(&rt, "gph").unwrap();
    assert!((5.52..6.98).contains(&flow), "{flow}");
    assert!(rt.engine.enrichment <= 2.201);
    for (name, v, reset) in [
        ("sim/flightmodel/engine/ENGN_fuel_press_psi", 0., 25.),
        ("sim/flightmodel/engine/ENGN_thro", 0.12, 0.36),
        (
            "sim/cockpit2/engine/indicators/power_watts",
            0.,
            (0.18 * RATED) as f32,
        ),
    ] {
        sim.set_float(name, 0, v);
        flight_loop(&mut rt);
        assert!(rt.engine.enrichment < 1.4, "{name}");
        sim.set_float(name, 0, reset);
        flight_loop(&mut rt);
        assert!(rt.engine.enrichment > 1.4, "{name}");
    }
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 21.);
    flight_loop(&mut rt);
    assert_eq!(rt.flight.deck_weight, 1.);
    assert!(rt.engine.enrichment <= 2.);
}

#[test]
fn arrival_blends_only_the_display_and_clears_on_release() {
    let folder = Folder::new("arrival");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 3);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 0);
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 600.
    });
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 2370. / 9.549_296);
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 0.42);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.);
    sim.set_float(
        "sim/flightmodel/engine/ENGN_FF_",
        0,
        (7. / (LB_PER_KG * 600.)) as f32,
    );
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 14.3);
    sim.set_float("sim/flightmodel/position/indicated_airspeed", 0, 78.);
    sim.set_float(
        "sim/cockpit2/engine/indicators/power_watts",
        0,
        (0.25 * RATED) as f32,
    );
    let egt = "sim/flightmodel2/engines/EGT_CYL_cel";
    let cht = "sim/flightmodel2/engines/CHT_CYL_cel";
    for n in 0..4 {
        sim.set_float(egt, n, 556.);
        sim.set_float(cht, n, 166.);
    }
    for i in 0..600 {
        for n in 0..4 {
            sim.set_float(cht, n, 166. - (i as f32 / 20.).min(24.));
        }
        flight_loop(&mut rt);
    }
    assert_eq!(board.read(&rt, "egt_arrival_weight"), Some(1.));
    assert_eq!(board.read(&rt, "egt_cruise_weight"), Some(0.));
    assert_eq!(board.read(&rt, "egt_ground_weight"), Some(0.));
    assert!(board.read(&rt, "egt1_f").unwrap() > 1250.);
    assert!(board.read(&rt, "cht1_f").unwrap() > 310.);
    assert_eq!(sim.value(egt).f[0], 556.);
    assert_eq!(sim.value(cht).f[0], 142.);
    assert_eq!(rt.flight.loss, 0.);
    sim.set_float(egt, 1, 45.);
    flight_loop(&mut rt);
    assert_eq!(board.read(&rt, "egt_arrival_weight"), Some(0.));
    assert!((rt.flight.egt_f[1] - 113.).abs() < 0.1);
    release(&mut rt);
    sim.set_float(egt, 1, 556.);
    flight_loop(&mut rt);
    assert!((rt.flight.cht_f[0] - 287.6).abs() < 0.1);
    assert!((rt.flight.egt_f[0] - 1032.8).abs() < 5.);
}

#[test]
fn probe_inertia_does_not_change_plug_deposits() {
    use sr20g6_core::eis::ground::Ground;

    let run = |history: bool| {
        let folder = Folder::new(if history { "probe-lag" } else { "probe-steady" });
        let (mut rt, sim, _) = started(&folder);
        ground_run(&sim);
        sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 1600. / 9.549_296);
        sim.set_float(
            "sim/cockpit2/engine/indicators/power_watts",
            0,
            (0.2 * RATED) as f32,
        );
        for i in 0..4 {
            sim.set_float("sim/flightmodel2/engines/CHT_CYL_cel", i, 100.);
        }
        flight_loop(&mut rt);
        rt.flight.condition.fouling = 0.30;
        if history {
            let mut head = Ground {
                on_ground: true,
                speed_ms: 0.,
                running: false,
                weak_fire: 0.,
                oat_c: 20.,
                lever: 0.2,
                rpm: 0.,
                mixture: 0.,
                heads: [180.; 4],
            };
            for i in 0..=16 {
                head.heads = [180. + 2. * f64::from(i); 4];
                rt.engine.models.ground_cht.indicate(&head, 15., 0.05);
                head.running = true;
                head.rpm = 1600.;
            }
        }
        for _ in 0..100 {
            flight_loop(&mut rt);
        }
        (rt.flight.cht_f[0], rt.flight.condition.fouling)
    };
    let (base, burned) = run(false);
    let (slow, same) = run(true);
    assert!(slow < base - 10., "{slow} vs {base}");
    assert!(burned < 0.299, "{burned}");
    assert!((burned - same).abs() < 1e-9, "{burned} vs {same}");
}

#[test]
fn deposits_change_torque_without_cutting_ground_fuel() {
    let folder = Folder::new("ground-deposits");
    let (mut rt, sim, _) = started(&folder);
    ground_run(&sim);
    sim.set_float(
        "sim/cockpit2/engine/indicators/power_watts",
        0,
        (0.10 * RATED) as f32,
    );
    flight_loop(&mut rt);
    rt.flight.condition.fouling = 0.398;
    let mut crossed = false;
    let mut prior = 0.;
    for i in 0..480 {
        let actual = 2.774 * f64::from(sim.value(SFC[0]).f[0]) / 1.6e-7;
        sim.set_float(
            "sim/flightmodel/engine/ENGN_FF_",
            0,
            (actual / (LB_PER_KG * 600.)) as f32,
        );
        flight_loop(&mut rt);
        if i > 80 {
            assert!(
                (3.10..3.31).contains(&actual) && (actual - prior).abs() < 0.01,
                "deposits {}, flow {actual}, previous {prior}",
                rt.flight.condition.fouling
            );
        }
        if rt.flight.loss > 0. {
            assert!(rt.flight.condition.fouling > 0.4 && rt.flight.effects.roughness > 0.);
            crossed = true;
        }
        prior = actual;
    }
    assert!(crossed && rt.flight.loss > 0. && (sim.value(RATED_REF).f[0] as f64) < RATED);
}

#[test]
fn deposit_metering_is_ground_only_and_never_masks_other_losses() {
    use sr20g6_core::ignition::{Faults, LEFT_LATE_LOSS};
    let folder = Folder::new("ground-sources");
    let (mut rt, sim, _) = started(&folder);
    ground_run(&sim);
    assert!(sample(&mut rt));
    rt.flight.fuel_pressure = 16.;
    for (single, extra) in [(false, 0.), (true, 0.), (true, LEFT_LATE_LOSS)] {
        rt.flight.single_mag = single;
        rt.engine.models.ignition.power_loss = extra;
        for level in [1e-7, 0.002, 0.025, 0.05] {
            let loss = if extra > 0. {
                models::combine(level, extra)
            } else {
                level
            };
            rt.flight.effects.power_loss = loss;
            rt.flight.effects.deposit_loss = level;
            assert!(adjust::charge_allowed(&rt));
            rt.flight.effects.power_loss = models::combine(loss, 1e-7);
            assert!(!adjust::charge_allowed(&rt));
            rt.flight.effects.power_loss = loss;
            for n in 1..=8 {
                rt.engine.models.faults.fouled_plug = n;
                assert!(!adjust::charge_allowed(&rt));
            }
            rt.engine.models.faults = Faults::default();
            rt.flight.engine_transients.start_roughness = 0.001;
            assert!(!adjust::charge_allowed(&rt));
            rt.flight.engine_transients.start_roughness = 0.;
            rt.engine.models.feed_loss = 0.1;
            assert!(!adjust::charge_allowed(&rt));
            rt.engine.models.feed_loss = 0.;
            sim.set_int("sim/flightmodel/failures/onground_any", 0, 0);
            assert!(!adjust::charge_allowed(&rt));
            sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
        }
    }
}

#[test]
fn normal_magneto_checks_keep_steady_fuel_through_a_pressure_change() {
    use sr20g6_core::ignition::key;
    let folder = Folder::new("steady-runup");
    let (mut rt, sim, board) = started(&folder);
    ground_run(&sim);
    sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, 0.541);
    sim.set_float("sim/flightmodel/engine/ENGN_oil_temp_c", 0, 44.);
    let mut both = None::<f64>;
    for (position, rpm, map) in [
        (key::BOTH, 2189., 20.51),
        (key::RIGHT, 2122., 20.90),
        (key::BOTH, 2189., 20.51),
        (key::LEFT, 2109., 20.97),
        (key::BOTH, 2189., 20.51),
    ] {
        sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, position);
        sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, rpm / 9.549_296);
        sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, map);
        for _ in 0..140 {
            let actual = 6.85 * f64::from(sim.value(SFC[0]).f[0]) / 8e-8;
            sim.set_float(
                "sim/flightmodel/engine/ENGN_FF_",
                0,
                (actual / (LB_PER_KG * 600.)) as f32,
            );
            flight_loop(&mut rt);
        }
        let fuel = rt.flight.gph;
        if let Some(baseline) = both {
            assert!(
                (fuel - baseline).abs() < 0.16,
                "key {position} got {fuel} vs {baseline}"
            );
        } else {
            both = Some(fuel);
        }
        assert!((9.8..10.32).contains(&fuel), "key {position} got {fuel}");
        assert!((1.04..1.06).contains(&board.read(&rt, "ground_map_scale").unwrap()));
        assert_eq!(rt.flight.single_mag, position != key::BOTH);
    }
    release(&mut rt);
    assert_eq!(sim.value("sim/aircraft/engine/acf_mpmax").f[0], 28.92);
}

#[test]
fn ground_runup_preserves_metering_on_both_healthy_magnetos_only() {
    use sr20g6_core::ignition::{Faults, effects, key};
    let folder = Folder::new("runup-metering");
    let (mut rt, sim, _) = started(&folder);
    running(&sim);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    for name in SFC {
        sim.set_float(name, 0, 8e-8);
    }
    assert!(sample(&mut rt));
    let check = |rt: &mut Runtime, key, plug, extra, psi: f64| {
        let ignition = effects(
            key,
            &Faults {
                fouled_plug: plug,
                ..Default::default()
            },
        );
        rt.engine.models.ignition = ignition;
        let f = &mut rt.flight;
        f.single_mag = true;
        f.effects.power_loss = models::combine(extra, ignition.power_loss);
        f.fuel_pressure = psi;
        f.rpm = 2120.;
        f.map_inhg = 19.8;
        f.mixture = 1.;
        let target = power::deck(true, f.mixture, f.map_inhg, f.rpm, f.pa, f.oat, &f.tune);
        for _ in 0..45 {
            rt.flight.gph = 6.4 * rt.engine.enrichment;
            adjust::fuel_map_update(rt, 0.1, &target);
        }
        rt.flight.gph
    };
    let right = check(&mut rt, key::RIGHT, 0, 0., 17.);
    let left = check(&mut rt, key::LEFT, 0, 0., 17.);
    assert!(right > 9.7 && (left - right).abs() < 0.02, "{right} {left}");
    assert!(rt.flight.effects.power_loss > 0.);
    for (key, plug, loss, pressure) in [
        (key::LEFT, 1, 0., 17.),
        (key::RIGHT, 5, 0., 17.),
        (key::LEFT, 0, 0.001, 17.),
        (key::LEFT, 0, 0., 0.),
    ] {
        let reduced = check(&mut rt, key, plug, loss, pressure);
        assert!(reduced < 9., "{reduced}");
    }
}

#[test]
fn off_governor_metering_adjusts_sfc_and_respects_another_writer() {
    let folder = Folder::new("part-load");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    sim.set_float(
        "sim/flightmodel/engine/ENGN_tacrad",
        0,
        (1617. / 9.549296586) as f32,
    );
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 13.54);
    sim.set_float("sim/weather/aircraft/temperature_ambient_deg_c", 0, 20.);
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 171.
    });
    // Simulate the change of native fuel consumption after each call.
    for _ in 0..90 {
        let delivered = 3.36 * f64::from(sim.value(SFC[0]).f[0]) / (4e-7 * 1.363);
        sim.set_float(
            "sim/flightmodel/engine/ENGN_FF_",
            0,
            (delivered / (LB_PER_KG * 600.)) as f32,
        );
        flight_loop(&mut rt);
    }
    assert_eq!(board.read(&rt, "deck"), Some(0.));
    assert_eq!(sim.value(RATED_REF).writes, 0);
    assert!((4.3..5.1).contains(&rt.flight.gph), "{}", rt.flight.gph);
    assert!((1.7..=2.).contains(&rt.engine.enrichment));
    sim.set_float(SFC[2], 0, 3e-7);
    flight_loop(&mut rt);
    assert!(rt.engine.fuel_map.blocked);
    assert_eq!(sim.value(SFC[2]).f[0], 3e-7);
    for i in [0, 1, 3] {
        assert_eq!(sim.value(SFC[i]).f[0], 4e-7);
    }
}

#[test]
fn reducing_mixture_reduces_metered_fuel_in_a_low_power_descent() {
    let folder = Folder::new("descent-meter");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    for point in SFC {
        sim.set_float(point, 0, 8e-8);
    }
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 10.5);
    sim.set_float("sim/weather/aircraft/temperature_ambient_deg_c", 0, 20.7);
    sim.with("sim/flightmodel2/position/pressure_altitude", |v| {
        v.d = 600.;
    });
    // Approximate native GPH per unit of map scale from the 78 KIAS
    // descent. Native shaft output and consumption rise toward best power.
    let mut flows = Vec::new();
    for (lever, rpm, native) in [(1., 2112., 1.629), (0.9, 2126., 1.726), (0.8, 2156., 1.916)] {
        sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, lever);
        sim.set_float(
            "sim/flightmodel/engine/ENGN_tacrad",
            0,
            (rpm / 9.549296586) as f32,
        );
        for _ in 0..90 {
            let ratio = f64::from(sim.value(SFC[0]).f[0]) / 8e-8;
            sim.set_float(
                "sim/flightmodel/engine/ENGN_FF_",
                0,
                (native * ratio / (LB_PER_KG * 600.)) as f32,
            );
            flight_loop(&mut rt);
        }
        assert_eq!(board.read(&rt, "deck"), Some(0.));
        assert_eq!(board.read(&rt, "power_trim"), Some(1.));
        assert!(!rt.engine.fuel_map.blocked);
        assert_eq!(sim.value(RATED_REF).writes, 0);
        flows.push(rt.flight.gph);
    }
    assert!(flows.windows(2).all(|x| x[0] > x[1]), "{flows:?}");
    for (gph, target) in flows.iter().zip([4.07, 3.76, 3.47]) {
        assert!((gph - target).abs() < 0.03, "{flows:?}");
    }
}

#[test]
fn descent_limit_clears_on_first_frame_outside_its_envelope() {
    let folder = Folder::new("descent-envelope");
    let (mut rt, sim, _) = started(&folder);
    running(&sim);
    for name in SFC {
        sim.set_float(name, 0, 8e-8);
    }
    assert!(sample(&mut rt));
    let saturate = |rt: &mut Runtime, rpm, mp, mix| {
        let f = &mut rt.flight;
        f.rpm = rpm;
        f.map_inhg = mp;
        f.mixture = mix;
        f.gph = 0.1;
        let target = power::deck(true, mix, mp, rpm, f.pa, f.oat, &f.tune);
        adjust::fuel_map_update(rt, 0.3, &target);
        assert!(!rt.engine.fuel_map.blocked);
        rt.engine.enrichment
    };
    for (rpm, mp, mix) in [
        (1800., 10., 1.),
        (2100., 12., 1.),
        (2400., 10., 1.),
        (2500., 23., 1.),
        (2100., 7.2, 1.),
        (2100., 10., 0.62),
    ] {
        assert_eq!(saturate(&mut rt, 2250., 10., 1.), 3.);
        assert!(saturate(&mut rt, rpm, mp, mix) <= 2.);
        assert!(rt.engine.fuel_map.trim.value <= 2.);
    }
    for fault in 0..4 {
        assert_eq!(saturate(&mut rt, 2250., 10., 1.), 3.);
        match fault {
            0 => rt.flight.cranking = true,
            1 => rt.flight.effects.power_loss = 0.05,
            2 => rt.flight.fuel_pressure = 0.,
            _ => rt.flight.single_mag = true,
        }
        assert!(saturate(&mut rt, 2250., 10., 1.) <= 2.);
        assert!(rt.engine.fuel_map.trim.value <= 2.);
        rt.flight.cranking = false;
        rt.flight.effects.power_loss = 0.;
        rt.flight.fuel_pressure = 25.;
        rt.flight.single_mag = false;
    }
    assert_eq!(saturate(&mut rt, 2250., 10., 1.), 3.);
    rt.flight.running = 0.;
    assert_eq!(saturate(&mut rt, 2250., 10., 1.), 1.);
    assert!(SFC.iter().all(|name| sim.value(name).f[0] == 8e-8));
}

#[test]
fn saturated_descent_keeps_every_coefficient_readable_and_releases_to_a_writer() {
    let folder = Folder::new("descent-writer");
    let (mut rt, sim, _) = started(&folder);
    running(&sim);
    sim.set_float(SFC[1], 0, 8e-8);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 235.62);
    sim.set_float("sim/flightmodel/engine/ENGN_MPR", 0, 10.);
    sim.set_float("sim/flightmodel/engine/ENGN_mixt", 0, 1.);
    sim.set_float("sim/flightmodel/engine/ENGN_FF_", 0, 0.0005);
    for _ in 0..120 {
        flight_loop(&mut rt);
        assert!(!rt.engine.fuel_map.blocked);
        assert!(SFC.iter().all(|name| sim.value(name).f[0] < 1e-6));
    }
    assert!((2.49..2.5).contains(&rt.engine.enrichment));
    sim.set_float(SFC[0], 0, 3e-7);
    flight_loop(&mut rt);
    assert!(rt.engine.fuel_map.blocked);
    assert_eq!(rt.engine.enrichment, 1.);
    assert_eq!(
        SFC.map(|name| sim.value(name).f[0]),
        [3e-7, 8e-8, 4e-7, 4e-7]
    );
}

#[test]
fn main_damping_releases_on_pause_replay_disable_and_mismatch() {
    let folder = Folder::new("damper");
    let (mut rt, sim, board) = started(&folder);
    running(&sim);
    let slot = "sim/aircraft/parts/acf_geardmp";
    for i in 1..=2 {
        sim.set_float(slot, i, 11242.);
    }
    sim.set_float("sim/flightmodel/position/y_agl", 0, 1.);
    sim.set_float("sim/flightmodel/position/local_vy", 0, -1.);
    for flag in ["sim/time/paused", "sim/operation/prefs/replay_mode"] {
        flight_loop(&mut rt);
        assert!(sim.value(slot).f[1] < 6000.);
        sim.set_int(flag, 0, 1);
        flight_loop(&mut rt);
        assert_eq!(sim.value(slot).f[1..3], [11242.; 2]);
        sim.set_int(flag, 0, 0);
    }
    flight_loop(&mut rt);
    assert!(sim.value(slot).f[2] < 6000.);
    assert!(board.write(&mut rt, "enabled", 0.));
    assert_eq!(sim.value(slot).f[1..3], [11242.; 2]);
    assert!(board.write(&mut rt, "enabled", 1.));
    flight_loop(&mut rt);
    assert!(sim.value(slot).f[1] < 6000.);
    *sim.aircraft.borrow_mut() = "C172.acf".into();
    flight_loop(&mut rt);
    assert_eq!(sim.value(slot).f[1..3], [11242.; 2]);
}

#[test]
fn pause_holds_engine_settings_as_they_stand() {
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
fn startup_reacquires_only_one_free_pair_at_rest() {
    for (name, ground, speed, steps, recover) in [
        ("pair", 1, 0., 1, true),
        ("startup_hitch", 1, 0., 43, true),
        ("air", 0, 0., 1, false),
        ("rolling", 1, 5., 1, false),
        ("slow_taxi", 1, 0.25, 1, false),
        ("reverse", 1, -0.25, 1, false),
        ("no_speed", 1, f32::NAN, 1, false),
        ("past_startup", 1, 0., 45, false),
        ("late", 1, 0., 68, false),
    ] {
        let folder = Folder::new(name);
        let (mut rt, sim, board) = started(&folder);
        running(&sim);
        sim.set_int("sim/flightmodel/failures/onground_any", 0, ground);
        sim.set_float("sim/flightmodel/position/groundspeed", 0, speed);
        for _ in 0..steps {
            flight_loop(&mut rt);
        }
        assert_eq!(rt.flight.coupled, 1.);
        let clear = || {
            sim.set_int("sim/operation/override/override_throttles", 0, 0);
            sim.set_int("sim/operation/override/override_prop_pitch", 0, 0);
        };
        clear();
        sim.set_float("sim/flightmodel2/engines/prop_pitch_deg", 0, 21.);
        flight_loop(&mut rt);
        if recover {
            assert_eq!(rt.flight.coupled, 1., "{name}");
            assert!(rt.flight.pitch > 20.);
            assert_eq!(board.read(&rt, "conflict"), Some(0.));
            clear();
            flight_loop(&mut rt);
        }
        assert_eq!(rt.flight.coupled, 0., "{name}");
        assert_eq!(board.read(&rt, "conflict"), Some(1.));
        for _ in 0..30 {
            flight_loop(&mut rt);
        }
        assert_eq!(rt.flight.coupled, 0.);
    }
}

#[test]
fn only_untouched_idle_gets_the_extended_parked_retry() {
    for (name, lever, steps, retry) in [
        ("idle", 0., 64, true),
        ("idle_noise", 0.006, 64, true),
        ("power_set", 0.015, 64, false),
        ("idle_expired", 0., 120, false),
    ] {
        let folder = Folder::new(name);
        let (mut rt, sim, board) = started(&folder);
        running(&sim);
        sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
        sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.06);
        sim.set_float("sim/flightmodel/engine/ENGN_thro", 0, lever);
        for _ in 0..steps {
            flight_loop(&mut rt);
        }
        assert_eq!(rt.flight.coupled, 1.);
        sim.set_int("sim/operation/override/override_throttles", 0, 0);
        sim.set_int("sim/operation/override/override_prop_pitch", 0, 0);
        flight_loop(&mut rt);
        assert_eq!(on(rt.flight.coupled), retry, "{name}");
        assert_eq!(board.read(&rt, "conflict"), Some(num(!retry)));
    }
}

#[test]
fn stopping_after_moving_does_not_rearm_the_startup_retry() {
    for (name, ground, speed) in [("landed", 0, 0.), ("taxied", 1, 2.)] {
        let folder = Folder::new(name);
        let (mut rt, sim, board) = started(&folder);
        running(&sim);
        let parked = || {
            sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
            sim.set_float("sim/flightmodel/position/groundspeed", 0, 0.);
        };
        parked();
        flight_loop(&mut rt);
        assert_eq!(rt.flight.coupled, 1.);
        sim.set_int("sim/flightmodel/failures/onground_any", 0, ground);
        sim.set_float("sim/flightmodel/position/groundspeed", 0, speed);
        flight_loop(&mut rt);
        parked();
        sim.set_int("sim/operation/override/override_throttles", 0, 0);
        sim.set_int("sim/operation/override/override_prop_pitch", 0, 0);
        flight_loop(&mut rt);
        assert_eq!(rt.flight.coupled, 0., "{name}");
        assert_eq!(board.read(&rt, "conflict"), Some(1.));
    }
}

#[test]
fn an_override_released_by_another_writer_frees_both_until_they_are_quiet() {
    for taken in ["override_throttles", "override_prop_pitch"] {
        let folder = Folder::new(taken);
        let (mut rt, sim, _) = started(&folder);
        running(&sim);
        sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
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
