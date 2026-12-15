use super::*;

#[test]
fn coefficients_hold_to_half_flaps_and_then_move_to_the_full_value() {
    let curve = Curve {
        half: 0.6,
        full: 0.8,
    };
    for (flaps, value) in [(0.0, 0.6), (0.3, 0.6), (0.5, 0.6), (0.75, 0.7), (1.0, 0.8)] {
        assert!((curve.at(flaps) - value).abs() < 1e-12, "{flaps}");
    }
    for bad in [-0.01, 1.01, f64::NAN, f64::INFINITY] {
        assert!(curve.at(bad).is_nan());
    }
}

#[test]
fn the_second_notch_adds_lift_and_nose_down_moment() {
    let f = Flaps::default();
    assert!(f.valid());
    assert!(f.lift.full > f.lift.half);
    assert!(f.moment.full < f.moment.half);
}

#[test]
fn unusable_parameters_are_refused() {
    let good = Flaps::default();
    for (lift, moment) in [
        (0.0, -0.2),
        (2.0, -0.2),
        (f64::NAN, -0.2),
        (0.7, 0.1),
        (0.7, f64::NAN),
    ] {
        let mut f = good;
        f.lift.full = lift;
        f.moment.half = moment;
        assert!(!f.valid(), "{lift} {moment}");
    }
}
