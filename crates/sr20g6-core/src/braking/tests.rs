use super::{Authority, Phase, Recorder};

fn arm(r: &mut Recorder) {
    for _ in 0..30 {
        r.step(0.1, 32.0, false, 0.0, 0.0, 0.0);
    }
    assert!(r.phase == Phase::Armed && r.roll_ft == 0.0 && r.peak_skid == 0.0);
}

fn tick(r: &mut Recorder, speed: f64, ground: bool) {
    r.step(0.1, speed, ground, 0.15, 0.25, 0.0);
}

#[test]
fn main() {
    let mut r = Recorder::default();
    for _ in 0..60 {
        tick(&mut r, 31.0, true);
    }
    for _ in 0..29 {
        tick(&mut r, 31.0, false);
    }
    tick(&mut r, 25.0, false);
    for _ in 0..29 {
        tick(&mut r, 31.0, false);
    }
    assert!(r.phase == Phase::Standby);
    tick(&mut r, 31.0, true);
    arm(&mut r);
    tick(&mut r, 25.0, true);
    assert!(r.phase == Phase::Standby);
    arm(&mut r);
    tick(&mut r, 31.0, true);
    tick(&mut r, 31.0, true);
    tick(&mut r, 31.0, false);
    assert!(r.phase == Phase::Armed && r.roll_ft == 0.0 && r.peak_brake == 0.0);

    // 30 m/s to zero at 2 m/s² covers 225 m. Both crossings are between frames.
    r.step(0.1, 30.0, true, 0.0, 0.2, 1.0);
    for i in 1..=150 {
        r.step(
            0.1,
            f64::from(150 - i) * 0.2,
            true,
            if i == 41 { 0.4 } else { 0.1 },
            0.25,
            if i < 3 { 1.0 } else { 0.03 },
        );
        if i == 1 {
            assert!(r.phase == Phase::Armed);
        }
        if i == 2 {
            assert!(r.phase == Phase::Rolling);
        }
        if i == 124 {
            assert!(r.decel_mps2 == 0.0);
        }
    }
    assert!((r.roll_ft * 0.3048 - 225.0).abs() < 1e-9);
    assert!((r.decel_mps2 - 2.0).abs() < 1e-10);
    assert!(r.peak_brake == 0.4 && r.peak_skid == 0.03);
    for _ in 0..8 {
        tick(&mut r, 0.0, true);
    }
    assert!(r.phase == Phase::Rolling);
    tick(&mut r, 0.0, true);
    assert!(r.phase == Phase::Stopped);
    let distance = r.roll_ft;
    for _ in 0..20 {
        tick(&mut r, 20.0, true);
    }
    assert!(r.roll_ft == distance && r.phase == Phase::Stopped);

    arm(&mut r);
    for _ in 0..3 {
        tick(&mut r, 29.0, true);
    }
    r.step(0.0, 0.0, false, 0.0, 0.0, 0.0);
    assert!(r.phase == Phase::Rolling);
    tick(&mut r, 29.0, false);
    assert!(r.phase == Phase::Invalid && r.roll_ft == 0.0 && r.peak_brake == 0.0);
    tick(&mut r, 29.0, true);
    arm(&mut r);
    r.step(0.02, f64::NAN, true, 0.0, 0.0, 0.0);
    assert!(r.phase == Phase::Invalid);
    arm(&mut r);
    r.step(0.6, 30.0, true, 0.0, 0.0, 0.0);
    assert!(r.phase == Phase::Invalid);
    r.reset();
    assert!(r.phase == Phase::Standby);
    arm(&mut r);
    tick(&mut r, 32.0, true);
    let mut now = 0.0;
    for i in 0..240 {
        let dt = if i % 2 != 0 { 0.097 } else { 0.053 };
        now += dt;
        r.step(
            dt,
            crate::num::max(0.0, 32.0 - 2.0 * now),
            true,
            0.0,
            0.0,
            1.0,
        );
    }
    assert!(r.phase == Phase::Stopped && r.peak_skid == 0.0);
    assert!((r.roll_ft * 0.3048 - 256.0).abs() < 0.003);
    assert!((r.decel_mps2 - 2.0).abs() < 1e-10);
}

#[test]
fn brake_authority_holds_static_and_fades_while_rolling() {
    let a = Authority::default();
    assert_eq!(a.coefficient(0.0), a.hold);
    assert_eq!(a.coefficient(-0.2), a.hold);
    assert_eq!(a.coefficient(3.0), a.rolling);
    assert_eq!(a.coefficient(20.0), a.rolling);
    let mid = a.coefficient(1.75);
    assert!((mid - (a.hold + a.rolling) / 2.0).abs() < 1e-12);
    assert!(a.coefficient(f64::NAN).is_nan());
    let bad = Authority {
        rolling: 0.9,
        ..Authority::default()
    };
    assert!(bad.coefficient(10.0).is_nan());
}

#[test]
fn tire_load_correction_is_limited_and_does_not_drive_the_pedals() {
    let mut m = super::MainLoad::default();
    assert_eq!(m.factor(32., 1., 1.), 1.);
    m.step(0.02, 2000., 2000.);
    assert_eq!(m.factor(32., 1., 1.), 1.5);
    assert_eq!(m.factor(32., 0.5, 0.5), 0.9375);
    assert_eq!(m.factor(32., 0., 1.), 1.);
    assert_eq!(m.factor(32., 1., 0.5), m.factor(-32., 0.5, 1.));
    assert_eq!(m.factor(3., 1., 1.), 1.);
    assert_eq!(m.factor(32., f64::NAN, 1.), 1.);
    m.step(0.16, 7000., 7000.);
    assert_eq!(m.newtons, 9000.);
    m.step(0.16, 13000., 13000.);
    assert_eq!(m.factor(20., 1., 1.), 0.75);
    for (dt, l, r) in [
        (0.0, 1., 1.),
        (0.1, -1., 0.),
        (0.1, 0., 0.),
        (0.1, f64::NAN, 1.),
        (0.1, 70000., 1.),
    ] {
        m.step(dt, l, r);
        assert_eq!(m.newtons, 0.);
        assert_eq!(m.factor(32., 1., 1.), 1.);
    }
}

#[test]
fn squeezing_the_pedals_never_reduces_brake_torque() {
    for newtons in [1000., 6500., 9000., 11000., 18000., 55000.] {
        let load = super::MainLoad { newtons };
        for speed in [0., 4., 9., 25., 40.] {
            let mut previous = 0.;
            for i in 0..=100 {
                let pedal = f64::from(i) / 100.;
                let factor = load.factor(speed, pedal, pedal);
                assert!((0.55..=1.50).contains(&factor));
                let torque = pedal * factor;
                assert!(torque >= previous);
                previous = torque;
            }
        }
    }
}

#[test]
fn rolling_authority_is_continuous_symmetric_and_bounded() {
    let a = Authority::default();
    for (v, expected) in [(10.0, 0.269), (27.0, 0.242), (34.0, 0.215), (90.0, 0.215)] {
        assert!((a.coefficient(v) - expected).abs() < 1e-7);
    }
    let mut previous = a.hold;
    for step in 0..=5000 {
        let v = f64::from(step) / 100.0;
        let value = a.coefficient(v);
        assert_eq!(value, a.coefficient(-v));
        assert!(value <= previous + 1e-9 && value >= a.fast - 1e-9);
        previous = value;
    }
    for fast in [0.0, 0.5, f64::NAN] {
        assert!(!Authority { fast, ..a }.valid());
    }
}
