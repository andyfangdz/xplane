use super::*;
use crate::num::{max, min};

fn near(a: f64, b: f64, tol: f64) -> bool {
    (a - b).abs() < tol
}

fn verify_column(flaps: f64, alternate: bool, speeds: &[i32]) {
    let ias = |cas: f64| indicated_kias(cas, flaps, alternate);
    let (mut prev_cas, mut prev_error) = (0.0, 0.0);
    let mut target = 60;
    for &cas in speeds {
        let cas = f64::from(cas);
        assert!(near(ias(cas), f64::from(target), 1e-10));
        let err = f64::from(target) - cas;
        // No correction overshoot between points, including the taxi extension.
        for i in 1..100 {
            let x = prev_cas + (cas - prev_cas) * f64::from(i) / 100.0;
            let e = ias(x) - x;
            assert!(e >= min(prev_error, err) - 1e-10);
            assert!(e <= max(prev_error, err) + 1e-10);
        }
        // First derivative continuous at every station and at both extensions.
        const H: f64 = 1e-5;
        assert!(near(
            (ias(cas) - ias(cas - H)) / H,
            (ias(cas + H) - ias(cas)) / H,
            1e-5
        ));
        prev_cas = cas;
        prev_error = err;
        target += 10;
    }
    assert!(near(
        ias(prev_cas + 40.0),
        prev_cas + 40.0 + prev_error,
        1e-10
    ));
    assert!(near(ias(0.0), 0.0, 1e-10));
    assert!(near(ias(1e-5) / 1e-5, 1.0, 1e-6));
}

#[test]
fn airspeed_test() {
    // Independent check against the rendered handbook pages. Each list
    // reads down one KCAS column from 60 KIAS in steps of 10 KIAS.
    verify_column(
        0.0,
        false,
        &[
            57, 68, 79, 89, 100, 111, 121, 132, 142, 152, 163, 173, 183, 193, 203,
        ],
    );
    verify_column(0.5, false, &[56, 68, 80, 91, 101, 111, 121, 131, 140, 149]);
    verify_column(1.0, false, &[57, 70, 80, 89, 99, 111]);
    verify_column(
        0.0,
        true,
        &[
            61, 68, 77, 85, 94, 103, 112, 121, 131, 141, 150, 160, 170, 179, 189, 198,
        ],
    );
    verify_column(
        0.5,
        true,
        &[58, 66, 74, 83, 92, 102, 112, 122, 132, 144, 155],
    );
    verify_column(1.0, true, &[54, 63, 72, 82, 92, 101, 110]);

    // Flap transit must be continuous, and a speed increase must increase
    // the indication, even when one detent has reached a chart limit.
    for alt in [false, true] {
        for percent in 0..=100 {
            let mut prev = 0.0;
            for i in 1..=2500 {
                let speed = indicated_kias(f64::from(i) / 10.0, f64::from(percent) / 100.0, alt);
                assert!(speed > prev && speed - prev < 0.2);
                prev = speed;
            }
        }
        for cas in [20., 57., 69., 95., 140., 210.] {
            let ias = |ratio: f64| indicated_kias(cas, ratio, alt);
            assert!(near(ias(0.25), 0.5 * (ias(0.0) + ias(0.5)), 1e-10));
            assert!(near(ias(0.75), 0.5 * (ias(0.5) + ias(1.0)), 1e-10));
            assert!(near(ias(0.5 - 1e-9), ias(0.5 + 1e-9), 1e-7));
        }
    }
    let nan = f64::NAN;
    assert!(indicated_kias(nan, 1.0, false).is_nan());
    assert!(indicated_kias(68.0, nan, false) == 68.0 && indicated_kias(68.0, 1.01, false) == 68.0);
    assert!(indicated_kias(-2.0, 0.0, false) == -2.0);
    assert!(indicated_kias(68.0, 0.0, false) == 70.0 && indicated_kias(145.0, 0.0, false) == 143.0);
}
