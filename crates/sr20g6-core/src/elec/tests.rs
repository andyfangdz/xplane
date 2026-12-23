// Index loops keep the arrays' fixed order of evaluation and summation.
#![allow(clippy::needless_range_loop)]

// The DC network against POH 11934-005 section 7 and the G6 AMM
// (12137-002) 24-30 test bands.
use super::*;
use Breaker as B;
use Node::*;

fn run(m: &mut Model, inputs: &Inputs, seconds: f64) {
    run_dt(m, inputs, seconds, 0.05);
}

fn run_dt(m: &mut Model, inputs: &Inputs, seconds: f64, dt: f64) {
    let mut t = 0.0;
    while t < seconds - 1e-9 {
        m.step(dt, inputs);
        assert!(m.passes < 60);
        assert_eq!(m.unsolved, 0);
        for x in m.v {
            assert!(x.is_finite() && x > -0.05 && x < 40.0);
        }
        t += dt;
    }
}

fn within(x: f64, low: f64, high: f64) -> bool {
    x >= low && x <= high
}

fn engine(rpm: f64) -> Inputs {
    Inputs {
        bat1: true,
        bat2: true,
        alt1: true,
        alt2: true,
        avionics: true,
        rpm,
        nav: true,
        strobe: true,
        landing: true,
        pitot: true,
        fan: 1.0,
        dimmer: 0.5,
        ..Inputs::default()
    }
}

fn panel_buses(m: &Model) -> i32 {
    (Ess1 as usize..Node::COUNT).filter(|&i| m.live[i]).count() as i32
}

fn bus(node: Node) -> usize {
    node as usize
}

fn cbi(cb: Breaker) -> usize {
    cb as usize
}

/// A 32-bit linear congruential generator, returning 24-bit fractions.
struct Lcg(u32);

impl Lcg {
    fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
        f64::from(self.0 >> 8) / 16777216.0
    }

    fn flip(&mut self, b: &mut bool, chance: f64, on: f64) {
        if self.next() < chance {
            *b = self.next() < on;
        }
    }
}

/// One random step of the sweep: the same draws, in the same order.
fn random_step(rng: &mut Lcg, m: &mut Model, inputs: &mut Inputs) {
    rng.flip(&mut inputs.bat1, 0.05, 0.8);
    rng.flip(&mut inputs.bat2, 0.05, 0.8);
    rng.flip(&mut inputs.alt1, 0.05, 0.8);
    rng.flip(&mut inputs.alt2, 0.05, 0.8);
    rng.flip(&mut inputs.avionics, 0.05, 0.7);
    rng.flip(&mut inputs.external, 0.02, 0.2);
    rng.flip(&mut inputs.start, 0.02, 0.15);
    rng.flip(&mut inputs.nav, 0.05, 0.5);
    rng.flip(&mut inputs.strobe, 0.05, 0.5);
    rng.flip(&mut inputs.landing, 0.05, 0.5);
    rng.flip(&mut inputs.pitot, 0.05, 0.5);
    rng.flip(&mut inputs.pump, 0.05, 0.5);
    rng.flip(&mut inputs.cooling, 0.03, 0.3);
    rng.flip(&mut inputs.flaps_moving, 0.05, 0.2);
    rng.flip(&mut inputs.servos, 0.05, 0.5);
    rng.flip(&mut inputs.accessory, 0.02, 0.5);
    rng.flip(&mut inputs.diode_short, 0.005, 0.3);
    for i in 0..2 {
        rng.flip(&mut inputs.alt_failed[i], 0.005, 0.3);
        rng.flip(&mut inputs.bat_failed[i], 0.005, 0.3);
    }
    for gone in &mut inputs.group_failed {
        rng.flip(gone, 0.004, 0.3);
    }
    for r in &mut inputs.regulator {
        if rng.next() < 0.004 {
            *r = (3.0 * rng.next()) as i32;
        }
    }
    if rng.next() < 0.05 {
        inputs.fan = 3.0 * rng.next();
    }
    // Jumps, slow drifts and long dwells near the two cut-in speeds.
    let pick = rng.next();
    if pick < 0.03 {
        inputs.rpm = 2700.0 * rng.next();
    } else if pick < 0.06 {
        inputs.rpm = 420.0 + 320.0 * rng.next();
    } else {
        inputs.rpm = crate::num::clamp(inputs.rpm + 60.0 * (rng.next() - 0.5), 0.0, 2700.0);
    }
    if rng.next() < 0.01 {
        let cb = (Breaker::COUNT as f64 * rng.next()) as usize;
        m.pulled[cb] = !m.pulled[cb];
    }
    if rng.next() < 0.003 {
        let cb = (Breaker::COUNT as f64 * rng.next()) as usize;
        m.shorted[cb] = !m.shorted[cb];
    }
    if rng.next() < 0.004 {
        m.repair();
    }
    if rng.next() < 0.004 {
        // The value is drawn before the battery.
        let soc = rng.next();
        let which = usize::from(rng.next() < 0.5);
        m.battery[which].soc = soc;
    }
    const STEPS: [f64; 4] = [0.005, 0.02, 0.05, 0.25];
    let dt = STEPS[(4.0 * rng.next()) as usize];
    m.step(dt, inputs);
}

#[test]
fn panel() {
    // Figure 7-11: 47 breakers on ten buses.
    let mut count = [0; Node::COUNT];
    for i in 0..Breaker::COUNT {
        count[BREAKERS[i].bus as usize] += 1;
        assert!(BREAKERS[i].rating >= 2.0 && BREAKERS[i].rating <= 20.0);
        for j in 0..i {
            assert_ne!(BREAKERS[i].key, BREAKERS[j].key);
            assert!(BREAKERS[i].column != BREAKERS[j].column || BREAKERS[i].row != BREAKERS[j].row);
        }
    }
    assert!(
        count[bus(Conv)] == 1
            && count[bus(Ac1)] == 2
            && count[bus(Ac2)] == 2
            && count[bus(Noness)] == 6
            && count[bus(Main3)] == 4
    );
    assert!(
        count[bus(Main2)] == 6
            && count[bus(Ess2)] == 5
            && count[bus(Ess1)] == 7
            && count[bus(Main1)] == 9
            && count[bus(Avx)] == 5
    );
    assert!(
        group_of(Main3) == Some(0)
            && group_of(Avx) == Some(1)
            && group_of(Ess2) == Some(2)
            && group_of(Conv).is_none()
    );
    // Ratings the AMM states and the POH figure does not show clearly.
    assert!(
        BREAKERS[cbi(B::Landing)].rating == 15.0
            && BREAKERS[cbi(B::Fan1)].rating == 3.0
            && BREAKERS[cbi(B::FuelQty)].rating == 3.0
    );
    assert!(
        BREAKERS[cbi(B::Fan2)].rating == 5.0
            && BREAKERS[cbi(B::EssPower)].rating == 20.0
            && BREAKERS[cbi(B::Bat2)].rating == 20.0
    );
    // AMM figure 24-30-1: sixteen fuses, ALT 2 at 60 A, the tie at 80 A.
    const _: () = assert!(Fuse::COUNT == 16);
    assert!(
        FUSE_RATING[Fuse::Alt1 as usize] == 100.0
            && FUSE_RATING[Fuse::Alt2 as usize] == 60.0
            && FUSE_RATING[Fuse::Bat1 as usize] == 125.0
    );
    assert!(
        FUSE_RATING[Fuse::Tie as usize] == 80.0
            && FUSE_RATING[Fuse::EssBat as usize] == 50.0
            && FUSE_RATING[Fuse::Main3 as usize] == 30.0
            && FUSE_RATING[Fuse::Conv as usize] == 5.0
    );
}

#[test]
fn batteries() {
    // 7-50: BAT 2 alone energizes only the two essential buses. Preflight
    // (4-6) expects 23 to 25 V there with the PFD running.
    let mut m = Model::new();
    let mut inputs = Inputs {
        bat2: true,
        ..Inputs::default()
    };
    run(&mut m, &inputs, 5.0);
    assert!(m.live[bus(Ess1)] && m.live[bus(Ess2)] && panel_buses(&m) == 3 && m.live[bus(Conv)]);
    assert!(!m.live[bus(Mdb1)] && !m.live[bus(Mdb2)] && m.pfd && m.standby && !m.mfd);
    assert!(
        within(m.v[bus(Ess2)], 23.0, 25.0)
            && within(-m.battery[1].amps, 2.0, 5.0)
            && m.battery[0].amps > -0.1
    );
    assert!(!m.group_live(0) && !m.group_live(1) && m.group_live(2));
    // POH 3-13, Cabin Fire In Flight: about 30 minutes on the PFD.
    assert!(within(m.battery[1].minutes(), 30.0, 32.0));
    let mut minutes = 5.0 / 60.0;
    while m.pfd && minutes < 150.0 {
        run_dt(&mut m, &inputs, 30.0, 0.5);
        minutes += 0.5;
    }
    assert!(within(minutes, 30.0, 31.0));

    // BAT 1 reaches every panel bus. MDB 2 and the essential bus sit one
    // diode below MDB 1. The avionics bus waits for its switch.
    let mut b = Model::new();
    inputs = Inputs {
        bat1: true,
        ..Inputs::default()
    };
    run(&mut b, &inputs, 5.0);
    assert!(panel_buses(&b) == 9 && !b.live[bus(Avx)] && b.pfd && b.mfd);
    assert!(
        within(b.v[bus(Mdb1)], 22.0, 26.0) && within(b.v[bus(Mdb1)] - b.v[bus(Mdb2)], 0.6, 0.9)
    );
    assert!(within(b.v[bus(Mdb1)] - b.v[bus(Ess2)], 0.6, 0.9) && b.battery[1].amps == 0.0);
    inputs.avionics = true;
    run(&mut b, &inputs, 5.0);
    assert!(b.live[bus(Avx)] && b.amps[cbi(B::Avionics)] > 1.0);
    // AMM 24-30 volt and amp meter test: BAT 1 and AVIONICS on. BAT 1
    // shows 0 to 10 A, each bus 26 +/- 2 V, and more with large loads on.
    // Nominal, headliner OFF. The brighter AUTO case is separate below.
    // Keep an explicit check on the reference band as well as the build fit.
    assert!(within(-b.battery[0].amps, 0.0, 10.0));
    assert!(
        within(-b.battery[0].amps, 9.55, 9.75)
            && b.alternator[0].amps == 0.0
            && b.alternator[1].amps == 0.0
    );
    assert!(
        within(b.v[bus(Mdb1)], 24.0, 28.0)
            && within(b.v[bus(Mdb2)], 24.0, 28.0)
            && within(b.v[bus(Ess2)], 24.0, 28.0)
    );
    let quiet = b.battery[0].amps;
    // Repeat with the optional Spectra halos at full daytime brightness.
    // The ground lights and other convenience lamps are off with doors shut.
    let mut daylight = b.clone();
    let mut auto = inputs;
    auto.halo = 1.;
    run(&mut daylight, &auto, 2.);
    let amps = -daylight.battery[0].amps;
    assert!(
        within(amps, 0., 10.) && amps > -quiet + 0.3,
        "{amps} A vs {}",
        -quiet
    );
    inputs.landing = true;
    inputs.nav = true;
    inputs.pitot = true;
    run(&mut b, &inputs, 2.0);
    assert!(b.battery[0].amps < quiet - 8.0);
    inputs.landing = false;
    inputs.nav = false;
    inputs.pitot = false;
    run(&mut b, &inputs, 2.0);
    b.pulled[cbi(B::Avionics)] = true;
    run(&mut b, &inputs, 1.0);
    assert!(!b.live[bus(Avx)] && !b.fed[cbi(B::Xpndr)]);
    b.pulled[cbi(B::Avionics)] = false;
    inputs.bat2 = true;
    run(&mut b, &inputs, 5.0);
    // Both batteries: BAT 2 holds the essential buses above the diode feed.
    assert!(
        b.battery[0].amps < -4.0 && b.battery[1].amps < -2.0 && b.v[bus(Ess1)] > b.v[bus(Mdb2)]
    );
    // A dead BAT 1 switch leaves only CONV on the battery.
    inputs.bat1 = false;
    inputs.bat2 = false;
    run(&mut b, &inputs, 1.0);
    assert!(panel_buses(&b) == 1 && b.live[bus(Conv)]);
}

#[test]
fn essential_rate_curve_and_nameplate() {
    let pair = Battery::essential_pair();
    assert_eq!((pair.amp_hours, pair.rate_amps), (7., 0.35));
    for (amps, expected) in [(0.35, 7.), (1.2, 6.), (3., 4.8), (4.2, 4.2)] {
        assert!((pair.amp_hours * amps / pair.drain(amps) - expected).abs() < 1e-6);
    }
    let mut previous = 0.;
    for i in 1..500 {
        let drain = pair.drain(i as f64 * 0.05);
        assert!(drain > previous);
        previous = drain;
    }
}

#[test]
fn nearby_bus_voltages_do_not_toggle_display_feeds() {
    for oat_c in [-20., 15.] {
        let mut m = Model::new();
        let v = Inputs {
            bat1: true,
            avionics: true,
            oat_c,
            ..Inputs::default()
        };
        run(&mut m, &v, 5.);
        for (a, b) in [(B::PfdA, B::PfdB), (B::StbyA, B::StbyB), (B::MfdA, B::MfdB)] {
            let (used, spare) = if m.amps[a.index()] > 0.1 {
                (a, b)
            } else {
                (b, a)
            };
            for _ in 0..200 {
                m.step(0.01, &v);
                assert!(m.amps[used.index()] > 0.1 && m.amps[spare.index()] == 0.);
            }
            m.pulled[used.index()] = true;
            m.step(0.01, &v);
            assert!(m.amps[spare.index()] > 0.1 && m.amps[used.index()] == 0.);
            m.pulled[used.index()] = false;
            run(&mut m, &v, 1.);
        }
    }
}

#[test]
fn avionics_watts_follow_the_selected_feed_and_transmitter() {
    let mut m = Model::new();
    let mut v = Inputs {
        bat1: true,
        avionics: true,
        ..Inputs::default()
    };
    let watts = |m: &Model, cb: B| m.amps[cb.index()] * m.v[BREAKERS[cb.index()].bus as usize];
    run(&mut m, &v, 5.);
    for (cb, nominal) in [
        (B::Gia1, 27.5),
        (B::Gia2, 27.5),
        (B::Adahrs1, 10.45),
        (B::Adahrs2, 10.45),
        (B::Audio, 11.2),
        (B::Xpndr, 10.08),
        (B::Evs, 0.),
    ] {
        assert!((watts(&m, cb) - nominal).abs() < 0.03);
    }
    assert!((watts(&m, B::StbyA) + watts(&m, B::StbyB) - 6.).abs() < 0.03);
    for (oat, nominal) in [(-15., 28.56), (-14.9, 21.84), (15., 21.84)] {
        v.oat_c = oat;
        run(&mut m, &v, 3.);
        for (a, b) in [(B::PfdA, B::PfdB), (B::MfdA, B::MfdB)] {
            assert!((watts(&m, a) + watts(&m, b) - nominal).abs() < 0.03);
        }
    }
    for i in 0..2 {
        v.com_tx[i] = true;
        run(&mut m, &v, 3.);
        let active = [B::Com1, B::Com2][i];
        let idle = [B::Com2, B::Com1][i];
        assert!((watts(&m, active) - 118.25).abs() < 0.1);
        assert!((watts(&m, idle) - 8.25).abs() < 0.03);
        assert!(m.tripped.iter().all(|v| !v) && m.unsolved == 0);
        m.pulled[active.index()] = true;
        run(&mut m, &v, 1.);
        assert_eq!(watts(&m, active), 0.);
        m.pulled[active.index()] = false;
        v.com_tx[i] = false;
    }
    v.bat1 = false;
    v.bat2 = true;
    run(&mut m, &v, 2.);
    let receive = m.battery[1].minutes();
    v.com_tx = [true; 2];
    run(&mut m, &v, 2.);
    assert_eq!(watts(&m, B::Com2), 0.);
    assert!(within(m.battery[1].minutes(), 1., receive / 2.));
    v.com_tx = [false; 2];
    run(&mut m, &v, 2.);
    assert!(within(m.battery[1].minutes(), receive - 1., receive));
}

#[test]
fn endurance_follows_the_circuit_not_a_clock() {
    fn deplete(dt: f64, cold: bool, shed: bool) -> (f64, f64) {
        let mut m = Model::new();
        let inputs = Inputs {
            bat2: true,
            oat_c: if cold { -20. } else { 15. },
            ..Inputs::default()
        };
        m.pulled[B::Gia1.index()] = shed;
        m.pulled[B::Com1.index()] = shed;
        run_dt(&mut m, &inputs, 1., dt);
        let initial = m.battery[1].minutes();
        let mut seconds = 1.;
        while m.pfd && seconds < 5400. {
            let before = m.battery[1].soc;
            assert!(m.battery[1].volts > if cold { 17. } else { 18.5 });
            m.step(dt, &inputs);
            assert!(m.battery[1].soc <= before && m.unsolved == 0);
            seconds += dt;
        }
        assert!(!m.pfd && !m.relay_bat2 && m.battery[1].minutes() < 0.);
        assert_eq!(m.battery[1].soc, 0.);
        assert!(m.tripped.iter().all(|&v| !v) && m.blown.iter().all(|&v| !v));
        (initial, seconds / 60.)
    }
    let normal = deplete(0.05, false, false);
    let coarse = deplete(0.5, false, false);
    let cold = deplete(0.1, true, false);
    let shed = deplete(0.1, false, true);
    println!("initial estimate and actual minutes: {normal:?} {coarse:?} {cold:?} {shed:?}");
    assert!(within(normal.1, 30., 31.) && (coarse.1 - normal.1).abs() < 0.05);
    assert!(within(cold.1, 27., 28.) && within(shed.1, 61., 62.));
    for (estimate, actual) in [normal, coarse, cold, shed] {
        assert!((estimate - actual).abs() < 2.);
    }
}

#[test]
fn empty_pair_keeps_resting_volts_and_only_a_live_bus_can_revive_it() {
    let mut m = Model::new();
    m.battery[1].soc = 0.;
    let pair = &m.battery[1];
    let end = pair.emf() - 4.2 * (pair.resistance() + BAT2_WIRING_OHMS);
    assert!(within(end, 19.18, 19.22));
    let v = Inputs {
        bat2: true,
        ..Inputs::default()
    };
    run(&mut m, &v, 5.);
    assert!(within(m.battery[1].volts, 22.7, 22.9));
    assert!(!m.pfd && !m.relay_bat2);
    m.pulled[B::Bat2.index()] = true;
    run(&mut m, &engine(2300.), 10.);
    assert_eq!(m.battery[1].soc, 0.);
    m.pulled[B::Bat2.index()] = false;
    run(&mut m, &engine(2300.), 20.);
    assert!(m.battery[1].amps > 0. && m.battery[1].soc > 0.);
    run(&mut m, &v, 2.);
    assert!(m.pfd && m.relay_bat2 && m.battery[1].amps < 0.);
}

#[test]
fn switching_and_repair_do_not_refill_bat_2() {
    let mut m = Model::new();
    let inputs = Inputs {
        bat2: true,
        ..Inputs::default()
    };
    run_dt(&mut m, &inputs, 900., 0.25);
    let half = m.battery[1].soc;
    assert!(within(half, 0.48, 0.56) && within(m.battery[1].minutes(), 14., 17.));
    m.repair();
    run_dt(&mut m, &Inputs::default(), 300., 0.25);
    assert_eq!(m.battery[1].soc, half);
    assert_eq!(m.battery[1].minutes(), -1.);
    run(&mut m, &inputs, 2.);
    assert!(m.pfd && m.battery[1].soc < half);
    run(&mut m, &engine(2300.), 60.);
    assert!(m.battery[1].soc > half && m.battery[1].soc < 1.);
    assert_eq!(m.battery[1].minutes(), -1.);
}

#[test]
fn functional_test() {
    // AMM 24-30 functional test at 1700 and 2200 RPM.
    for rpm in [1700.0, 2200.0] {
        let mut m = Model::new();
        let mut inputs = engine(rpm);
        run(&mut m, &inputs, 120.0);
        // Both on.
        assert!(within(m.v[bus(Mdb1)], 27.0, 28.3) && within(m.v[bus(Mdb2)], 28.1, 29.1));
        assert!(
            within(m.v[bus(Mdb2)] - m.v[bus(Ess2)], 0.5, 0.9)
                && m.alternator[0].amps > 2.0
                && m.alternator[1].amps > 2.0
        );
        assert!(m.battery[0].amps >= 0.0 && m.battery[1].amps >= 0.0);
        // ALT 1 on, ALT 2 off: one alternator, 2 to 72 A.
        inputs.alt2 = false;
        run(&mut m, &inputs, 30.0);
        assert!(
            within(m.v[bus(Mdb1)], 27.0, 28.3) && within(m.v[bus(Mdb1)] - m.v[bus(Mdb2)], 0.5, 0.9)
        );
        assert!(
            within(m.v[bus(Mdb1)] - m.v[bus(Ess2)], 0.5, 0.9)
                && within(m.alternator[0].amps, 2.0, 72.0)
                && m.alternator[1].amps == 0.0
        );
        assert!(m.battery[0].amps >= 0.0);
        // ALT 1 off, ALT 2 on: BAT 1 carries MDB 1, 2 to 50 A from ALT 2.
        inputs.alt2 = true;
        inputs.alt1 = false;
        run(&mut m, &inputs, 30.0);
        assert!(
            within(m.v[bus(Mdb1)], 22.0, 26.0)
                && m.battery[0].amps < -2.0
                && within(m.v[bus(Mdb2)], 28.1, 29.1)
        );
        assert!(
            within(m.v[bus(Mdb2)] - m.v[bus(Ess2)], 0.5, 0.9)
                && within(m.alternator[1].amps, 2.0, 50.0)
                && m.alternator[0].amps == 0.0
        );
        // Both off.
        inputs.alt2 = false;
        run(&mut m, &inputs, 30.0);
        assert!(
            within(m.v[bus(Mdb1)], 22.0, 26.0)
                && within(m.v[bus(Mdb1)] - m.v[bus(Mdb2)], 0.5, 0.9)
                && within(m.v[bus(Ess2)], 22.0, 26.0)
        );
    }
    // Figure 7-12 shows +37, +30 and +3 A in cruise. Loads here are
    // estimates, so only the order of magnitude is checked.
    let mut m = Model::new();
    let mut inputs = engine(2500.0);
    inputs.cooling = true;
    inputs.fan = 3.0;
    inputs.pump = true;
    run(&mut m, &inputs, 300.0);
    assert!(within(m.alternator[0].amps, 20.0, 50.0) && within(m.alternator[1].amps, 12.0, 40.0));
    assert!(
        within(m.battery[0].amps, 0.0, 4.0)
            && within(m.v[bus(Mdb1)], 27.3, 27.7)
            && within(m.v[bus(Mdb2)], 28.3, 28.7)
    );
}

#[test]
fn cabin_current_tracks_control_power_and_cooling_interlocks() {
    let mut m = Model::new();
    let mut input = engine(2500.0);
    input.cooling = true;
    input.fan = 3.0;
    run(&mut m, &input, 3.0);
    for breaker in [B::CabinAir, B::CabinFan, B::AcCond, B::AcCompr] {
        m.pulled[cbi(breaker)] = true;
        run(&mut m, &input, 1.0);
        assert_eq!(m.amps[cbi(B::AcCompr)], 0.0);
        assert_eq!(m.amps[cbi(B::AcCond)], 0.0);
        if matches!(breaker, B::CabinFan | B::CabinAir) {
            assert_eq!(m.amps[cbi(B::CabinFan)], 0.0);
        } else {
            assert!(within(m.amps[cbi(B::CabinFan)], 8.0, 11.0));
        }
        m.pulled[cbi(breaker)] = false;
        run(&mut m, &input, 1.0);
        assert!(within(m.amps[cbi(B::AcCompr)], 2.5, 3.5));
        assert!(within(m.amps[cbi(B::AcCond)], 9.0, 12.0));
        assert!(within(m.amps[cbi(B::CabinFan)], 8.0, 11.0));
    }
    input.fan = 0.0;
    run(&mut m, &input, 1.0);
    for breaker in [B::AcCond, B::AcCompr, B::CabinFan] {
        assert_eq!(m.amps[cbi(breaker)], 0.0);
    }
}

#[test]
fn alternator_loss() {
    // 3A-12, 7-47: with ALT 1 lost the diode keeps ALT 2 off MDB 1, so
    // BAT 1 carries MAIN BUS 3 and the A/C buses.
    let mut m = Model::new();
    let mut inputs = engine(2500.0);
    inputs.cooling = true;
    inputs.fan = 3.0;
    run(&mut m, &inputs, 60.0);
    let alt2 = m.alternator[1].amps;
    inputs.alt_failed[0] = true;
    run(&mut m, &inputs, 10.0);
    assert!(m.battery[0].amps < -15.0 && m.live[bus(Main3)] && m.live[bus(Ac1)]);
    assert!((m.alternator[1].amps - alt2).abs() < 1.0 && within(m.v[bus(Ess2)], 27.4, 28.2));
    let draining = m.battery[0].amps;
    // Shed per the checklist.
    inputs.cooling = false;
    inputs.fan = 0.0;
    inputs.landing = false;
    run(&mut m, &inputs, 5.0);
    assert!(m.battery[0].amps > draining + 15.0);
    // 3A-13: an ALT 2 loss shows nothing else. ALT 1 takes every load.
    inputs = engine(2500.0);
    let mut n = Model::new();
    run(&mut n, &inputs, 60.0);
    let total = n.alternator[0].amps + n.alternator[1].amps;
    inputs.alt_failed[1] = true;
    run(&mut n, &inputs, 10.0);
    assert!(n.alternator[1].amps == 0.0 && (n.alternator[0].amps - total).abs() < 4.0);
    assert!(n.battery[0].amps >= 0.0 && n.battery[1].amps >= 0.0 && panel_buses(&n) == 10);
    assert!(within(n.v[bus(Mdb1)] - n.v[bus(Mdb2)], 0.5, 0.9));
    // Below its cut-in speed ALT 2 drops out and MDB 1 feeds MDB 2.
    inputs = engine(560.0);
    let mut idle = Model::new();
    run(&mut idle, &inputs, 10.0);
    assert!(
        idle.alternator[0].online
            && !idle.alternator[1].online
            && idle.v[bus(Mdb2)] < idle.v[bus(Mdb1)]
    );
    inputs.rpm = 640.0;
    run(&mut idle, &inputs, 2.0);
    // Needs more RPM to return.
    assert!(!idle.alternator[1].online);
    inputs.rpm = 1000.0;
    run(&mut idle, &inputs, 2.0);
    assert!(idle.alternator[1].online);
}

#[test]
fn excitation() {
    // 7-50: ALT 1 needs BAT 1 to start. ALT 2 starts from either battery.
    let mut m = Model::new();
    let mut inputs = Inputs {
        alt1: true,
        alt2: true,
        rpm: 1500.0,
        ..Inputs::default()
    };
    run(&mut m, &inputs, 5.0);
    assert!(!m.alternator[0].online && !m.alternator[1].online && panel_buses(&m) == 1);
    inputs.bat2 = true;
    run(&mut m, &inputs, 5.0);
    assert!(
        !m.alternator[0].online
            && m.alternator[1].online
            && m.live[bus(Mdb2)]
            && !m.live[bus(Mdb1)]
    );
    inputs.bat1 = true;
    run(&mut m, &inputs, 5.0);
    assert!(m.alternator[0].online);
    // Once running they supply their own fields.
    inputs.bat1 = false;
    inputs.bat2 = false;
    run(&mut m, &inputs, 5.0);
    assert!(m.alternator[0].online && m.alternator[1].online && panel_buses(&m) == 9);
    // Pulling the field breaker stops the alternator.
    m.pulled[cbi(B::Alt1Field)] = true;
    run(&mut m, &inputs, 1.0);
    assert!(!m.alternator[0].online && !m.live[bus(Mdb1)] && m.live[bus(Mdb2)]);

    // 7-50 caution: running on batteries until the BAT 1 relay opens
    // leaves ALT 1 unable to restart.
    let mut d = Model::new();
    inputs = engine(2500.0);
    run(&mut d, &inputs, 30.0);
    inputs.alt1 = false;
    inputs.alt2 = false;
    let mut minutes = 0.0;
    while d.relay_bat1 && minutes < 120.0 {
        run_dt(&mut d, &inputs, 30.0, 0.5);
        minutes += 0.5;
    }
    assert!(within(minutes, 8.0, 60.0) && !d.live[bus(Mdb1)] && d.live[bus(Ess1)]);
    inputs.alt1 = true;
    inputs.alt2 = true;
    run(&mut d, &inputs, 10.0);
    assert!(!d.alternator[0].online && d.alternator[1].online && !d.live[bus(Mdb1)]);
}

#[test]
fn protection() {
    // AMM 24-30: above 32 V the MCU opens that alternator's breaker.
    let mut m = Model::new();
    let mut inputs = engine(2500.0);
    run(&mut m, &inputs, 30.0);
    inputs.regulator[0] = 1;
    let mut over = 0.0;
    for _ in 0..100 {
        m.step(0.02, &inputs);
        if m.v[bus(Mdb1)] > 32.0 {
            over += 0.02;
        }
    }
    assert!(
        m.tripped[cbi(B::Alt1Field)]
            && !m.alternator[0].online
            && over < 0.4
            && within(m.v[bus(Mdb1)], 22.0, 26.0)
    );
    inputs.regulator[0] = 0;
    m.tripped[cbi(B::Alt1Field)] = false;
    run(&mut m, &inputs, 5.0);
    assert!(m.alternator[0].online && within(m.v[bus(Mdb1)], 27.0, 28.3));
    // With the trip inoperative MDB 2 and the essential bus stay above 32 V.
    inputs.regulator[1] = 2;
    run(&mut m, &inputs, 5.0);
    assert!(
        !m.tripped[cbi(B::Alt2Field)]
            && m.v[bus(Mdb2)] > 32.0
            && m.v[bus(Ess2)] > 32.0
            && m.v[bus(Mdb1)] < 28.3
    );

    // A shorted circuit opens its own breaker and nothing else.
    let mut s = Model::new();
    inputs = engine(2500.0);
    run(&mut s, &inputs, 10.0);
    s.shorted[cbi(B::Pitot)] = true;
    run(&mut s, &inputs, 3.0);
    assert!(
        s.tripped[cbi(B::Pitot)]
            && !s.fed[cbi(B::Pitot)]
            && s.live[bus(Noness)]
            && !s.blown[Fuse::Noness as usize]
    );
    s.tripped[cbi(B::Pitot)] = false;
    run(&mut s, &inputs, 3.0);
    assert!(s.tripped[cbi(B::Pitot)]);
    s.repair();
    run(&mut s, &inputs, 3.0);
    assert!(
        !s.tripped[cbi(B::Pitot)]
            && s.fed[cbi(B::Pitot)]
            && within(s.amps[cbi(B::Pitot)], 4.0, 6.0)
    );
    // Normal loads never open a breaker or a fuse.
    inputs.cooling = true;
    inputs.fan = 3.0;
    inputs.pump = true;
    inputs.flaps_moving = true;
    inputs.servos = true;
    inputs.pitch_trim = true;
    inputs.roll_trim = true;
    inputs.accessory = true;
    inputs.dimmer = 1.0;
    inputs.oat_c = -30.0;
    run_dt(&mut s, &inputs, 600.0, 0.25);
    for tripped in s.tripped {
        assert!(!tripped);
    }
    for blown in s.blown {
        assert!(!blown);
    }
}

#[test]
fn essential() {
    let mut m = Model::new();
    let mut inputs = engine(2500.0);
    run(&mut m, &inputs, 30.0);
    // Either feed runs a display. Both breakers out turns it off.
    m.pulled[cbi(B::PfdB)] = true;
    run(&mut m, &inputs, 1.0);
    assert!(m.pfd && within(m.amps[cbi(B::PfdA)], 0.75, 0.81));
    assert_eq!(m.amps[cbi(B::PfdB)], 0.);
    m.pulled[cbi(B::PfdA)] = true;
    run(&mut m, &inputs, 1.0);
    assert!(!m.pfd);
    m.repair();
    // ESSENTIAL POWER out: ESS BUS 1 rides on BAT 2, ESS BUS 2 stays on the MCU.
    m.pulled[cbi(B::EssPower)] = true;
    run(&mut m, &inputs, 5.0);
    assert!(m.battery[1].amps < -1.0 && m.v[bus(Ess1)] < 26.0 && m.v[bus(Ess2)] > 27.4);
    inputs.bat2 = false;
    run(&mut m, &inputs, 1.0);
    assert!(!m.live[bus(Ess1)] && m.live[bus(Ess2)] && !m.fed[cbi(B::Gia1)] && m.fed[cbi(B::Gea)]);
    m.repair();
    // 7-50: anything else alive on BAT 2 alone means a failed isolation diode.
    let mut d = Model::new();
    inputs = Inputs {
        bat2: true,
        diode_short: true,
        ..Inputs::default()
    };
    run(&mut d, &inputs, 5.0);
    assert!(d.live[bus(Main1)] && d.live[bus(Main2)] && d.live[bus(Noness)] && !d.live[bus(Mdb1)]);
    // A lost distribution bus takes its panel buses. The essential bus
    // keeps its other feeds.
    let mut g = Model::new();
    inputs = engine(2500.0);
    run(&mut g, &inputs, 30.0);
    inputs.group_failed[1] = true;
    run(&mut g, &inputs, 2.0);
    assert!(
        !g.live[bus(Mdb2)]
            && !g.live[bus(Main1)]
            && !g.live[bus(Avx)]
            && g.live[bus(Ess2)]
            && g.live[bus(Main3)]
    );
    assert!(!g.alternator[1].online && within(g.v[bus(Mdb1)] - g.v[bus(Ess2)], 0.5, 0.9));
    inputs.group_failed[1] = false;
    inputs.group_failed[0] = true;
    run(&mut g, &inputs, 2.0);
    assert!(
        !g.live[bus(Mdb1)]
            && !g.live[bus(Main3)]
            && g.live[bus(Main1)]
            && g.live[bus(Ess1)]
            && g.alternator[1].online
    );
    inputs.group_failed[0] = false;
    inputs.group_failed[2] = true;
    run(&mut g, &inputs, 2.0);
    assert!(!g.live[bus(Ess1)] && !g.live[bus(Ess2)] && g.live[bus(Main1)] && g.live[bus(Main3)]);
}

#[test]
fn ground() {
    // 7-51: external power lands on the battery side of the BAT 1 relay.
    let mut m = Model::new();
    let mut inputs = Inputs {
        external: true,
        ..Inputs::default()
    };
    run(&mut m, &inputs, 2.0);
    assert!(panel_buses(&m) == 1 && m.external_amps == 0.0);
    inputs.bat1 = true;
    inputs.avionics = true;
    run(&mut m, &inputs, 5.0);
    assert!(
        m.relay_external
            && within(m.v[bus(Mdb1)], 26.8, 28.0)
            && m.external_amps > 5.0
            && m.battery[0].amps >= 0.0
    );
    // AMM 33-40: the wing tip landing lights run from their own breaker.
    let before = m.fuse_amps[Fuse::Main3 as usize];
    inputs.landing = true;
    run(&mut m, &inputs, 1.0);
    assert!(
        m.lamp
            && within(m.amps[cbi(B::Landing)], 2.0, 8.0)
            && m.fuse_amps[Fuse::Main3 as usize] > before + 2.0
    );
    m.pulled[cbi(B::Landing)] = true;
    run(&mut m, &inputs, 1.0);
    assert!(!m.lamp && m.amps[cbi(B::Landing)] == 0.0);
    m.repair();

    // Cranking: a healthy battery sags but holds the buses.
    let mut s = Model::new();
    inputs = Inputs {
        bat1: true,
        bat2: true,
        ..Inputs::default()
    };
    run(&mut s, &inputs, 5.0);
    inputs.start = true;
    inputs.rpm = 120.0;
    run(&mut s, &inputs, 3.0);
    assert!(
        s.relay_start
            && within(s.starter_amps, 120.0, 260.0)
            && within(s.v[bus(Bat)], 16.0, 22.0)
            && s.starter_power()
    );
    inputs.start = false;
    inputs.rpm = 1000.0;
    inputs.alt1 = true;
    inputs.alt2 = true;
    run(&mut s, &inputs, 2.0);
    let early = s.battery[0].amps;
    run(&mut s, &inputs, 300.0);
    assert!(early > 8.0 && s.battery[0].amps < early / 2.0 && s.starter_amps == 0.0);
    // STARTER breaker out, or BAT 1 off: no starter.
    s.pulled[cbi(B::Starter)] = true;
    inputs.start = true;
    run(&mut s, &inputs, 1.0);
    assert!(!s.relay_start && !s.starter_power() && s.starter_amps == 0.0);
    // A nearly flat battery closes its relay but collapses under the
    // starter, which then stays out until the key is released.
    let mut w = Model::new();
    inputs = Inputs {
        bat1: true,
        ..Inputs::default()
    };
    w.battery[0].soc = 0.08;
    w.settle();
    run(&mut w, &inputs, 2.0);
    assert!(w.relay_bat1 && w.live[bus(Noness)]);
    inputs.start = true;
    inputs.rpm = 60.0;
    run(&mut w, &inputs, 2.0);
    assert!(w.stalled && !w.starter_power() && w.starter_amps == 0.0 && w.relay_bat1);
    inputs.start = false;
    run(&mut w, &inputs, 1.0);
    assert!(!w.stalled);
    // Half charge still cranks.
    let mut h = Model::new();
    inputs = Inputs {
        bat1: true,
        ..Inputs::default()
    };
    h.battery[0].soc = 0.5;
    h.settle();
    run(&mut h, &inputs, 2.0);
    inputs.start = true;
    inputs.rpm = 120.0;
    run(&mut h, &inputs, 2.0);
    assert!(!h.stalled && h.starter_amps > 90.0);
}

// A flight that loads with the engine running: the prop spins up through
// both cut-in speeds within a second or two. In the simulator the first
// solver left this unsettled and its answer blew the ALT 1 fuse.
#[test]
fn spin_up() {
    for ramp in [0.5, 1.5, 6.0] {
        for dt in [0.01, 0.02, 0.05] {
            let mut m = Model::new();
            let mut inputs = engine(1.0);
            inputs.nav = false;
            inputs.strobe = false;
            inputs.landing = false;
            inputs.pitot = false;
            inputs.fan = 0.0;
            run_dt(&mut m, &inputs, 0.2, dt);
            let mut t = 0.0;
            while t < ramp {
                inputs.rpm = 1.0 + 759.0 * t / ramp;
                run_dt(&mut m, &inputs, dt, dt);
                t += dt;
            }
            inputs.rpm = 760.0;
            run_dt(&mut m, &inputs, 4.0, dt);
            assert!(m.alternator[0].online && m.alternator[1].online);
            assert!(within(m.v[bus(Mdb1)], 27.2, 27.8) && within(m.v[bus(Mdb2)], 28.2, 28.8));
            for gone in m.blown {
                assert!(!gone);
            }
            for out in m.tripped {
                assert!(!out);
            }
        }
    }
}

fn check_step(m: &Model) {
    assert_eq!(m.unsolved, 0);
    for x in m.v {
        assert!(x.is_finite() && x > -0.05 && x < 40.0);
    }
    for i in 0..2 {
        let a = &m.alternator[i];
        assert!(a.amps >= -0.02 && a.amps <= a.limit + 0.02 && a.limit <= a.rated);
        assert!(
            m.battery[i].amps.is_finite() && m.battery[i].amps <= m.battery[i].max_charge + 0.02
        );
    }
    assert!(m.external_amps >= -0.02 && m.starter_amps >= 0.0);
}

// Every step settles and stays physical, whatever changed since the last one.
#[test]
fn sweep() {
    let mut rng = Lcg(20261214);
    let mut m = Model::new();
    let mut inputs = Inputs::default();
    let mut most = 0;
    for _ in 0..60000 {
        random_step(&mut rng, &mut m, &mut inputs);
        most = most.max(m.passes);
        check_step(&m);
    }
    assert!(most < 60);
}

// Forty seeds of 250,000 random steps.
#[test]
#[ignore]
fn long_sweep() {
    let mut most = 0;
    for s in 1..=40u32 {
        let mut rng = Lcg(s.wrapping_mul(7919));
        let mut m = Model::new();
        let mut inputs = Inputs::default();
        let (mut bad, mut negative, mut seed_most) = (0, 0, 0);
        for _ in 0..250000 {
            random_step(&mut rng, &mut m, &mut inputs);
            seed_most = seed_most.max(m.passes);
            for x in m.v {
                if !(x.is_finite() && x < 40.0) {
                    bad += 1;
                }
                if x < -0.045 {
                    negative += 1;
                }
            }
            // The cart's blocking band (28 V +/- 1 mV through 20 milliohms)
            // lets a few tens of milliamps flow back on rare steps, so the
            // external current is not checked here.
            assert_eq!(m.unsolved, 0);
            for i in 0..2 {
                let a = &m.alternator[i];
                assert!(a.amps >= -0.02 && a.amps <= a.limit + 0.02 && a.limit <= a.rated);
                assert!(
                    m.battery[i].amps.is_finite()
                        && m.battery[i].amps <= m.battery[i].max_charge + 0.02
                );
            }
            assert!(m.starter_amps >= 0.0);
        }
        println!(
            "seed {s}: most passes {seed_most}, unsolved {}, out of range {bad}, negative {negative}",
            m.unsolved
        );
        assert!(bad == 0 && negative == 0);
        most = most.max(seed_most);
    }
    println!("long_sweep: most passes {most}");
    assert!(most < 60);
}

#[test]
fn charge_after_a_start_matches_the_two_time_scales_at_multiple_rates() {
    for hz in [5, 30, 120] {
        let mut b = Model::new().battery[0];
        b.amps = -180.;
        b.advance(2., 160.);
        b.amps = -16.;
        b.integrate(9.);
        assert!((b.surface - 0.14).abs() < 1e-8);
        assert_eq!(b.crank.pulse, 1.);
        assert_eq!(b.crank.slow, 1.);
        // Match the single starting condition in reference_charge.py.
        b.soc = 0.9785;
        let mut prior = 0;
        for (second, expected) in [
            (3, 9.956),
            (15, 7.095),
            (30, 5.032),
            (60, 3.274),
            (120, 2.480),
            (300, 1.944),
            (600, 1.633),
            (1200, 1.179),
            (1800, 0.883),
            (2700, 0.621),
        ] {
            for _ in 0..(second - prior) * hz {
                b.amps = b.acceptance();
                b.integrate(1. / f64::from(hz));
                assert!((0.9785..=1.).contains(&b.soc));
            }
            prior = second;
            assert!(
                (b.acceptance() - expected).abs() < 0.011,
                "{hz} {second} {b:?}"
            );
        }
    }
}

#[test]
fn isolated_or_current_limited_battery_only_relaxes_on_delivered_charge() {
    let mut b = Model::new().battery[0];
    b.amps = -190.;
    b.advance(2., 180.);
    let initial = b.acceptance();
    let soc = b.soc;
    b.amps = 0.;
    let isolated = b;
    b.integrate(900.);
    assert_eq!(b, isolated);
    let mut full = b;
    let mut partial = b;
    full.amps = initial;
    partial.amps = initial / 4.;
    full.integrate(1.);
    partial.integrate(4.);
    assert!((full.soc - (soc + initial * 0.95 / 39600.)).abs() < 1e-12);
    assert_eq!(full.soc, partial.soc);
    assert_eq!(full.crank, partial.crank);
    assert!(full.acceptance() < initial);
    full.amps = 0.;
    let mid = full;
    full.integrate(120.);
    assert_eq!(full, mid);
}

#[test]
fn starter_recovery_needs_actual_discharge_and_cannot_compound_unboundedly() {
    let mut m = Model::new();
    let [mut main, mut pair] = m.battery;
    for b in [&mut main, &mut pair] {
        b.amps = -4.;
        b.integrate(5.);
        assert_eq!(b.crank, Crank::EMPTY);
        assert_eq!(
            b.acceptance(),
            b.amp_hours * (0.03 + 2.5 * (1.0 - b.soc)) + 80. * b.surface
        );
        b.amps = 0.1;
        b.advance(0.5, 230.);
        assert_eq!(b.crank, Crank::EMPTY);
        b.amps = -1.;
        b.advance(3., 190.);
    }
    assert_eq!(pair.crank, Crank::EMPTY);
    assert!((main.crank.pulse - 0.01).abs() < 1e-12);
    for _ in 0..10 {
        main.amps = -150.;
        main.advance(2.5, 128.);
        assert!(main.crank.pulse <= 1. && main.crank.slow <= 1.);
        main.amps = main.acceptance();
        assert!(main.amps <= main.max_charge);
        main.integrate(1.);
        assert!(main.surface + main.crank.fast_ah <= 0.331);
    }
    // A starter circuit with a pulled breaker cannot create the effect.
    m.pulled[cbi(B::Starter)] = true;
    let mut input = Inputs {
        bat1: true,
        start: true,
        rpm: 115.,
        ..Inputs::default()
    };
    run(&mut m, &input, 3.);
    assert_eq!(m.starter_amps, 0.);
    assert_eq!(m.battery[0].crank, Crank::EMPTY);
    input.start = false;
    run(&mut m, &input, 1.);
    m.pulled[cbi(B::Starter)] = false;
    input.start = true;
    run(&mut m, &input, 3.);
    assert!(m.starter_amps > 100.);
    assert!(m.battery[0].crank.slow > 0.9);
    assert_eq!(m.battery[1].crank, Crank::EMPTY);
}

#[test]
fn charge_recovery_survives_a_bus_interruption_without_inventing_power() {
    let mut m = Model::new();
    let mut inputs = Inputs {
        bat1: true,
        bat2: true,
        rpm: 120.,
        ..Inputs::default()
    };
    run(&mut m, &inputs, 2.);
    inputs.start = true;
    run(&mut m, &inputs, 2.);
    inputs.start = false;
    inputs.alt1 = true;
    inputs.alt2 = true;
    inputs.rpm = 1500.;
    run(&mut m, &inputs, 30.);
    let b = m.battery[0];
    assert!(b.amps > 3. && b.amps < 8. && b.crank.slow > 0.9);
    inputs.alt1 = false;
    inputs.alt2 = false;
    run(&mut m, &inputs, 5.);
    let cut = m.battery[0];
    assert!(cut.amps < -1. && cut.soc < b.soc);
    assert!(cut.crank.slow <= b.crank.slow);
    assert!(m.alternator.iter().all(|a| a.amps == 0.));
    inputs.alt1 = true;
    inputs.alt2 = true;
    run(&mut m, &inputs, 5.);
    assert!(m.battery[0].amps > 2. && m.battery[0].soc > cut.soc);
    assert!(m.battery[0].crank.slow < cut.crank.slow);
    assert_eq!(m.battery[1].crank, Crank::EMPTY);
}

#[test]
fn external_power_reduces_the_post_start_demand() {
    let mut measured = [0.; 2];
    for (i, external) in [false, true].into_iter().enumerate() {
        let mut m = Model::new();
        let mut input = Inputs {
            bat1: true,
            bat2: true,
            external,
            ..Inputs::default()
        };
        run(&mut m, &input, 5.);
        input.start = true;
        input.rpm = 120.;
        run(&mut m, &input, 2.);
        assert!(m.starter_amps > 120.);
        let b = m.battery[0];
        if external {
            assert!(m.external_amps > m.starter_amps / 2.);
            assert!((-75. ..0.).contains(&b.amps));
            assert!((0.1..0.5).contains(&b.crank.pulse));
        } else {
            assert_eq!(m.external_amps, 0.);
            assert_eq!(b.crank.pulse, 1.);
        }
        input.start = false;
        input.rpm = 1100.;
        run(&mut m, &input, 5.);
        input.external = false;
        input.alt1 = true;
        input.alt2 = true;
        run(&mut m, &input, 3.);
        measured[i] = m.battery[0].amps;
    }
    assert!(measured[1] > 0. && measured[1] < measured[0] * 0.5);
}

#[test]
fn no_elapsed_charge_on_a_stopped_or_invalid_clock() {
    let mut b = Model::new().battery[0];
    b.amps = -185.;
    b.advance(2., 150.);
    for current in [-100., 12.] {
        b.amps = current;
        let initial = b;
        for dt in [0., -1., f64::INFINITY, f64::NAN] {
            b.advance(dt, 150.);
            assert_eq!(initial, b);
        }
    }
}
