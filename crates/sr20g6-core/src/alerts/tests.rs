use super::{Alerts, Sample, oil_level};

fn sample(temp: f64, kias: f64, flap: f64, crank: f64, brake: f64, heat: bool) -> Sample {
    Sample {
        heat_on: heat,
        heat_power: false,
        oat_c: temp,
        kias,
        flap_pct: flap,
        starter_s: crank,
        parked: 1.0,
        oil_psi: 20.0,
        rpm: 2000.0,
        brake_f: brake,
        co_ppm: 51.0,
    }
}

#[test]
fn main() {
    let mut a = Alerts::default();
    for _ in 0..15 {
        a.update(1.0, &sample(5.0, 115.0, 100.0, 15.0, 269.0, false));
    }
    assert!(a.required == 0.0 && a.overspeed == 0.0 && a.starter == 0.0 && a.brake == 0.0);
    for _ in 0..4 {
        a.update(1.0, &sample(4.0, 116.0, 100.0, 16.0, 280.0, false));
    }
    assert!(a.overspeed == 0.0 && a.brake == 0.0 && a.starter == 2.0);
    a.update(1.0, &sample(4.0, 116.0, 100.0, 30.0, 293.0, false));
    assert!(a.overspeed == 2.0 && a.brake == 2.0 && a.starter == 2.0);
    for _ in 0..10 {
        a.update(1.0, &sample(4.0, 156.0, 50.0, 31.0, 294.0, false));
    }
    assert!(a.required == 2.0 && a.overspeed == 2.0 && a.brake == 3.0 && a.starter == 3.0);
    assert!(a.co == 3.0 && a.oil == 3.0 && a.park == 2.0);
    a.update(1.0, &sample(4.0, 155.0, 50.0, 0.0, 200.0, true));
    assert!(a.required == 0.0 && a.overspeed == 0.0 && a.heat == 2.0 && a.brake == 0.0);
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.0, 0.0, true);
    assert!(a.brake_f == 60.0);
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.2, 0.2, true);
    assert!(a.brake_f > 60.0);
    let f = a.brake_f;
    a.wheel(1.0, 60.0, 20.0, 2000.0, 0.2, 0.2, false);
    assert!(a.brake_f < f && a.brake_f > 60.0);
}

/// Finding 23: a lost input drops only its own alert.
#[test]
fn lost_inputs_drop_only_their_alerts() {
    let mut a = Alerts::default();
    let mut s = sample(-10.0, 160.0, 100.0, 31.0, 300.0, false);
    for _ in 0..20 {
        a.update(1.0, &s);
    }
    assert!(a.required == 2.0 && a.overspeed == 2.0 && a.oil == 3.0 && a.park == 2.0);
    s.oat_c = f64::NAN;
    s.oil_psi = f64::NAN;
    s.parked = f64::NAN;
    a.update(1.0, &s);
    assert_eq!((a.required, a.oil, a.park), (0.0, 0.0, 0.0));
    assert!(a.overspeed == 2.0 && a.starter == 3.0 && a.brake == 3.0 && a.co == 3.0);
    assert_eq!(a.cold_s, 0.0);
    s.kias = f64::NAN;
    a.update(1.0, &s);
    assert_eq!((a.overspeed, a.fast_s), (0.0, 0.0));
}

/// Finding 22: the oil pressure warning shows with the engine stopped.
#[test]
fn oil_pressure_levels() {
    assert_eq!(oil_level(0.0, 0.0), 3.0);
    assert_eq!(oil_level(0.0, f64::NAN), 3.0);
    assert_eq!(oil_level(-0.3, 0.0), 3.0);
    assert_eq!(oil_level(24.9, 2500.0), 3.0);
    assert_eq!(oil_level(25.0, 2500.0), 2.0);
    assert_eq!(oil_level(54.9, 1001.0), 2.0);
    assert_eq!(oil_level(54.9, 1000.0), 0.0);
    assert_eq!(oil_level(40.0, f64::NAN), 0.0);
    assert_eq!(oil_level(55.0, 2500.0), 0.0);
    assert_eq!(oil_level(115.0, 2500.0), 0.0);
    assert_eq!(oil_level(115.1, 2500.0), 3.0);
    assert_eq!(oil_level(f64::NAN, 2500.0), 0.0);
}
