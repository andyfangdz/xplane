use super::*;
use crate::runtime::testing::runtime;

const ALPHA: &str = "sim/aircraft/overflow/acf_stall_warn_alpha";
const FLAP: &str = "sim/cockpit2/controls/flap_system_deploy_ratio";
const LOCK: &str = "sim/operation/override/override_ias";
const PILOT: &str = "sim/cockpit2/gauges/indicators/airspeed_kts_pilot";

#[test]
fn the_warning_angle_follows_the_flaps_and_is_restored() {
    let (mut rt, sim) = runtime();
    assert!(bind(&mut rt));
    sim.set_float(ALPHA, 0, 11.0);
    schedule_warning(&mut rt, true);
    assert_eq!(rt.instruments.threshold, 10.5);
    assert_eq!(sim.value(ALPHA).f[0], 10.5);

    sim.set_float(FLAP, 0, 1.0);
    schedule_warning(&mut rt, true);
    assert!((rt.instruments.threshold - 7.8).abs() < 1e-12);
    assert_eq!(sim.value(ALPHA).f[0], 7.8_f64 as f32);

    schedule_warning(&mut rt, false);
    assert_eq!(rt.instruments.threshold, 0.0);
    assert_eq!(sim.value(ALPHA).f[0], 11.0);
}

#[test]
fn the_warning_angle_is_left_to_another_owner() {
    let (mut rt, sim) = runtime();
    assert!(bind(&mut rt));
    sim.set_float(ALPHA, 0, 12.0);
    schedule_warning(&mut rt, true);
    assert_eq!(rt.instruments.threshold, 0.0);
    assert_eq!(sim.value(ALPHA).writes, 0);

    sim.set_float(ALPHA, 0, 11.0);
    schedule_warning(&mut rt, true);
    sim.set_float(ALPHA, 0, 9.0);
    schedule_warning(&mut rt, true);
    assert!(rt.instruments.warned_conflict);
    assert_eq!(rt.instruments.threshold, 0.0);
    schedule_warning(&mut rt, false);
    assert_eq!(sim.value(ALPHA).f[0], 9.0);
}

fn cruising(sim: &crate::sim::fake::FakeSim) {
    sim.set_float("sim/weather/aircraft/speed_sound_ms", 0, 340.0);
    sim.set_float("sim/weather/aircraft/barometer_current_pas", 0, 101_325.0);
    sim.set_float("sim/flightmodel/position/true_airspeed", 0, 50.0);
    sim.set_float("sim/flightmodel/position/alpha", 0, 3.0);
}

#[test]
fn update_writes_the_indicated_airspeed() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    assert!(rt.instruments.available);
    cruising(&sim);
    update(&mut rt);

    let s = &rt.instruments;
    assert_eq!(s.owned, 1.0);
    assert_eq!(sim.value(LOCK).i[0], 1);
    // At sea level calibrated airspeed is close to true airspeed.
    assert!((s.kcas - 50.0 / 0.5144444444).abs() < 0.2, "{}", s.kcas);
    assert_eq!(s.calibrated, indicated_kias(s.kcas, 0.0, false));
    assert_eq!(sim.value(PILOT).f[0], s.calibrated as f32);
    assert_eq!(rt.flight.ias, s.calibrated);
    assert_eq!(s.axial_pitot, 0.0);

    // A pitot failure hands the indicators back.
    sim.set_int("sim/operation/failures/rel_pitot", 0, 6);
    update(&mut rt);
    assert_eq!(rt.instruments.owned, 0.0);
    assert_eq!(rt.instruments.calibrated, 0.0);
    assert_eq!(sim.value(LOCK).i[0], 0);
}

#[test]
fn unusual_attitudes_are_left_to_the_simulator_unless_under_canopy() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_float("sim/flightmodel/position/alpha", 0, 40.0);
    update(&mut rt);
    assert_eq!(rt.instruments.owned, 0.0);
    assert_eq!(sim.value(LOCK).writes, 0);

    sim.set_int("sim/cockpit2/switches/parachute_deploy", 0, 1);
    update(&mut rt);
    assert_eq!(rt.instruments.owned, 1.0);
    assert_eq!(rt.instruments.axial_pitot, 1.0);
    assert_eq!(rt.instruments.calibrated, rt.instruments.kcas);
}

#[test]
fn another_owner_of_the_override_blocks_the_calibration() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_int(LOCK, 0, 1);
    update(&mut rt);
    assert_eq!(rt.instruments.owned, 0.0);
    assert_eq!(sim.value(PILOT).writes, 0);
    assert_eq!(sim.value(LOCK).i[0], 1);
}

#[test]
fn bind_needs_writable_indicators() {
    let (mut rt, sim) = runtime();
    sim.with(PILOT, |v| v.writable = false);
    assert!(!bind(&mut rt));
    let (mut rt, sim) = runtime();
    sim.with(ALPHA, |v| v.writable = false);
    assert!(bind(&mut rt));
    assert!(!rt.instruments.stall_alpha.bound());
}
