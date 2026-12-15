use super::{EngineTransients, StartSample, WarmIntake};

#[track_caller]
fn near(a: f64, b: f64) {
    assert!((a - b).abs() < 1e-8, "{a} vs {b}");
}

fn start_sample(
    cranking: bool,
    running: bool,
    mixture: f64,
    lever: f64,
    oil_f: f64,
    fuel_psi: f64,
    gph: f64,
) -> StartSample {
    StartSample {
        cranking,
        running,
        mixture,
        lever,
        oil_f,
        fuel_psi,
        gph,
        held: None,
    }
}

#[test]
fn repeated_starts() {
    let mut t = EngineTransients::default();
    let advance = |t: &mut EngineTransients, s: StartSample, frames: i32| {
        for _ in 0..frames {
            t.advance(&s, 1.0 / 60.0);
        }
    };
    // Exercise a failed attempt, a drying crank in cutoff and a restart
    // with the starter still engaged on the first running sample.
    advance(
        &mut t,
        start_sample(false, false, 1.0, 0.1, 60.0, 23.0, 0.64),
        60 * 8,
    );
    near(t.prime_s, 4.0);
    advance(
        &mut t,
        start_sample(true, false, 0.0, 1.0, 60.0, 23.0, 0.0),
        599,
    );
    assert!(t.cooldown_s == 0.0);
    advance(
        &mut t,
        start_sample(true, false, 0.0, 1.0, 60.0, 23.0, 0.0),
        1,
    );
    near(t.crank_s, 10.0);
    near(t.cooldown_s, 30.0);
    assert!(t.prime_s < 0.001);
    advance(
        &mut t,
        start_sample(false, false, 0.0, 0.1, 60.0, 0.0, 0.0),
        60 * 30,
    );
    near(t.cooldown_s, 0.0);
    advance(
        &mut t,
        start_sample(true, false, 0.0, 0.1, 60.0, 0.0, 0.0),
        60,
    );
    near(t.crank_s, 1.0);
    advance(
        &mut t,
        start_sample(true, true, 1.0, 0.1, 60.0, 23.0, 2.0),
        1,
    );
    let initial = t.start_roughness;
    assert!(initial > 0.99 && t.prime_s == 0.0);
    advance(
        &mut t,
        start_sample(true, true, 1.0, 0.1, 60.0, 23.0, 2.0),
        6,
    );
    advance(
        &mut t,
        start_sample(false, true, 1.0, 0.1, 60.0, 23.0, 2.0),
        174,
    );
    near(t.start_roughness, initial * (-1.0f64).exp());
    advance(
        &mut t,
        start_sample(false, false, 0.0, 0.1, 150.0, 0.0, 0.0),
        1,
    );
    assert!(t.start_roughness == 0.0);
    advance(
        &mut t,
        start_sample(true, false, 0.0, 0.1, 150.0, 0.0, 0.0),
        30,
    );
    advance(
        &mut t,
        start_sample(false, true, 1.0, 0.1, 150.0, 23.0, 2.0),
        1,
    );
    near(t.crank_s, 0.5);
    assert!(t.start_roughness == 0.0);
}

#[test]
fn warm_shutdown() {
    let mut w = WarmIntake::default();
    assert!(w.step(false, true, true, 120.0, 0.0, 23.0, 0.0, 0.0, 0.05) == 0.0);
    for _ in 0..600 {
        w.step(true, false, true, 118.0, 2.0, 23.0, 1.0, 0.0, 0.02);
    }
    for _ in 0..500 {
        w.step(false, false, true, 118.0, 0.0, 0.0, 0.0, 0.0, 0.02);
    }
    let copy = w;
    let first = w.step(false, true, true, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02);
    assert!(first > 0.23 && first < 0.25);
    assert!(w.step(false, true, true, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02) == 0.0);
    w.step(false, false, true, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02);
    assert!(w.step(false, true, true, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02) == 0.0);
    w = copy;
    assert!(w.step(false, true, true, 118.0, 0.0, 23.0, 0.0, 0.1, 0.02) == 0.0);
    w = copy;
    assert!(w.step(false, true, true, 118.0, 0.0, 0.0, 0.0, 0.0, 0.02) == 0.0);
    w = copy;
    assert!(w.step(false, true, true, 118.0, 0.0, 23.0, 1.0, 0.0, 0.02) == 0.0);
    w = copy;
    assert!(w.step(false, true, false, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02) == 0.0);
    w = copy;
    assert!(w.step(false, true, true, 59.0, 0.0, 23.0, 0.0, 0.0, 0.02) == 0.0);
    w = copy;
    for _ in 0..1200 {
        w.step(false, false, true, 118.0, 0.0, 23.0, 0.0, 0.0, 1.0);
    }
    assert!(w.step(false, true, true, 118.0, 0.0, 23.0, 0.0, 0.0, 0.02) == 0.0);
}

#[test]
fn a_held_start_hands_its_charge_to_the_next_crank() {
    let mut t = EngineTransients {
        prime_s: 12.0,
        ..Default::default()
    };
    t.advance(&start_sample(true, false, 0.0, 0.1, 60.0, 0.0, 0.0), 0.02);
    let mut firing = start_sample(true, true, 1.0, 0.1, 60.0, 23.0, 0.2);
    firing.held = Some(11.8);
    t.advance(&firing, 0.02);
    assert!(t.prime_s == 11.8 && t.start_roughness == 0.0 && t.pending);
    // Stopped: it dries slowly, and goes once the engine really runs.
    t.advance(&start_sample(false, false, 0.0, 0.1, 60.0, 0.0, 0.0), 0.02);
    assert!(t.prime_s > 11.7);
    t.advance(&start_sample(true, true, 1.0, 0.1, 60.0, 23.0, 2.0), 0.02);
    assert_eq!(t.prime_s, 0.0);
}
