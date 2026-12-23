use super::{Condition, Effects, EngineSample, general17, step};
use crate::engine_health::{EngineTransients, StartSample, governor_rate};

const CRUISE: EngineSample = sample(2500.0, 70.0, 0.7, 90.0, 185.0, true);
const RICH_IDLE: EngineSample = sample(900.0, 8.0, 1.0, 65.0, 130.0, true);

const fn sample(
    rpm: f64,
    power_pct: f64,
    mixture: f64,
    oil_c: f64,
    cht_c: f64,
    running: bool,
) -> EngineSample {
    EngineSample {
        rpm,
        power_pct,
        mixture,
        oil_c,
        cht_c,
        running,
        oil_psi: 75.0,
        oil_pump_failed: false,
        delivery: 1.0,
        leak_qt_h: 0.0,
        single_mag: false,
    }
}

fn condition(hours: f64, inspection_hours: f64, oil_qt: f64, fouling: f64, wear: f64) -> Condition {
    Condition {
        hours,
        inspection_hours,
        oil_qt,
        fouling,
        wear,
    }
}

#[track_caller]
fn near(a: f64, b: f64) {
    assert!((a - b).abs() < 1e-8, "{a} vs {b}");
}

#[track_caller]
fn same(a: &Condition, b: &Condition) {
    near(a.hours, b.hours);
    near(a.inspection_hours, b.inspection_hours);
    near(a.oil_qt, b.oil_qt);
    near(a.wear, b.wear);
    near(a.fouling, b.fouling);
}

#[track_caller]
fn run(c: &mut Condition, s: &EngineSample, seconds: i32, hz: i32) -> Effects {
    let mut e = Effects::default();
    for _ in 0..seconds * hz {
        e = step(c, s, 1.0 / f64::from(hz));
    }
    assert!(c.valid());
    e
}

#[test]
fn healthy_flight() {
    let mut c = Condition::default();
    assert!(c.valid() && c.oil_qt == 7.0);
    let e = run(&mut c, &CRUISE, 3600, 60);
    assert!(!e.inspection_due && !e.oil_low && !e.overheat && !e.cold_abuse);
    assert!(e.roughness == 0.0 && e.power_loss == 0.0);
    near(c.hours, 1.0);
    near(c.inspection_hours, 1.0);
    near(c.oil_qt, 7.0 - 0.062);
    near(c.wear, 0.0);
    near(c.fouling, 0.0);
    let e = run(&mut c, &RICH_IDLE, 300, 60);
    assert!(e.power_loss == 0.0 && c.fouling > 0.0);
}

#[test]
fn plug_behavior() {
    let mut c = Condition::default();
    let e = run(&mut c, &RICH_IDLE, 1200, 60);
    near(c.fouling, 1.0 - (-1.0f64).exp());
    assert!(e.roughness > 0.0 && e.power_loss > 0.0);
    let stored = c;
    assert!(step(&mut c, &RICH_IDLE, 0.0).roughness == e.roughness);
    same(&c, &stored);
    let mut stopped = CRUISE;
    stopped.running = false;
    assert!(run(&mut c, &stopped, 120, 60).power_loss == 0.0);
    same(&c, &stored);
    let mut warm = c;
    run(
        &mut warm,
        &sample(1800.0, 20.0, 1.0, 70.0, 150.0, true),
        20,
        60,
    );
    assert!(warm.fouling < stored.fouling && warm.fouling > 0.0);
    let mut cold = c;
    run(
        &mut cold,
        &sample(1800.0, 20.0, 1.0, 10.0, 60.0, true),
        20,
        60,
    );
    near(cold.fouling, stored.fouling);
    assert!(
        run(
            &mut c,
            &sample(1800.0, 20.0, 0.7, 70.0, 150.0, true),
            90,
            60
        )
        .roughness
            == 0.0
    );
    near(c.fouling, stored.fouling * (-1.0f64).exp());
    run(&mut c, &CRUISE, 120, 60);
    assert!(c.fouling < 0.04);
    let mut lean = Condition::default();
    run(
        &mut lean,
        &sample(900.0, 8.0, 0.7, 65.0, 130.0, true),
        1200,
        60,
    );
    assert!(lean.fouling == 0.0);
}

#[test]
fn deposits_cross_both_thresholds_and_clear_without_erasing_wear() {
    for hz in [12, 30, 60, 120] {
        let mut c = Condition::default();
        let mut taxi = sample(980., 8., 1., 60., 80., true);
        let mut e = run(&mut c, &taxi, 400, hz);
        assert!((0.28..0.29).contains(&c.fouling));
        assert_eq!(e.deposit_loss, 0.);
        taxi.single_mag = true;
        e = step(&mut c, &taxi, 0.);
        assert!(e.deposit_loss > 0. && e.power_loss == e.deposit_loss);
        taxi.single_mag = false;
        e = run(&mut c, &taxi, 240, hz);
        assert!(e.deposit_loss > 0. && e.roughness > 0.);
        near(c.fouling, 1. - (-640.0f64 / 1200.).exp());
        // A stop, reload and a lean idle retain deposits. A warm
        // higher-power hold removes them. Permanent wear remains.
        c.wear = 0.25;
        let parked = Condition::parse(&c.record()).unwrap();
        taxi.running = false;
        run(&mut c, &taxi, 40, hz);
        same(&c, &parked);
        taxi.running = true;
        taxi.mixture = 0.75;
        run(&mut c, &taxi, 40, hz);
        near(c.fouling, parked.fouling);
        let mut warm = sample(1800., 20., 0.75, 85., 140., true);
        e = run(&mut c, &warm, 100, hz);
        near(c.fouling, parked.fouling * (-100.0f64 / 90.).exp());
        assert!(e.deposit_loss == 0. && e.power_loss > 0. && c.wear == 0.25);
        warm.single_mag = true;
        assert_eq!(step(&mut c, &warm, 0.).deposit_loss, 0.);
    }
}

#[test]
fn operating_limits() {
    let mut c = Condition::default();
    let mut sample = CRUISE;
    sample.oil_c = 68.0 / 1.8;
    assert!(!step(&mut c, &sample, 1.0).cold_abuse);
    sample.oil_c = 20.0;
    sample.power_pct = 20.0;
    assert!(!step(&mut c, &sample, 1.0).cold_abuse);
    assert!(c.wear == 0.0);
    sample.power_pct = 100.0;
    assert!(run(&mut c, &sample, 30, 60).cold_abuse);
    assert!(c.wear > 0.0);
    let cold_wear = c.wear;
    sample.oil_c = 203.0 / 1.8;
    sample.cht_c = 433.0 / 1.8;
    assert!(!step(&mut c, &sample, 1.0).overheat);
    assert!(c.wear == cold_wear);
    sample.oil_c += 1.0;
    assert!(step(&mut c, &sample, 1.0).overheat);
    assert!(c.wear > cold_wear);
    sample.oil_c = 90.0;
    sample.cht_c += 1.0;
    assert!(step(&mut c, &sample, 1.0).overheat);
}

#[test]
fn service_and_bounds() {
    let mut c = condition(99.0, 49.9999, 6.0, 0.7, 0.9);
    assert!(!step(&mut c, &CRUISE, 0.0).oil_low && !step(&mut c, &CRUISE, 0.0).inspection_due);
    let e = step(&mut c, &CRUISE, 1.0);
    assert!(e.inspection_due && e.oil_low);
    let hours = c.hours;
    c.top_up();
    assert!(c.oil_qt == 7.0 && c.fouling > 0.0 && c.wear >= 0.9);
    assert!(step(&mut c, &CRUISE, 0.0).inspection_due);
    c.service();
    same(&c, &condition(hours, 0.0, 7.0, 0.0, 0.0));
    c.oil_qt = 0.1;
    let severe = run(
        &mut c,
        &sample(2700.0, 100.0, 1.0, 140.0, 300.0, true),
        7200,
        1,
    );
    assert!(severe.oil_low && severe.overheat);
    assert!(c.oil_qt == 0.0 && c.wear == 1.0);
    c.fouling = 1.0;
    let worst = step(&mut c, &sample(800.0, 0.0, 1.0, 90.0, 140.0, true), 0.0);
    near(worst.roughness, 1.0);
    // Plugs and wear only. Starvation acts through the oil system over time.
    near(worst.starvation, 1.0);
    near(worst.power_loss, 0.30);
}

#[test]
fn failures_and_start() {
    let mut c = Condition::default();
    let mut s = CRUISE;
    assert!(step(&mut c, &s, 0.0).oil_supply == 1.0);
    c.oil_qt = 3.0;
    let starved = step(&mut c, &s, 1.0);
    assert!(starved.oil_low && starved.starvation > 0.0 && starved.oil_supply < 0.4);
    // No power is lost at once: the oil system takes minutes (oil.rs).
    assert!(starved.power_loss == 0.0);
    c.top_up();
    assert!(step(&mut c, &s, 1.0).starvation == 0.0);
    s.oil_pump_failed = true;
    let failed = step(&mut c, &s, 1.0);
    assert!(failed.starvation == 1.0 && failed.power_loss == 0.0);
    s.oil_pump_failed = false;
    // The plugin passes the pump's decaying delivery instead of the flag.
    s.delivery = 0.5;
    let halved = step(&mut c, &s, 1.0);
    near(halved.oil_supply, 0.5);
    near(halved.starvation, 0.0);
    s.delivery = 1.0;
    // A leak drains the sump while the engine runs.
    let before = c.oil_qt;
    s.leak_qt_h = 60.0;
    step(&mut c, &s, 60.0 / 60.0);
    near(before - c.oil_qt, (0.020 + 0.060 * 0.7 + 60.0) / 3600.0);
    s.leak_qt_h = 0.0;
    c.top_up();
    s.oil_pump_failed = false;
    s.oil_psi = 12.5;
    near(step(&mut c, &s, 1.0).starvation, 0.5);
    s.oil_psi = 75.0;
    c.fouling = 0.35;
    assert!(step(&mut c, &s, 0.0).roughness == 0.0);
    s.single_mag = true;
    assert!(step(&mut c, &s, 0.0).roughness > 0.0);
    near(governor_rate(6.0, 0.0, false, false), 6.0);
    near(governor_rate(6.0, 1.0, false, false), -12.0);
    near(governor_rate(6.0, 0.0, true, false), -12.0);
    near(governor_rate(-6.0, 0.0, false, true), 12.0);
    near(governor_rate(-6.0, 0.0, true, true), 0.0);

    let start_sample = |cranking: bool,
                        running: bool,
                        mixture: f64,
                        lever: f64,
                        oil_f: f64,
                        fuel_psi: f64,
                        gph: f64| StartSample {
        cranking,
        running,
        mixture,
        lever,
        oil_f,
        fuel_psi,
        gph,
        held: None,
    };
    let start = |seconds: i32, oil: f64| {
        let mut t = EngineTransients::default();
        for _ in 0..seconds {
            t.advance(&start_sample(false, false, 1.0, 0.1, oil, 23.0, 1.28), 1.0);
        }
        t.advance(&start_sample(true, false, 0.0, 0.1, oil, 23.0, 0.0), 1.0);
        t.advance(&start_sample(false, true, 1.0, 0.1, oil, 23.0, 2.0), 1.0);
        t.start_roughness
    };
    assert!(start(0, 60.0) > 0.9 && start(4, 60.0) == 0.0 && start(12, 60.0) > 0.9);
    assert!(start(5, 14.0) == 0.0 && start(10, 14.0) == 0.0 && start(15, 14.0) > 0.8);
    assert!(start(0, 150.0) == 0.0 && start(8, 150.0) > 0.9);
    let mut t = EngineTransients::default();
    t.advance(&start_sample(false, true, 1.0, 0.5, 40.0, 23.0, 6.0), 0.1);
    t.advance(&start_sample(true, true, 1.0, 0.5, 40.0, 23.0, 6.0), 0.1);
    assert!(t.start_roughness == 0.0);
    t = EngineTransients::default();
    for _ in 0..11 {
        t.advance(&start_sample(true, false, 0.0, 0.5, 40.0, 0.0, 0.0), 1.0);
    }
    assert!(t.crank_s == 11.0 && t.cooldown_s == 30.0);
    for secs in [1, 9, 10, 15, 16, 30, 31] {
        let mut sample = EngineTransients::default();
        for _ in 0..secs * 60 {
            sample.advance(
                &start_sample(true, false, 0.0, 0.0, 60.0, 0.0, 0.0),
                1.0 / 60.0,
            );
        }
        sample.advance(&start_sample(false, false, 0.0, 0.0, 60.0, 0.0, 0.0), 0.1);
        near(sample.cooldown_s, if secs > 30 { 59.9 } else { 29.9 });
    }
    for _ in 0..30 {
        t.advance(&start_sample(false, false, 0.0, 0.5, 40.0, 0.0, 0.0), 1.0);
    }
    assert!(t.cooldown_s == 0.0);
}

#[test]
fn crank_pressure() {
    let mut c = Condition::default();
    let mut s = sample(220.0, 0.0, 0.0, 15.0, 20.0, false);
    s.oil_psi = 8.0;
    for firing in [false, true] {
        s.running = firing;
        for quantity in [0.0, 2.75, 6.0] {
            c.oil_qt = quantity;
            let before = c;
            for failed in [false, true] {
                s.oil_pump_failed = failed;
                let e = step(&mut c, &s, 0.1);
                let expected_psi = if failed || quantity == 0.0 {
                    0.0
                } else if quantity == 2.75 {
                    2.0
                } else {
                    8.0
                };
                near(s.oil_psi * e.oil_supply, expected_psi);
                assert!(e.power_loss == 0.0 && e.starvation == 0.0);
                same(&c, &before);
            }
        }
    }
    s = RICH_IDLE;
    s.oil_psi = 0.0;
    near(step(&mut c, &s, 0.0).starvation, 0.0);
    s = CRUISE;
    s.oil_psi = 25.0;
    near(step(&mut c, &s, 0.0).power_loss, 0.0);
    s.oil_psi = 12.5;
    let partial = step(&mut c, &s, 0.0);
    near(partial.power_loss, 0.0);
    near(governor_rate(6.0, partial.starvation, false, false), -3.0);
    near(governor_rate(6.0, partial.starvation, false, true), 0.0);
    near(governor_rate(6.0, 1.0, false, true), -12.0);
}

#[test]
fn malformed_inputs() {
    let nan = f64::NAN;
    let inf = f64::INFINITY;
    let c = condition(1.0, 1.0, 7.0, 1.0, 1.0);
    let before = c;
    let condition_fields: [fn(&mut Condition) -> &mut f64; 5] = [
        |c| &mut c.hours,
        |c| &mut c.inspection_hours,
        |c| &mut c.oil_qt,
        |c| &mut c.fouling,
        |c| &mut c.wear,
    ];
    for field in condition_fields {
        for value in [nan, inf, -1.0] {
            let mut bad = c;
            *field(&mut bad) = value;
            assert!(!bad.valid() && step(&mut bad, &CRUISE, 1.0).power_loss == 0.0);
        }
    }
    let mut c = c;
    let sample_fields: [fn(&mut EngineSample) -> &mut f64; 6] = [
        |s| &mut s.rpm,
        |s| &mut s.power_pct,
        |s| &mut s.mixture,
        |s| &mut s.oil_c,
        |s| &mut s.cht_c,
        |s| &mut s.oil_psi,
    ];
    for field in sample_fields {
        let mut bad = CRUISE;
        *field(&mut bad) = nan;
        assert!(step(&mut c, &bad, 1.0).power_loss == 0.0);
    }
    for dt in [-1.0, 10000.0, nan, inf] {
        assert!(step(&mut c, &CRUISE, dt).power_loss == 0.0);
    }
    same(&c, &before);
}

#[test]
fn frame_independence() {
    let mut coarse = condition(0.0, 0.0, 6.001, 0.0, 0.0);
    let mut fine = coarse;
    run(&mut coarse, &RICH_IDLE, 1200, 1);
    run(&mut fine, &RICH_IDLE, 1200, 120);
    same(&coarse, &fine);
    run(&mut coarse, &CRUISE, 300, 1);
    run(&mut fine, &CRUISE, 300, 120);
    same(&coarse, &fine);
}

#[test]
fn general_format_matches_seventeen_digits() {
    let cases = [
        (110.0, "110"),
        (52.0, "52"),
        (5.8, "5.7999999999999998"),
        (0.9, "0.90000000000000002"),
        (0.5, "0.5"),
        (1234.5678901234567, "1234.5678901234567"),
        (1e-7, "9.9999999999999995e-08"),
        (1e20, "1e+20"),
        (0.0, "0"),
        (-0.0, "-0"),
        (7.0, "7"),
        (1e16, "10000000000000000"),
        (1e17, "1e+17"),
        (0.0001, "0.0001"),
        (0.00001, "1.0000000000000001e-05"),
        (-2.5, "-2.5"),
        (1e-300, "1e-300"),
        (9.999_999_999_999_999e-5, "9.9999999999999991e-05"),
        (123456789012345678.0, "1.2345678901234568e+17"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
        (5e-324, "4.9406564584124654e-324"),
        (f64::INFINITY, "inf"),
        (f64::NEG_INFINITY, "-inf"),
    ];
    for (value, expected) in cases {
        assert_eq!(general17(value), expected, "{value:e}");
    }
}

#[test]
fn record_round_trip() {
    let c = condition(110.0, 5.8, 6.0, 0.5, 0.9);
    let text = c.record();
    assert_eq!(text, "1 110 5.7999999999999998 6 0.5 0.90000000000000002\n");
    assert_eq!(Condition::parse(&text), Some(c));
    assert_eq!(Condition::default().record(), "1 0 0 7 0 0\n");
}

#[test]
fn parse_accepts_stream_syntax() {
    let expect = condition(1.5, 0.25, 6.5, 0.125, 0.0625);
    for text in [
        "1 1.5 0.25 6.5 0.125 0.0625",
        "1 1.5 0.25 6.5 0.125 0.0625\n",
        " \t\r\n1\n1.5\t.25 +6.5 1.25e-1 625E-4 \n\n",
        "+1 15e-1 0.25 6.50 0.125 0.0625",
        "01 1.5 0.25 6.5 0.125 0.0625\r\n",
        "1 1.5 0.25 6.5 0.125 .0625\x0b\x0c",
    ] {
        assert_eq!(Condition::parse(text), Some(expect), "{text:?}");
    }
    assert_eq!(
        Condition::parse("1 2. 1 7 0 0"),
        Some(condition(2.0, 1.0, 7.0, 0.0, 0.0))
    );
    assert_eq!(
        Condition::parse("1 -0 -0 0 0 0"),
        Some(condition(-0.0, -0.0, 0.0, 0.0, 0.0))
    );
    assert_eq!(
        Condition::parse("1 0x1e1 0X1.8 0x7 0x.8p-1 0x1P-4"),
        Some(condition(481.0, 1.5, 7.0, 0.25, 0.0625))
    );
    assert_eq!(
        Condition::parse("1 1e-320 0 7 0 0"),
        Some(condition(1e-320, 0.0, 7.0, 0.0, 0.0))
    );
    assert_eq!(
        Condition::parse("1 0x1p-1074 0 7 0 0"),
        Some(condition(5e-324, 0.0, 7.0, 0.0, 0.0))
    );
}

#[test]
fn parse_rejects_other_text() {
    for text in [
        "",
        "1",
        "1 1 1 7 0",
        "2 1 1 7 0 0",
        "0 1 1 7 0 0",
        "-1 1 1 7 0 0",
        "1 1 1 7 0 0 0",
        "1 1 1 7 0 0x",
        "1 1 1 7 0 0 #",
        "1,1 1 7 0 0",
        "1 1 1 7 0 .",
        "1 1 1 7 0 0e",
        "1 1 1 7 0 0e+",
        "1 inf 1 7 0 0",
        "1 nan 1 7 0 0",
        "1 1e400 1 7 0 0",
        "1 1e-400 0 7 0 0",
        "1 0x1p-1080 0 7 0 0",
        "1 0x 0 7 0 0",
        "1 0x1p 0 7 0 0",
        "1 0x1g 0 7 0 0",
        "x1 1 1 7 0 0",
        "99999999999 1 1 7 0 0",
        "1 1 2 7 0 0",
        "1 1 1 7.5 0 0",
        "1 1 1 7 1.5 0",
        "1 1 1 7 0 -0.5",
        "1 -1 0 7 0 0",
    ] {
        assert_eq!(Condition::parse(text), None, "{text:?}");
    }
}
