use super::{EngineTransients, StartSample, WarmIntake, governor_demand, governor_rate};

#[test]
fn governor_leads_acceleration_but_does_not_differentiate_the_lever() {
    near(governor_demand(2500., 2700., 0.), -5.);
    near(governor_demand(2700., 2700., 0.), 0.);
    near(governor_demand(2520., 2500., 100.), 0.8);
    near(governor_demand(2620., 2600., 100.), 1.5);
    near(governor_demand(2720., 2700., 100.), 2.2);
    assert!(governor_demand(2650., 2700., 600.) > 0.);
    assert!(governor_demand(2720., 2700., -200.) < 0.);
}

#[test]
fn rapid_acceleration_does_not_bypass_oil_or_faults() {
    let demand = governor_demand(2900., 2700., 3000.);
    near(governor_rate(demand, 0., false, false), 30.);
    near(governor_rate(demand, 1., false, false), -12.);
    near(governor_rate(demand, 0., true, false), -12.);
    near(governor_rate(demand, 0., false, true), 12.);
    near(governor_rate(demand, 0., true, true), 0.);
}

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
fn weak_firing_at_starter_release_counts_as_an_attempt() {
    for hz in [20, 60, 144] {
        for held in [None, Some(8.5)] {
            let dt = 1. / f64::from(hz);
            let mut t = EngineTransients::default();
            let mut sample = start_sample(true, false, 0., 0.05, 155., 20., 0.);
            t.advance(&sample, dt);
            sample.running = true;
            sample.held = held;
            for _ in 0..(hz * 2) {
                t.advance(&sample, dt);
            }
            sample.cranking = false;
            t.advance(&sample, dt);
            near(t.cooldown_s, if held.is_some() { 30. - dt } else { 0. });
            if let Some(charge) = held {
                near(t.prime_s, charge);
                sample.running = false;
                sample.held = None;
                for _ in 1..(hz * 30) {
                    t.advance(&sample, dt);
                }
                near(t.cooldown_s, 0.);
            }
        }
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
fn warm_intake_long_park_is_finite_and_only_spent_once() {
    fn residual(seconds: usize, hz: usize) -> f64 {
        let dt = 1. / hz as f64;
        let mut w = WarmIntake::default();
        for _ in 0..20 * hz {
            w.step(true, false, true, 146., 2., 23., 1., 0., dt);
        }
        for _ in 0..seconds * hz {
            let prev = w.film;
            assert_eq!(w.step(false, false, true, 132., 0., 0., 0., 0., dt), 0.);
            assert!((0.0..=prev).contains(&w.film));
        }
        let crank = |w: &mut WarmIntake| w.step(false, true, true, 132., 0., 23., 0., 0., dt);
        let transfer = crank(&mut w);
        assert_eq!(w.film, 0.);
        assert_eq!(crank(&mut w), 0.);
        w.step(false, false, true, 132., 0., 0., 0., 0., dt);
        assert_eq!(crank(&mut w), 0.);
        transfer
    }

    // With this installation 0.079 fired and 0.035 ran dry before
    // the catch. These bounds exercise the simulator, not fuel mass.
    let mut previous = 0.25;
    for (t, lo, hi) in [
        (10, 0.23, 0.25),
        (60, 0.18, 0.20),
        (270, 0.13, 0.17),
        (465, 0.10, 0.14),
        (640, 0.08, 0.11),
        (720, 0.079, 0.1),
    ] {
        let charge = residual(t, 50);
        assert!((lo..hi).contains(&charge), "{t} s, {charge}");
        assert!(charge < previous);
        for hz in [1, 10, 24, 60] {
            assert!((residual(t, hz) - charge).abs() < 0.002);
        }
        previous = charge;
    }
    assert_eq!(residual(1200, 1), 0.);
    assert_eq!(residual(1200, 50), 0.);
}

#[test]
fn warm_intake_cannot_save_a_reserve_across_an_already_firing_crank() {
    let mut w = WarmIntake {
        film: 0.21,
        delivered: 0.17,
        ..WarmIntake::default()
    };
    // Native firing and starter engagement can arrive on the same
    // sample. The plugin must neither inject nor retain the old film.
    assert_eq!(w.step(true, true, true, 140., 1., 23., 0., 0.08, 0.1), 0.);
    assert_eq!(w.film, 0.);
    assert_eq!(w.delivered, 0.);
    w.step(false, false, true, 140., 0., 0., 0., 0., 0.1);
    assert_eq!(w.step(false, true, true, 140., 0., 23., 0., 0., 0.1), 0.);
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
