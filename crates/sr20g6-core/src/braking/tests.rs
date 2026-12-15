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
    assert_eq!(a.coefficient(30.0), a.rolling);
    let mid = a.coefficient(1.75);
    assert!((mid - (a.hold + a.rolling) / 2.0).abs() < 1e-12);
    assert!(a.coefficient(f64::NAN).is_nan());
    let bad = Authority {
        rolling: 0.9,
        ..Authority::default()
    };
    assert!(bad.coefficient(10.0).is_nan());
}
