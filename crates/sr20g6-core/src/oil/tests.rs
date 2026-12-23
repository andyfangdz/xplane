use super::*;

#[test]
fn cold_pressure_falls_with_temperature_and_survives_a_pump_failure() {
    let psi = |c: f64| cold_pressure(66., 1600., c * 1.8 + 32.);
    for (c, observed) in [(17., 102.), (19., 100.), (23., 96.), (28., 91.)] {
        assert!((psi(c) - observed).abs() < 1.);
    }
    assert_eq!(psi(-40.), psi(15.));
    assert_eq!(psi(85.), 66.);
    assert_eq!(psi(110.), 66.);
    assert!(cold_pressure(66., 1000., 59.) < psi(15.));
    assert_eq!(cold_pressure(66., 500., 59.), 66.);
    let oil = OilSystem {
        gallery: 0.5,
        ..OilSystem::default()
    };
    assert_eq!(oil.pressure(psi(15.), 0.), 0.);
    assert_eq!(oil.pressure(psi(15.), 0.25), psi(15.) / 8.);
}

#[test]
fn cold_pressure_is_monotone_and_preserves_failures() {
    for rpm in [0., 550., 900., 1500., 2700.] {
        for oil_f in [0., 59., 108., 170., 235.] {
            let mut previous = -1.;
            for i in 0..=1400 {
                let native = f64::from(i) / 10.;
                let value = cold_pressure(native, rpm, oil_f);
                assert!(value >= previous);
                assert!(value >= native);
                if native <= 55. || native >= 115. {
                    assert_eq!(value, native);
                }
                previous = value;
            }
        }
    }
    assert!(cold_pressure(f64::NAN, 1700., 59.).is_nan());
    assert_eq!(cold_pressure(70., 2000., f64::NAN), 70.);
}

fn cruise(power_pct: f64, starvation: f64, pump_failed: bool) -> OilSample {
    OilSample {
        running: true,
        rpm: 2500.0,
        power_pct,
        oil_f: 190.0,
        pump_failed,
        starvation,
    }
}

/// Seconds until the engine seizes with full starvation at a fixed power.
fn seize_after(power_pct: f64) -> f64 {
    let mut oil = OilSystem {
        gallery: 1.0,
        ..OilSystem::default()
    };
    let mut t = 0.0;
    while !oil.seized && t < 7200.0 {
        oil.step(&cruise(power_pct, 1.0, true), 0.05);
        t += 0.05;
    }
    t
}

#[test]
fn a_failed_pump_takes_seconds_to_lose_pressure_and_minutes_to_hurt() {
    let mut oil = OilSystem {
        gallery: 1.0,
        ..OilSystem::default()
    };
    // The first second: pressure falling, nothing else yet.
    for _ in 0..20 {
        oil.step(&cruise(75.0, 0.0, true), 0.05);
    }
    assert!(
        oil.delivery > 0.55 && oil.delivery < 0.65,
        "{}",
        oil.delivery
    );
    assert_eq!(oil.effects(), OilEffects::default());
    // A minute of full starvation: hot oil, no roughness.
    for _ in 0..1200 {
        oil.step(&cruise(75.0, 1.0, true), 0.05);
    }
    assert!(oil.delivery < 1e-6);
    assert!(
        oil.temp_rise_f > 40.0 && oil.temp_rise_f < 70.0,
        "{}",
        oil.temp_rise_f
    );
    assert_eq!(oil.effects(), OilEffects::default());
    // Five minutes: rough and losing power, not yet seized.
    for _ in 0..4800 {
        oil.step(&cruise(75.0, 1.0, true), 0.05);
    }
    let e = oil.effects();
    assert!(
        e.roughness > 0.2 && e.power_loss > 0.0 && !oil.seized,
        "{e:?}"
    );
}

#[test]
fn seizure_time_depends_on_power() {
    let full = seize_after(75.0);
    let reduced = seize_after(40.0);
    let idle = seize_after(5.0);
    assert!((full - SEIZE_S).abs() < 1.0, "{full}");
    assert!(reduced > 1.4 * full && reduced < 1.7 * full, "{reduced}");
    assert!(idle > 3.0 * full, "{idle}");
}

#[test]
fn a_seized_engine_makes_no_power_or_pressure() {
    let mut oil = OilSystem {
        damage: 0.9999,
        gallery: 1.0,
        ..OilSystem::default()
    };
    let e = oil.step(&cruise(75.0, 1.0, true), 0.5);
    assert!(oil.seized);
    assert_eq!(e.power_loss, 1.0);
    assert_eq!(oil.pressure(60.0, 1.0), 0.0);
}

#[test]
fn pressure_builds_after_start_and_slower_when_cold() {
    for (oil_f, low, high) in [(150.0, 0.85, 0.99), (20.0, 0.25, 0.40)] {
        let mut oil = OilSystem::default();
        assert_eq!(oil.pressure(60.0, 1.0), 0.0);
        let mut s = cruise(10.0, 0.0, false);
        s.rpm = 800.0;
        s.oil_f = oil_f;
        for _ in 0..60 {
            oil.step(&s, 0.05);
        }
        let ratio = oil.pressure(60.0, 1.0) / 60.0;
        assert!(ratio > low && ratio < high, "{oil_f} F: {ratio}");
    }
}

#[test]
fn invalid_steps_change_nothing_and_a_stopped_engine_cools() {
    let mut oil = OilSystem {
        temp_rise_f: 50.0,
        damage: 0.5,
        ..OilSystem::default()
    };
    let before = oil;
    oil.step(&cruise(75.0, 1.0, true), 1.5);
    oil.step(&cruise(f64::NAN, 1.0, true), 0.1);
    assert_eq!(oil, before);
    let mut stopped = cruise(0.0, 1.0, false);
    stopped.running = false;
    stopped.rpm = 0.0;
    for _ in 0..600 {
        oil.step(&stopped, 1.0);
    }
    assert!(oil.temp_rise_f < 8.0 && oil.damage == 0.5);
}
