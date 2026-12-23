use super::*;

fn near(actual: f64, expected: f64) -> bool {
    (actual - expected).abs() < 1e-8
}

fn point(lb: f64, fs: f64, inside: bool) -> Point {
    Point { lb, fs, inside }
}

fn loads(load: [f64; 6]) -> Inputs {
    Inputs {
        load,
        ..Inputs::default()
    }
}

#[test]
fn envelope() {
    const { assert!(MAX_TAKEOFF_LB == 3150.0 && MAX_LANDING_LB == 3150.0) };
    const { assert!(MAX_RAMP_LB == 3159.0 && MAX_BAGGAGE_LB == 130.0) };
    const { assert!(EMPTY_LB == 2184.0 && EMPTY_FS == 141.68) };
    // Fig. 2-1 vertices, points on both segments and just beyond each edge.
    let limits = [
        [2100.0, 137.8],
        [2400.0, 138.45],
        [2700.0, 139.1],
        [2925.0, 140.1],
        [3150.0, 141.1],
    ];
    for row in limits {
        let lb = row[0];
        assert!(near(forward(lb), row[1]));
        assert!(at_fuel(&point(lb, row[1], false), 0.0).inside);
        assert!(at_fuel(&point(lb, 148.1, false), 0.0).inside);
        assert!(!at_fuel(&point(lb, row[1] - 0.001, true), 0.0).inside);
        assert!(!at_fuel(&point(lb, 148.101, true), 0.0).inside);
    }
    assert!(!at_fuel(&point(2099.0, 145.0, false), 0.0).inside);
    assert!(!at_fuel(&point(3151.0, 145.0, false), 0.0).inside);
    assert!(forward(2099.0).is_nan() && forward(3151.0).is_nan());
    // Recompute the graph point at every fuel level, including when the
    // aircraft crosses the aft boundary without exceeding maximum weight.
    let rear = point(2700.0, 148.0, true);
    assert!(at_fuel(&rear, 36.0).inside);
    assert!(!at_fuel(&rear, 42.0).inside);
    assert!(at_fuel(&rear, -1.0).fs.is_nan());
}

#[test]
fn stations() {
    let arms = [143.5, 143.5, 180.0, 180.0, 180.0, 208.0];
    for (i, arm) in arms.into_iter().enumerate() {
        let mut input = Inputs::default();
        input.load[i] = 100.0;
        let zero = compute(&input).zero;
        assert!(zero.lb == 2284.0);
        assert!(near(zero.lb * zero.fs - 2184.0 * 141.68, 100.0 * arm));
    }
    // Full-fuel aircraft fixture in airframe.md.
    let mut input = loads([200.0, 200.0, 0.0, 115.0, 115.0, 0.0]);
    input.remaining_gal = 56.0;
    input.initial_gal = input.remaining_gal;
    let mut r = compute(&input);
    assert!(r.zero.lb == 2814.0 && near(r.zero.fs, 145.0707604833));
    assert!(r.ramp.lb == 3150.0 && near(r.ramp.fs, 146.1192126984));
    assert!(r.takeoff.lb == 3141.0 && near(r.takeoff.fs, 146.0940528494));
    assert!(near(
        r.ramp.fs * r.ramp.lb - r.takeoff.fs * r.takeoff.lb,
        1394.1
    ));
    assert!(r.current.inside && r.takeoff.inside);
    input.load[0] += 9.0;
    r = compute(&input);
    assert!(r.ramp.lb == MAX_RAMP_LB && !r.ramp.inside);
    assert!(r.takeoff.lb == 3150.0 && r.takeoff.inside);
    input.load[0] += 1.0;
    r = compute(&input);
    assert!(!r.takeoff.inside && r.ramp.lb > MAX_RAMP_LB);
    input.initial_gal = 1.0;
    r = compute(&input);
    assert!(r.ramp.lb == r.zero.lb + 6.0 && r.takeoff.lb == r.zero.lb);
    assert!(r.takeoff.fs == r.zero.fs);
}

#[test]
fn flight() {
    let mut input = Inputs {
        load: [180.0, 150.0, 30.0, 60.0, 55.0, 55.0],
        reserve_gal: 8.0,
        taxi_lb: TAXI_LB,
        initial_gal: 56.0,
        remaining_gal: 36.0,
        gph: 10.0,
        hours: 1.5,
        airborne: true,
    };
    let mut r = compute(&input);
    assert!(r.estimated && r.zero.lb == 2714.0 && near(r.zero.fs, 145.2926013265));
    assert!(r.ramp.lb == 3050.0 && near(r.ramp.fs, 146.3509901639));
    assert!(r.takeoff.lb == 3041.0 && near(r.takeoff.fs, 146.3256889181));
    assert!(r.current.lb == 2930.0 && near(r.current.fs, 146.0008600683));
    assert!(r.landing.lb == 2840.0 && near(r.landing.fs, 145.7188450704));
    assert!(r.landing_fuel_lb == 126.0 && r.excess_lb == 78.0);
    // Consuming the exact reserve hits the amber threshold. A destination
    // beyond fuel exhaustion retains signed values but no fictitious CG.
    input.remaining_gal = 23.0;
    r = compute(&input);
    assert!(r.takeoff.lb == 3041.0 && r.landing_fuel_lb == 48.0 && r.excess_lb == 0.0);
    input.remaining_gal = 15.0;
    r = compute(&input);
    assert!(r.estimated && r.landing_fuel_lb == 0.0 && r.excess_lb == -48.0);
    assert!(r.landing.inside && near(r.landing.fs, r.zero.fs));
    input.remaining_gal = 13.0;
    r = compute(&input);
    assert!(r.estimated && r.landing_fuel_lb == -12.0 && r.excess_lb == -60.0);
    assert!(r.landing.lb == 2702.0 && !r.landing.inside && r.landing.fs.is_nan());
}

#[test]
fn unavailable() {
    let mut input = Inputs {
        remaining_gal: 26.0,
        gph: 12.0,
        hours: 1.0,
        ..Inputs::default()
    };
    let mut r = compute(&input);
    assert!(!r.estimated && r.landing.lb.is_nan() && r.landing_fuel_lb.is_nan());
    assert!(r.excess_lb.is_nan() && r.current.lb == 2340.0);
    input.airborne = true;
    input.hours = MISSING;
    assert!(!compute(&input).estimated);
    input.hours = -1.0;
    assert!(!compute(&input).estimated);
    input.hours = 0.0;
    assert!(compute(&input).landing.lb == 2340.0);
    input.gph = MISSING;
    assert!(!compute(&input).estimated);
    input.gph = 10.0;
    input.reserve_gal = MISSING;
    input.initial_gal = 57.0;
    r = compute(&input);
    assert!(r.estimated && r.current.inside && r.excess_lb.is_nan());
    assert!(r.ramp.lb.is_nan() && r.takeoff.fs.is_nan());
    input.initial_gal = 26.0;
    input.remaining_gal = MISSING;
    r = compute(&input);
    assert!(!r.estimated && r.current.lb.is_nan() && r.ramp.inside);
    input.load[4] = -1.0;
    assert!(compute(&input).zero.lb.is_nan());
    input.load[4] = MISSING;
    assert!(compute(&input).ramp.lb.is_nan());
}

#[test]
fn taxi_changes_only_the_takeoff_point_and_mac_tracks_current_cg() {
    let mut i = Inputs {
        initial_gal: 26.0,
        remaining_gal: 25.7,
        taxi_lb: 0.0,
        load: [185.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        reserve_gal: 10.5,
        airborne: true,
        gph: 10.0,
        hours: 1.0,
    };
    let start = compute(&i);
    assert!(near(start.takeoff.lb, 2525.0));
    assert!(near(start.ramp.lb, start.takeoff.lb));
    assert!(near(start.current.lb, 2523.2));
    assert!(near(start.landing_fuel_lb, 94.2));
    assert!(near(start.excess_lb, 31.2));
    for taxi in [1.0, 9.0, 12.0, 155.0, 156.0, 336.0] {
        i.taxi_lb = taxi;
        let plan = compute(&i);
        assert!(near(plan.takeoff.lb, 2525.0 - taxi.min(156.0)));
        assert!(near(plan.current.fs, start.current.fs));
        assert!(near(plan.landing.lb, start.landing.lb));
        assert!(near(plan.ramp.lb, start.ramp.lb));
        assert!(near(plan.excess_lb, start.excess_lb));
    }
    for bad in [f64::NAN, f64::INFINITY, -1.0] {
        i.taxi_lb = bad;
        let plan = compute(&i);
        assert!(plan.takeoff.lb.is_nan());
        assert!(near(plan.current.lb, start.current.lb));
    }
    assert!(near(percent_mac(133.1), 0.0));
    assert!(near(percent_mac(180.8), 100.0));
    assert!(near(percent_mac(145.025), 25.0));
    assert!(percent_mac(f64::NAN).is_nan());
}
