use super::*;

const HEALTHY: Faults = Faults {
    dead_magneto: 0,
    fouled_plug: 0,
};

#[test]
fn a_healthy_engine_adds_only_the_left_right_difference() {
    assert_eq!(effects(key::BOTH, &HEALTHY), IgnitionEffects::default());
    assert_eq!(effects(key::RIGHT, &HEALTHY), IgnitionEffects::default());
    let left = effects(key::LEFT, &HEALTHY);
    assert_eq!(left.power_loss, LEFT_LATE_LOSS);
    assert_eq!(left.roughness, 0.0);
}

#[test]
fn a_fouled_plug_shows_on_one_magneto_only() {
    // The plug the left magneto fires in cylinder 3.
    let f = Faults {
        dead_magneto: 0,
        fouled_plug: 3,
    };
    let both = effects(key::BOTH, &f);
    assert!((both.power_loss - ONE_PLUG_LOSS).abs() < 1e-12 && both.roughness == 0.0);
    let left = effects(key::LEFT, &f);
    assert_eq!(left.dead, [false, false, true, false]);
    assert!((left.power_loss - DEAD_CYLINDER_LOSS - LEFT_LATE_LOSS).abs() < 1e-12);
    assert_eq!(left.roughness, 0.5);
    assert_eq!(effects(key::RIGHT, &f), IgnitionEffects::default());
    // The right magneto's plug in cylinder 2 shows on the right.
    let f = Faults {
        dead_magneto: 0,
        fouled_plug: 6,
    };
    assert_eq!(effects(key::RIGHT, &f).dead, [false, true, false, false]);
    assert!(!effects(key::LEFT, &f).dead.iter().any(|&d| d));
}

#[test]
fn a_dead_magneto_stops_the_engine_on_that_side() {
    let f = Faults {
        dead_magneto: 1,
        fouled_plug: 0,
    };
    let left = effects(key::LEFT, &f);
    assert_eq!((left.power_loss, left.roughness), (1.0, 1.0));
    assert_eq!(left.dead, [true; 4]);
    assert_eq!(effects(key::RIGHT, &f), IgnitionEffects::default());
    // On BOTH every cylinder runs on one plug: no roughness, a small loss.
    let both = effects(key::BOTH, &f);
    assert!((both.power_loss - 4.0 * ONE_PLUG_LOSS).abs() < 1e-12 && both.roughness == 0.0);
}

#[test]
fn exhaust_temperatures_follow_the_plugs() {
    let f = Faults {
        dead_magneto: 0,
        fouled_plug: 2,
    };
    let mut t = Temperatures::default();
    for _ in 0..200 {
        t.step(key::LEFT, &f, true, 0.1);
    }
    // Cylinder 2 cold within seconds, its head cooling over minutes.
    assert!(t.egt_f[1] < 0.99 * DEAD_EGT_F);
    assert!(t.cht_f[1] < 0.1 * DEAD_CHT_F && t.cht_f[1] > 0.2 * DEAD_CHT_F);
    // The others run on one plug: hotter.
    assert!(t.egt_f[0] > 0.99 * ONE_PLUG_EGT_F && t.cht_f[0] == 0.0);
    for _ in 0..400 {
        t.step(key::BOTH, &f, true, 0.1);
    }
    // Back on BOTH: cylinder 2 runs on its right plug, the rest are normal.
    assert!(t.egt_f[1] > 0.99 * ONE_PLUG_EGT_F && t.egt_f[0].abs() < 0.1);
    let before = t;
    t.step(key::BOTH, &f, true, 1.5);
    assert_eq!(t, before);
}
