use super::*;

fn sample(airframe_ice: f64, oat_c: f64, alternate: bool, fault: f64) -> InductionSample {
    InductionSample {
        airframe_ice,
        oat_c,
        alternate,
        fault,
    }
}

#[test]
fn ice_builds_with_airframe_ice_below_freezing_and_alternate_air_relieves_it() {
    let mut air = Induction::default();
    assert_eq!(air.step(&sample(0.0, -5.0, false, 0.0), 0.1), 1.0);
    // Airframe ice growing 0.01 a minute for ten minutes.
    let mut opening = 1.0;
    let mut readings = Vec::new();
    for second in 1..=600 {
        let ice = f64::from(second) * 0.01 / 60.0;
        opening = air.step(&sample(ice, -5.0, false, 0.0), 1.0);
        if second % 120 == 0 {
            readings.push(opening);
        }
    }
    // A gradual loss, not a step.
    assert!(readings.windows(2).all(|w| w[1] < w[0]), "{readings:?}");
    assert!((air.ice - 0.6).abs() < 1e-9, "{}", air.ice);
    assert!((opening - (1.0 - 0.85 * 0.6)).abs() < 1e-9);
    // Alternate air bypasses the filter, which stays iced.
    assert_eq!(air.step(&sample(0.1, -5.0, true, 0.0), 1.0), 1.0);
    assert!(air.ice > 0.59);
    assert_eq!(Induction::intake_oat(-5.0, true), 10.0);
}

#[test]
fn no_ice_above_freezing_and_it_melts() {
    let mut air = Induction {
        ice: 0.5,
        ..Induction::default()
    };
    air.step(&sample(0.0, 10.0, false, 0.0), 0.5);
    // Eight degrees above freezing for half a second.
    assert!((air.ice - (0.5 - 0.5 * 8.0 / 600.0)).abs() < 1e-12);
    for second in 1..=20 {
        air.step(&sample(f64::from(second) * 0.001, 12.0, false, 0.0), 1.0);
    }
    // Ten degrees above freezing melts a sixtieth a second, and airframe ice
    // growing above freezing adds none.
    assert!((air.ice - (0.5 - 4.0 / 600.0 - 200.0 / 600.0)).abs() < 1e-9);
    for _ in 0..90 {
        air.step(&sample(0.03, 12.0, false, 0.0), 1.0);
    }
    assert_eq!(air.ice, 0.0);
}

#[test]
fn the_selectable_fault_blocks_without_ice() {
    let mut air = Induction::default();
    let blocked = air.step(&sample(0.0, 15.0, false, RESTRICTED), 0.1);
    assert!((blocked - 0.745).abs() < 1e-9);
    assert_eq!(air.step(&sample(0.0, 15.0, true, RESTRICTED), 0.1), 1.0);
    // Bad samples leave the ice alone.
    air.ice = 0.2;
    air.step(&sample(f64::NAN, -5.0, false, 0.0), 0.1);
    air.step(&sample(0.5, -5.0, false, 0.0), 2.0);
    assert_eq!(air.ice, 0.2);
}
