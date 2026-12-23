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

const BLOCKED: &str = "sim/operation/failures/rel_static";
const ALTERNATE: &str = "sim/cockpit2/switches/alternate_static_air_ratio";

#[test]
fn a_fully_open_valve_bypasses_only_the_external_static_blockage() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_float("sim/weather/aircraft/speed_sound_ms", 0, 340.294);
    sim.set_float("sim/flightmodel/position/true_airspeed", 0, 57.61778);
    update(&mut rt);
    assert!((rt.instruments.calibrated - 111.0).abs() < 0.01);
    sim.set_int(BLOCKED, 0, 6);
    for ratio in [0.0, 0.5, 0.99999, 1.0, 0.75, 1.0, f32::NAN, 1.0] {
        sim.set_float(ALTERNATE, 0, ratio);
        let written = sim.value(PILOT).writes;
        update(&mut rt);
        assert_eq!(sim.value(BLOCKED).i[0], 6);
        if ratio == 1.0 {
            assert_eq!(rt.instruments.owned, 1.0);
            assert_eq!(sim.value(LOCK).i[0], 1);
            assert!((rt.instruments.kcas - 112.0).abs() < 0.01);
            for gauge in &rt.instruments.gauges {
                assert!((sim.value(gauge.name).f[0] - 120.0).abs() < 0.01);
            }
        } else {
            assert_eq!(rt.instruments.owned, 0.0);
            assert_eq!(sim.value(LOCK).i[0], 0);
            assert_eq!(sim.value(PILOT).writes, written);
        }
    }
    let before_repair = sim.value(PILOT).f[0];
    sim.set_int(BLOCKED, 0, 0);
    update(&mut rt);
    assert_eq!(sim.value(PILOT).f[0], before_repair);
    sim.set_float(ALTERNATE, 0, 0.0);
    update(&mut rt);
    assert!((sim.value(PILOT).f[0] - 111.0).abs() < 0.01);
}

#[test]
fn alternate_static_still_yields_to_other_failures_ice_and_owners() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_int(BLOCKED, 0, 6);
    sim.set_float(ALTERNATE, 0, 1.0);
    sim.set_int(LOCK, 0, 1);
    update(&mut rt);
    assert_eq!(sim.value(LOCK).i[0], 1);
    assert_eq!(rt.instruments.owned, 0.0);
    assert_eq!(sim.value(PILOT).writes, 0);
    sim.set_int(LOCK, 0, 0);
    for other in rt.instruments.failures.each_ref().map(|r| r.name) {
        if other == BLOCKED {
            continue;
        }
        update(&mut rt);
        assert_eq!(rt.instruments.owned, 1.0);
        sim.set_int(other, 0, 6);
        let writes = sim.value(PILOT).writes;
        update(&mut rt);
        assert_eq!(sim.value(LOCK).i[0], 0, "{other}");
        assert_eq!(sim.value(PILOT).writes, writes);
        assert_eq!(sim.value(BLOCKED).i[0], 6);
        sim.set_int(other, 0, 0);
    }
    for ice in rt.instruments.ice.each_ref().map(|r| r.name) {
        update(&mut rt);
        assert_eq!(rt.instruments.owned, 1.0);
        sim.set_float(ice, 0, 0.01);
        update(&mut rt);
        assert_eq!(rt.instruments.owned, 0.0, "{ice}");
        assert_eq!(sim.value(LOCK).i[0], 0);
        sim.set_float(ice, 0, 0.0);
    }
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

#[test]
fn an_adc_fault_keeps_the_other_indications_calibrated() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_float("sim/weather/aircraft/speed_sound_ms", 0, 340.294);
    sim.set_float("sim/flightmodel/position/true_airspeed", 0, 57.61778);
    for mask in [1, 2, 3, 0] {
        for (i, name) in ADC.iter().enumerate() {
            sim.set_int(name, 0, if mask & (1 << i) != 0 { 6 } else { 0 });
        }
        for g in &rt.instruments.gauges {
            sim.set_float(g.name, 0, 64.0);
        }
        let counts = rt.instruments.gauges.map(|g| sim.value(g.name).writes);
        update(&mut rt);
        assert_eq!(sim.value(LOCK).i[0], 1);
        for (i, g) in rt.instruments.gauges.iter().enumerate() {
            let v = sim.value(g.name);
            if mask & (1 << i) == 0 {
                assert!((v.f[0] - 111.0).abs() < 0.01);
            } else {
                assert_eq!(v.writes, counts[i]);
                assert_eq!(v.f[0], 64.0);
            }
        }
    }
    sim.set_int(ADC[0], 0, 6);
    for r in rt.instruments.failures {
        if ADC.contains(&r.name) {
            continue;
        }
        sim.set_int(r.name, 0, 6);
        update(&mut rt);
        assert_eq!(sim.value(LOCK).i[0], 0);
        sim.set_int(r.name, 0, 0);
    }
    sim.set_int(LOCK, 0, 1);
    update(&mut rt);
    assert_eq!(rt.instruments.owned, 0.0);
    assert_eq!(sim.value(LOCK).i[0], 1);
}

#[test]
fn secondary_pressure_error_keeps_the_native_discrepancy_local() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_float("sim/weather/aircraft/speed_sound_ms", 0, 340.294);
    sim.set_float("sim/flightmodel/position/true_airspeed", 0, 57.61778);
    sim.set_int(SECONDARY_STATIC_ERROR, 0, 6);
    let raw = rt.instruments.secondary_kcas.name;
    let sensors = rt.instruments.gauges;
    for measured in [123.0_f32, 90.0, 0.0, 151.0] {
        sim.set_float(raw, 0, measured);
        let before = sim.value(raw).writes;
        update(&mut rt);
        assert_eq!(sim.value(LOCK).i[0], 1);
        assert_eq!(sim.value(raw).writes, before);
        assert_eq!(sim.value(raw).f[0], measured);
        assert_eq!(sim.value(SECONDARY_STATIC_ERROR).i[0], 6);
        assert!((sim.value(sensors[0].name).f[0] - 111.0).abs() < 0.01);
        assert!((sim.value(sensors[2].name).f[0] - 111.0).abs() < 0.01);
        assert_eq!(
            sim.value(sensors[1].name).f[0],
            indicated_kias(f64::from(measured), 0.0, false) as f32
        );
    }
    for bad in [f32::NAN, f32::INFINITY, -1.0] {
        sim.set_float(raw, 0, bad);
        let before = sim.value(PILOT).writes;
        update(&mut rt);
        assert_eq!(sim.value(PILOT).writes, before);
        assert_eq!(sim.value(LOCK).i[0], 0);
    }
    sim.set_float(raw, 0, 126.0);
    rt.instruments.secondary_kcas.unbind();
    update(&mut rt);
    assert_eq!(sim.value(LOCK).i[0], 0);
    sim.set_int(SECONDARY_STATIC_ERROR, 0, 0);
    update(&mut rt);
    assert_eq!(sim.value(LOCK).i[0], 1);
}

#[test]
fn a_stuck_secondary_indicator_does_not_freeze_the_standby_or_move_the_pilot_tape() {
    let (mut rt, sim) = runtime();
    rt.instruments.available = bind(&mut rt);
    cruising(&sim);
    sim.set_int(SECONDARY_INDICATOR, 0, 6);
    let [pilot, other, standby] = rt.instruments.gauges;
    sim.set_float(other.name, 0, 93.0);
    let before = sim.value(other.name).writes;
    for tas in [50.0, 47.0, 52.0] {
        sim.set_float("sim/flightmodel/position/true_airspeed", 0, tas);
        update(&mut rt);
        assert_eq!(sim.value(LOCK).i[0], 1);
        assert_eq!(sim.value(other.name).f[0], 93.0);
        assert_eq!(sim.value(other.name).writes, before);
        assert_eq!(sim.value(pilot.name).f[0], rt.instruments.calibrated as f32);
        assert_eq!(sim.value(standby.name).f[0], sim.value(pilot.name).f[0]);
    }
    sim.set_int(SECONDARY_STATIC_ERROR, 0, 6);
    update(&mut rt);
    assert_eq!(sim.value(LOCK).i[0], 0);
    sim.set_int(SECONDARY_INDICATOR, 0, 0);
    sim.set_int(SECONDARY_STATIC_ERROR, 0, 0);
    update(&mut rt);
    assert_eq!(sim.value(other.name).f[0], sim.value(pilot.name).f[0]);
}
