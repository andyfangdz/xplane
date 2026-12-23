use super::*;

#[derive(Clone, Copy)]
struct Crank {
    prime_s: f64,
    oil_f: f64,
    running: bool,
    mixture: f64,
    lever: f64,
    gph: f64,
}

const COLD: Crank = Crank {
    prime_s: 0.0,
    oil_f: 45.0,
    running: false,
    mixture: 0.0,
    lever: 0.1,
    gph: 0.0,
};

/// Crank for `seconds`; returns the lowest factor the gate allowed.
fn crank(gate: &mut StartGate, c: Crank, seconds: f64) -> f64 {
    let mut low: f64 = 1.0;
    let mut t = 0.0;
    while t < seconds - 1e-9 {
        let f = gate.step(
            &GateSample {
                running: c.running,
                cranking: true,
                rpm: 180.0,
                prime_s: c.prime_s,
                oil_f: c.oil_f,
                mixture: c.mixture,
                lever: c.lever,
                gph: c.gph,
            },
            0.05,
        );
        low = low.min(f);
        t += 0.05;
    }
    low
}

#[test]
fn the_prime_window_follows_engine_temperature() {
    assert_eq!((least_prime(150.0), most_prime(150.0)), (0.0, 3.0));
    assert_eq!((least_prime(50.0), most_prime(50.0)), (2.0, 6.0));
    assert_eq!((least_prime(20.0), most_prime(20.0)), (2.0, 10.0));
    // POH cold start: 3 to 5 seconds of prime fires at 50 F.
    for prime in [3.0, 4.0, 5.0] {
        assert_eq!(quality(prime, 50.0), (1.0, false, false), "{prime}");
    }
    // One second is short, nine is flooded.
    let (q, short, flooded) = quality(1.0, 50.0);
    assert!(q == 0.0 && short && !flooded);
    let (q, short, flooded) = quality(9.0, 50.0);
    assert!(q == 0.0 && !short && flooded);
    // A hot engine needs none and floods on a cold-start prime.
    assert_eq!(quality(0.0, 180.0).0, 1.0);
    assert!(quality(4.5, 180.0).2);
}

#[test]
fn an_unreadable_first_sample_leaves_full_power() {
    let bad = GateSample {
        running: true,
        cranking: false,
        rpm: f64::NAN,
        prime_s: 0.0,
        oil_f: 180.0,
        mixture: 1.0,
        lever: 0.5,
        gph: 10.0,
    };
    assert_eq!(StartGate::default().step(&bad, 0.02), 1.0);
}

#[test]
fn an_under_primed_cold_engine_is_held_and_a_primed_one_catches() {
    let mut gate = StartGate::default();
    // One second of prime; the simulator fires as the mixture comes in.
    crank(
        &mut gate,
        Crank {
            prime_s: 1.0,
            ..COLD
        },
        0.5,
    );
    let fired = Crank {
        prime_s: 0.0,
        running: true,
        mixture: 1.0,
        gph: 0.6,
        ..COLD
    };
    let held = crank(&mut gate, fired, 0.5);
    assert!(!gate.caught && held < NO_FIRE + 0.01 && gate.short);
    // Released: the engine stops and the gate lets go.
    gate.step(
        &GateSample {
            running: false,
            cranking: false,
            rpm: 0.0,
            prime_s: 1.0,
            oil_f: 45.0,
            mixture: 1.0,
            lever: 0.1,
            gph: 0.0,
        },
        0.05,
    );
    assert!(!gate.caught && gate.factor == 1.0);
    // Primed four seconds: it catches at once.
    crank(
        &mut gate,
        Crank {
            prime_s: 4.0,
            ..COLD
        },
        0.5,
    );
    assert_eq!(crank(&mut gate, fired, 0.1), 1.0);
    assert!(gate.caught);
}

#[test]
fn a_flooded_engine_fires_weakly_until_cleared() {
    let warm = Crank {
        oil_f: 120.0,
        ..COLD
    };
    let mut gate = StartGate::default();
    crank(
        &mut gate,
        Crank {
            prime_s: 9.0,
            ..warm
        },
        0.2,
    );
    // Rich: weak, intermittent firing that never runs, and it stays wet.
    let rich = Crank {
        running: true,
        mixture: 1.0,
        gph: 1.0,
        ..warm
    };
    let mut high: f64 = 0.0;
    for _ in 0..40 {
        crank(&mut gate, rich, 0.05);
        high = high.max(gate.factor);
    }
    assert!(gate.flooded && !gate.caught);
    assert!(high > NO_FIRE + 0.01 && high <= WEAK_FIRE, "{high}");
    // POH clearing: mixture cutoff, power lever half open, crank. The
    // engine dries until it catches.
    let clearing = Crank {
        running: true,
        mixture: 0.0,
        lever: 0.5,
        ..warm
    };
    let mut t = 0.0;
    while !gate.caught && t < 30.0 {
        crank(&mut gate, clearing, 0.05);
        t += 0.05;
    }
    assert!(gate.caught && t > 1.5 && t < 15.0, "{t}");
}

#[test]
fn a_cleared_charge_lets_the_stopped_engine_fire_once() {
    let mut gate = StartGate::default();
    let mut s = GateSample {
        running: false,
        cranking: true,
        rpm: 180.0,
        prime_s: 12.0,
        oil_f: 60.0,
        mixture: 0.0,
        lever: 0.5,
        gph: 0.0,
    };
    gate.step(&s, 0.05);
    assert!(gate.wet_reserve && gate.clearing_charge(&s).is_none());
    let mut dry = gate;
    dry.step(&GateSample { prime_s: 0.5, ..s }, 0.05);
    assert!(!dry.wet_reserve);
    s.prime_s = 4.;
    gate.step(&s, 0.05);
    for invalid in [
        GateSample { mixture: 1., ..s },
        GateSample {
            cranking: false,
            ..s
        },
        GateSample { rpm: 600., ..s },
        GateSample { running: true, ..s },
    ] {
        assert_eq!(gate.clearing_charge(&invalid), None);
    }
    let mut caught = StartGate {
        caught: true,
        ..gate
    };
    assert!(caught.clearing_charge(&s).is_none());
    assert_eq!(gate.clearing_charge(&s), Some(super::PORT_FUEL));
    gate.step(&s, 0.05);
    assert_eq!(gate.clearing_charge(&s), None);
    assert_eq!(dry.clearing_charge(&s), None);
}

#[test]
fn residual_richness_cannot_refill_a_cleared_port() {
    for oil_f in [45., 83., 168.] {
        let mut gate = StartGate::default();
        let mut s = GateSample {
            running: false,
            cranking: true,
            rpm: 160.,
            prime_s: most_prime(oil_f) + 2.,
            oil_f,
            mixture: 0.,
            lever: 0.05,
            gph: 0.,
        };
        gate.step(&s, 1. / 60.);
        assert!(gate.wet_reserve && gate.clearing_charge(&s).is_none());
        // Still slightly rich, but now above the firing threshold.
        // Several consecutive frames can be inside this range.
        s.prime_s = most_prime(oil_f) + 0.09;
        gate.step(&s, 1. / 60.);
        assert!(gate.flooded && gate.quality > 0.95);
        assert!(gate.clearing_charge(&s).is_some());
        let mut never_flooded = StartGate::default();
        for _ in 0..9 {
            s.prime_s -= 0.006;
            gate.step(&s, 1. / 60.);
            assert_eq!(gate.clearing_charge(&s), None);
            never_flooded.step(&s, 1. / 60.);
            assert_eq!(never_flooded.clearing_charge(&s), None);
        }
    }
}

#[test]
fn zero_prime_quality_never_creates_hot_fuel() {
    let mut gate = StartGate::default();
    let mut s = GateSample {
        running: false,
        cranking: true,
        rpm: 130.,
        prime_s: 0.,
        oil_f: 165.,
        mixture: 0.,
        lever: 0.05,
        gph: 0.,
    };
    for _ in 0..180 {
        gate.step(&s, 1. / 60.);
        assert_eq!(gate.quality, 1.);
        assert_eq!(gate.clearing_charge(&s), None);
    }
    s.prime_s = 8.;
    gate.step(&s, 0.05);
    assert!(gate.wet_reserve);
    s.prime_s = 2.5;
    gate.step(&s, 0.05);
    let cleared = gate.clearing_charge(&s).unwrap();
    assert!(cleared > 0. && cleared < super::PORT_FUEL);
    gate.step(&s, 0.05);
    assert_eq!(gate.clearing_charge(&s), None);
}

#[test]
fn an_engine_found_running_is_never_gated() {
    let mut gate = StartGate::default();
    let mut s = GateSample {
        running: true,
        cranking: false,
        rpm: 2500.0,
        prime_s: 0.0,
        oil_f: 30.0,
        mixture: 1.0,
        lever: 1.0,
        gph: 15.0,
    };
    assert!(gate.step(&s, 0.05) == 1.0 && gate.caught);
    let before = gate;
    s.rpm = f64::NAN;
    gate.step(&s, 0.05);
    assert_eq!(gate, before);
}

#[test]
fn weak_firing_dies_without_the_starter_and_keeps_its_charge() {
    let mut gate = StartGate::default();
    let flooded = Crank {
        prime_s: 12.0,
        ..COLD
    };
    crank(&mut gate, flooded, 0.2);
    let mut s = GateSample {
        running: true,
        cranking: true,
        rpm: 250.0,
        prime_s: 0.0,
        oil_f: 45.0,
        mixture: 1.0,
        lever: 0.1,
        gph: 0.2,
    };
    gate.step(&s, 0.05);
    assert!(gate.held(true).is_some_and(|c| c >= 12.0) && !gate.dies(&s));
    s.cranking = false;
    assert_eq!(gate.step(&s, 0.05), NO_FIRE);
    assert!(gate.dies(&s));
    // Stopped, or caught: nothing is held.
    assert_eq!(gate.held(false), None);
    gate.open();
    assert!(gate.held(true).is_none() && !gate.dies(&s));
}

#[test]
fn a_caught_engine_forgets_the_charge_it_started_on() {
    let mut gate = StartGate::default();
    // Marginally wet: fires, catches, and the flood does not linger.
    let wet = Crank {
        prime_s: 6.05,
        ..COLD
    };
    crank(&mut gate, wet, 0.2);
    assert!(gate.flooded && gate.quality >= 0.95);
    let mut s = GateSample {
        running: true,
        cranking: true,
        rpm: 400.0,
        prime_s: 0.0,
        oil_f: 45.0,
        mixture: 1.0,
        lever: 0.1,
        gph: 1.0,
    };
    for _ in 0..40 {
        assert_eq!(gate.step(&s, 0.05), 1.0);
        assert!(gate.caught && !gate.flooded && !gate.short);
        assert_eq!((gate.charge_s, gate.quality), (0.0, 1.0));
        s.cranking = false;
    }
    // Shut down: the next start is judged again once the propeller stops.
    s.running = false;
    gate.step(&s, 0.05);
    assert!(gate.caught);
    s.rpm = 0.0;
    gate.step(&s, 0.05);
    assert!(!gate.caught);
}

#[test]
fn a_start_with_the_propeller_windmilling_is_not_gated() {
    let mut gate = StartGate::default();
    let mut s = GateSample {
        running: false,
        cranking: true,
        rpm: 1400.0,
        prime_s: 0.0,
        oil_f: 45.0,
        mixture: 1.0,
        lever: 0.3,
        gph: 4.0,
    };
    gate.step(&s, 0.05);
    s.running = true;
    assert_eq!(gate.step(&s, 0.05), 1.0);
    assert!(gate.caught);
}
