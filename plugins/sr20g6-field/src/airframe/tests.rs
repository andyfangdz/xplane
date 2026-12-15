use super::*;
use crate::runtime::testing::runtime;

const THRUST: &str = "sim/flightmodel/engine/POINT_thrust";
const AXIAL: &str = "sim/flightmodel/forces/faxil_plug_acf";
const TAS: &str = "sim/flightmodel/position/true_airspeed";

#[test]
fn static_thrust_loses_the_fitted_share_and_adds_to_other_plugins() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 4000.0);
    sim.set_float(AXIAL, 0, 25.0);
    update(&mut rt, true);
    let expected = 4000.0 * rt.airframe.loss.share;
    assert!((rt.airframe.applied_n - expected).abs() < 1e-6);
    assert!((f64::from(sim.value(AXIAL).f[0]) - (25.0 + expected)).abs() < 0.01);
    assert_eq!(board.read(&rt, "prop_loss_n"), Some(rt.airframe.applied_n));
}

#[test]
fn nothing_is_written_at_climb_speed_or_when_not_live() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 2500.0);
    sim.set_float(TAS, 0, 50.0);
    update(&mut rt, true);
    assert_eq!(rt.airframe.applied_n, 0.0);
    assert_eq!(sim.value(AXIAL).f[0], 0.0);

    sim.set_float(TAS, 0, 0.0);
    update(&mut rt, false);
    assert_eq!(rt.airframe.applied_n, 0.0);
    assert_eq!(sim.value(AXIAL).f[0], 0.0);
}

#[test]
fn parameters_accept_only_valid_values() {
    let (mut rt, _sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    assert!(board.write(&mut rt, "tune/prop_loss", 0.2));
    assert!((rt.airframe.loss.share - 0.2).abs() < 1e-6);
    assert!(board.write(&mut rt, "tune/prop_loss", 0.9));
    assert!((rt.airframe.loss.share - 0.2).abs() < 1e-6);
    assert!(board.write(&mut rt, "tune/prop_loss_fade_to", 0.3));
    assert_eq!(rt.airframe.loss.fade_to, Loss::default().fade_to);
    assert!(!board.write(&mut rt, "prop_loss_n", 1.0));
}

const BRAKE: &str = "sim/aircraft/overflow/acf_brake_co";
const GROUND: &str = "sim/flightmodel/position/groundspeed";

#[test]
fn brake_coefficient_follows_ground_speed_and_is_restored() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 1.0);
    update(&mut rt, true);
    assert_eq!(
        f64::from(sim.value(BRAKE).f[0]),
        f64::from(rt.airframe.brakes.hold as f32)
    );
    sim.set_float(GROUND, 0, 30.0);
    update(&mut rt, true);
    assert_eq!(
        f64::from(sim.value(BRAKE).f[0]),
        f64::from(rt.airframe.brakes.rolling as f32)
    );
    update(&mut rt, false);
    assert_eq!(sim.value(BRAKE).f[0], 1.0);
    assert_eq!(rt.airframe.brake_sent, 0.0);
}

#[test]
fn another_brake_writer_suspends_the_schedule_until_it_lets_go() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 1.0);
    update(&mut rt, true);
    sim.set_float(BRAKE, 0, 0.7);
    update(&mut rt, true);
    assert!(rt.airframe.brake_blocked);
    assert_eq!(sim.value(BRAKE).f[0], 0.7);
    update(&mut rt, true);
    assert_eq!(sim.value(BRAKE).f[0], 0.7);
    let mask = crate::engine::conflict::current(&rt);
    assert_eq!(mask & crate::engine::conflict::BRAKES, 64);
    crate::engine::conflict::recover(&mut rt, 5.0);
    assert!(rt.airframe.brake_blocked, "still another writer's value");
    sim.set_float(BRAKE, 0, 1.0);
    for _ in 0..25 {
        crate::engine::conflict::recover(&mut rt, 0.1);
    }
    update(&mut rt, true);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - rt.airframe.brakes.hold as f32).abs() < 1e-6);
}

#[test]
fn an_uncleared_force_is_not_added_twice_and_is_taken_back() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    rt.flight.rpm = 2700.0;
    sim.set_float(THRUST, 0, 4000.0);
    sim.set_float(AXIAL, 0, 25.0);
    // Nothing clears the force between these frames.
    for _ in 0..5 {
        update(&mut rt, true);
    }
    let own = rt.airframe.applied_n;
    assert!((f64::from(sim.value(AXIAL).f[0]) - (25.0 + own)).abs() < 0.01);
    // Withdrawn: the foreign 25 N stays.
    update(&mut rt, false);
    assert!((sim.value(AXIAL).f[0] - 25.0).abs() < 0.01);
    assert_eq!(rt.airframe.applied_n, 0.0);
    // A cleared force (as X-Plane does after each step) is written afresh.
    update(&mut rt, true);
    sim.set_float(AXIAL, 0, 0.0);
    update(&mut rt, true);
    assert!((f64::from(sim.value(AXIAL).f[0]) - own).abs() < 0.01);
}

#[test]
fn an_aircraft_reload_is_not_another_writer() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    sim.set_float(BRAKE, 0, 0.55);
    sim.set_float(GROUND, 0, 10.0);
    update(&mut rt, true);
    assert!((sim.value(BRAKE).f[0] - 0.26).abs() < 1e-5);
    // The aircraft file is read again: its own value is back.
    sim.set_float(BRAKE, 0, 0.55);
    reset(&mut rt);
    update(&mut rt, true);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - 0.26).abs() < 1e-5);
    // A new airport without a reload: the plugin's value is handed back.
    reset(&mut rt);
    assert!((sim.value(BRAKE).f[0] - 0.55).abs() < 1e-5);
    // A suspension ends with the next load as well.
    update(&mut rt, true);
    sim.set_float(BRAKE, 0, 0.7);
    update(&mut rt, true);
    assert!(rt.airframe.brake_blocked);
    reset(&mut rt);
    assert!(!rt.airframe.brake_blocked);
    assert!((sim.value(BRAKE).f[0] - 0.7).abs() < 1e-5);
}

const SLAT: &str = "sim/flightmodel2/controls/slat1_deploy_ratio";
const FLAPS: &str = "sim/cockpit2/controls/flap_system_deploy_ratio";

#[test]
fn the_stalling_angle_follows_the_flaps_and_not_the_handle() {
    let (mut rt, sim) = runtime();
    let mut board = Board::default();
    start(&mut rt, &mut board);
    // Full flaps with the motor dead and the handle up: X-Plane has run the
    // slat back, the flaps are still down.
    sim.set_float(FLAPS, 0, 1.0);
    sim.set_float(SLAT, 0, 0.0);
    update(&mut rt, false);
    assert_eq!(sim.value(SLAT).f[0], 0.0);
    update(&mut rt, true);
    assert_eq!(sim.value(SLAT).f[0], 1.0);
    for (flaps, share) in [(0.5, 0.35), (0.25, 0.175), (0.75, 0.675), (0.0, 0.0)] {
        sim.set_float(FLAPS, 0, flaps);
        update(&mut rt, true);
        assert!((sim.value(SLAT).f[0] - share).abs() < 1e-6);
    }
    // Nothing more to write once it is there, or for a bad reading.
    let writes = sim.value(SLAT).writes;
    update(&mut rt, true);
    sim.set_float(FLAPS, 0, f32::NAN);
    update(&mut rt, true);
    assert_eq!(sim.value(SLAT).writes, writes);
}
