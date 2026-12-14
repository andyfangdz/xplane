use super::*;
use std::cell::Cell;

const fn fix(lat: f64, lon: f64, nav_ref: i32) -> Fix {
    Fix { lat, lon, nav_ref }
}

#[test]
fn main() {
    const FIXES: [Fix; 4] = [
        fix(0.0, -30.0, 3),
        fix(0.0, 0.0, 4),
        fix(0.0, 1.0, -1),
        fix(1.0, 1.0, 6),
    ];
    let degree = leg_nm(&FIXES[1], &FIXES[2]);
    assert!((degree - 60.04054).abs() < 0.0001);
    assert!((leg_nm(&fix(0.0, 179.5, 1), &fix(0.0, -179.5, 2)) - degree).abs() < 1e-9);
    assert!((leg_nm(&fix(89.0, 0.0, 1), &fix(89.0, 180.0, 2)) - 2.0 * degree).abs() < 1e-9);
    assert!((leg_nm(&fix(0.0, 0.0, -1), &fix(0.0, 180.0, -1)) - 180.0 * degree).abs() < 1e-8);
    assert!(leg_nm(&FIXES[0], &FIXES[0]) == 0.0);
    assert!(leg_nm(&fix(91.0, 0.0, -1), &FIXES[0]).is_nan());
    assert!(leg_nm(&FIXES[0], &fix(0.0, -181.0, -1)).is_nan());

    let calls = Cell::new(0);
    let read = |i: i32| {
        assert!((0..4).contains(&i));
        calls.set(calls.get() + 1);
        FIXES[i as usize]
    };
    // No active pilot plan, OBS/SUSP or missing GPS DME.
    assert!(estimate(42.0, 120.0, 0, -1, 0, -1, read).is_nan());
    assert!(estimate(f64::NAN, 120.0, 4, 1, 0, 4, read).is_nan());
    assert!(estimate(-0.01, 120.0, 4, 1, 0, 4, read).is_nan());
    assert!(estimate(42.0, 0.0, 4, 1, 0, 4, read).is_nan());
    assert!(estimate(42.0, f64::NAN, 4, 1, 0, 4, read).is_nan());
    assert!(estimate(42.0, 120.0, 4, -1, 0, 4, read).is_nan());
    assert!(estimate(42.0, 120.0, 4, 4, 0, 4, read).is_nan());
    assert!(estimate(42.0, 120.0, -1, 0, 0, 4, read).is_nan());
    assert!(estimate(42.0, 120.0, 4, 1, 3, 4, read).is_nan());
    // A GPS-only Direct-To is unambiguous with no plan and a valid GPS ref.
    assert!(estimate(30.0, 120.0, 0, -1, 0, 0, read) == 0.25);
    assert!(estimate(30.0, 120.0, 0, 0, 0, 5, read) == 0.25);
    assert!(calls.get() == 0);
    // Skip completed waypoints. Include the partial first leg only once,
    // both onward legs and a valid user fix without a navaid reference.
    assert!(
        (estimate(42.0, 120.0, 4, 1, 0, 4, read) - (42.0 + 2.0 * degree) / 120.0).abs() < 1e-10
    );
    assert!(calls.get() == 3);
    assert!(estimate(30.0, 120.0, 4, 3, 0, 6, read) == 0.25);
    assert!(estimate(30.0, 120.0, 1, 0, 0, 3, read) == 0.25);
    assert!(estimate(0.0, 120.0, 1, 0, 0, 3, read) == 0.0);
    assert!(estimate(42.0, 120.0, 4, 1, 0, -1, read).is_nan());
    assert!(estimate(42.0, 120.0, 4, 1, 0, 7, read).is_nan());
    assert!(estimate(42.0, 120.0, 4, 2, 0, 7, read).is_nan());
    assert!((estimate(42.0, 120.0, 4, 2, 0, -1, read) - (42.0 + degree) / 120.0).abs() < 1e-10);
    // XPLM410's per-plan count is authoritative even for long plans.
    let long_plan = |i: i32| fix(0.0, f64::from(i), i);
    assert!(
        (estimate(42.0, 120.0, 151, 100, 0, 100, long_plan) - (42.0 + 50.0 * degree) / 120.0).abs()
            < 1e-10
    );
    let gap = |i: i32| {
        if i == 2 {
            fix(f64::NAN, f64::NAN, -1)
        } else {
            read(i)
        }
    };
    assert!(estimate(42.0, 120.0, 4, 1, 0, 4, gap).is_nan());
    assert!(estimate(42.0, 120.0, 4, 2, 0, -1, gap).is_nan());
}
