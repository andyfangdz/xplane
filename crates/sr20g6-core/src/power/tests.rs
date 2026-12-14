use super::*;
use crate::book::{CRUISE_BANDS, RICH_STRENGTH, isa_c, max_power_gph};

#[test]
fn power_test() {
    let t = Tune::default();

    // Every published cruise cell: power from the engine's own state, and
    // best-economy fuel flow from the air-flow rule.
    let (mut cells, mut lean) = (0, 0);
    for (j, band) in CRUISE_BANDS.iter().enumerate() {
        let pa = 2000.0 * (j as f64 + 1.0);
        for i in -1..=band.last_step {
            for k in 0..3 {
                let cell = if i < 0 {
                    band.high[k]
                } else {
                    band.normal[i as usize][k]
                };
                let rpm = if i < 0 { 2700.0 } else { 2500.0 };
                let map = band.wot - if i < 0 { 0.0 } else { f64::from(i) * 1.1 };
                let oat = isa_c(pa) + (k as f64 - 1.0) * 30.0;
                assert!(
                    (book_pct(map, rpm, pa, oat) - cell.power_pct).abs()
                        < if k == 1 { 0.8 } else { 2.0 }
                );
                let strength = cell.gph / economy_gph(map, rpm, pa, oat);
                if cell.power_pct < 74.5 {
                    assert!((economy_gph(map, rpm, pa, oat) - cell.gph).abs() < 0.2);
                    lean += 1;
                } else {
                    // At 75 % and above the table holds fuel per horsepower,
                    // so strength runs from 0.96 on a cold day to 1.17 on a
                    // hot one. Leaned to that flow, the deck still makes the
                    // published power within one percent. The hot-day flow is
                    // slightly rich of best power, which costs 0.7 %.
                    assert!(strength > 0.95 && strength < 1.18);
                    let mut lever = 0.2;
                    while lever < 1.0 && mixture(lever, pa, oat, &t).strength < strength {
                        lever += 0.001;
                    }
                    assert!(lever < 1.0 && mixture(lever, pa, oat, &t).power > 0.99);
                }
                cells += 1;
            }
        }
    }
    assert!(cells == 144 && lean == 125);

    // Mixture: one published power from just lean of peak EGT to peak power.
    let mut pa = 0.0;
    while pa <= 16000.0 {
        let oat = standard_k(pa) - 273.15;
        let peak = peak_power_lever(density_ratio(pa, oat), &t);
        assert!(peak > 0.45 && peak < 0.86);
        let best = mixture(peak, pa, oat, &t);
        let economy = mixture(t.economy * peak, pa, oat, &t);
        assert!((best.relative - 1.0).abs() < 1e-9 && (best.strength - t.best_power).abs() < 1e-9);
        assert!(
            (best.power - 1.0).abs() < 1e-9
                && (economy.strength - 1.0).abs() < 1e-9
                && economy.power == 1.0
        );
        assert!((mixture(t.lean_knee * peak, pa, oat, &t).power - 1.0).abs() < 1e-9);
        let lean_stop = mixture(0.65 * peak, pa, oat, &t);
        assert!(
            lean_stop.power > 0.92
                && lean_stop.power < 0.96
                && lean_stop.strength / lean_stop.power < 0.95
        );
        let rich = mixture(1.0, pa, oat, &t);
        assert!((rich.strength - t.full_rich * schedule_strength(pa)).abs() < 1e-9);
        assert!(rich.power > 0.88 && rich.power < 0.99);
        // Leaned to the schedule, a climb gives up more power the higher it goes.
        let scheduled = schedule_strength(pa) - t.best_power;
        assert!(scheduled > 0.1 && scheduled < 0.4);
        let mut last = mixture(0.2, pa, oat, &t);
        let mut lever = 0.201;
        while lever <= 1.0 {
            let m = mixture(lever, pa, oat, &t);
            assert!(m.strength > last.strength && m.strength - last.strength < 0.004);
            assert!(m.power <= 1.0 && (m.power - last.power).abs() < 0.002);
            last = m;
            lever += 0.001;
        }
        pa += 2000.0;
    }
    assert!(
        mixture(1.0, 12000.0, isa_c(12000.0), &t).power
            < mixture(1.0, 2000.0, isa_c(2000.0), &t).power
    );

    // Full rich at wide-open throttle and 2700 RPM delivers the published
    // maximum-power schedule with the stated margin, where both are printed.
    for (j, band) in CRUISE_BANDS.iter().enumerate() {
        let pa = 2000.0 * (j as f64 + 1.0);
        let d = deck(true, 1.0, band.wot, 2700.0, pa, isa_c(pa), &t);
        assert!(d.weight == 1.0 && (d.gph - t.full_rich * max_power_gph(pa)).abs() < 0.01);
        assert!(
            d.shaft_w < book_pct(band.wot, 2700.0, pa, isa_c(pa)) / 100.0 * RATED_HP * WATT_PER_HP
        );
        // Off the standard day the full-rich flow goes with the square root
        // of the temperature ratio, not with the air flow.
        for warm in [-20.0, 20.0] {
            let oat = isa_c(pa) + warm;
            let ratio = (standard_k(pa) / kelvin(oat)).sqrt();
            let off = deck(true, 1.0, band.wot, 2700.0, pa, oat, &t);
            assert!((off.gph - t.full_rich * max_power_gph(pa) * ratio).abs() < 0.02);
        }
    }
    assert!((schedule_strength(0.0) - (2.0 * RICH_STRENGTH[0] - RICH_STRENGTH[1])).abs() < 1e-9);
    assert!(
        (schedule_strength(16000.0) - (2.0 * RICH_STRENGTH[6] - RICH_STRENGTH[5])).abs() < 1e-9
    );
    assert!(
        schedule_strength(-4000.0) == schedule_strength(0.0)
            && schedule_strength(30000.0) == schedule_strength(16000.0)
    );

    // Calibration values scale the targets and nothing else.
    let scaled = Tune {
        power_gain: 1.05,
        fuel_gain: 0.9,
        ..Tune::default()
    };
    let plain = deck(true, 0.6, 22.3, 2500.0, 6000.0, 3.0, &t);
    let tuned = deck(true, 0.6, 22.3, 2500.0, 6000.0, 3.0, &scaled);
    assert!(
        (tuned.shaft_w / plain.shaft_w - 1.05).abs() < 1e-12
            && (tuned.gph / plain.gph - 0.9).abs() < 1e-12
    );
    assert!(
        (plain.shaft_w / (RATED_HP * WATT_PER_HP) * 100.0 - 66.0).abs() < 0.8
            && (plain.gph - 11.0).abs() < 0.6
    );

    // The deck leaves starting, idle, taxi and a windmilling engine alone.
    assert!(
        envelope(false, 2500.0, 22.0) == 0.0
            && envelope(true, 2200.0, 22.0) == 0.0
            && envelope(true, 2500.0, 11.9) == 0.0
    );
    assert!(envelope(true, 2500.0, 14.9) == 1.0 && envelope(true, 2700.0, 28.7) == 1.0);
    assert!(envelope(true, 2325.0, 20.0) == 0.5 && envelope(true, 2600.0, 13.0) == 0.5);
    assert!(deck(true, 0.6, f64::NAN, 2500.0, 6000.0, 3.0, &t).weight == 0.0);
    assert!(deck(false, 0.6, 22.3, 2500.0, 6000.0, 3.0, &t).weight == 0.0);

    // Trim against a plant that is proportional to the applied multiplier.
    let mut trim = Trim::default();
    let mut applied = 1.0;
    for _ in 0..90 {
        // 1.5 s at 60 Hz
        trim.follow(100.0, 112.0 * applied, applied, 1.0, 1.0 / 60.0, 0.75, 1.25);
        applied = trim.blend(1.0, 1.0);
    }
    assert!((112.0 * applied - 100.0).abs() < 0.5);
    // Half way into the envelope it learns the same multiplier and applies half of it.
    let mut half = Trim::default();
    applied = 1.0;
    for _ in 0..240 {
        half.follow(100.0, 112.0 * applied, applied, 0.5, 1.0 / 60.0, 0.75, 1.25);
        applied = half.blend(1.0, 0.5);
    }
    assert!(
        (half.value - 100.0 / 112.0).abs() < 1e-3
            && (applied - (1.0 + 0.5 * (half.value - 1.0))).abs() < 1e-12
    );
    trim.follow(100.0, 300.0 * applied, applied, 1.0, 10.0, 0.75, 1.25);
    assert!(trim.value == 0.75);
    let held = trim.value;
    trim.follow(100.0, 50.0, 1.0, 0.0, 1.0, 0.75, 1.25);
    trim.follow(0.0, 50.0, 1.0, 1.0, 1.0, 0.75, 1.25);
    trim.follow(100.0, -5.0, 1.0, 1.0, 1.0, 0.75, 1.25);
    assert!(
        trim.value == held
            && trim.blend(1.0, 0.0) == 1.0
            && trim.blend(1.3, 0.5) == 1.3 + 0.5 * (held - 1.3)
    );

    // Warm-day manifold pressure. The simulator's rule is
    // reference * scale * delta * min(ram limit, throttle term * T_isa / T).
    {
        let (reference, pa, hot) = (28.92, 6000.0, 26.4);
        let limit = intake_limit(reference, pa, 125.0);
        assert!((limit - 23.38).abs() < 0.03);
        let gauge = |scale: f64, throttle: f64, oat: f64| {
            min(
                scale * limit,
                reference * scale * pressure_ratio(pa) * throttle * standard_k(pa) / kelvin(oat),
            )
        };
        let settle = |throttle: f64, oat: f64, tune: &Tune| {
            let mut scale = 1.0;
            for _ in 0..200 {
                scale = intake_scale(
                    scale,
                    gauge(scale, throttle, oat),
                    limit,
                    pa,
                    oat,
                    0.02,
                    tune,
                );
            }
            gauge(scale, throttle, oat)
        };
        // Wide open at ISA+23 the simulator alone shows 21.95 inHg.
        assert!((gauge(1.0, 1.027, hot) - 21.95).abs() < 0.02);
        assert!((settle(1.027, hot, &t) - limit).abs() < 0.005);
        // Part throttle: the temperature term goes and nothing else moves.
        assert!((settle(0.87, hot, &t) - reference * pressure_ratio(pa) * 0.87).abs() < 0.005);
        // At and below ISA the reference is left alone.
        assert!(intake_scale(1.0, gauge(1.0, 1.027, 3.1), limit, pa, 3.1, 0.02, &t) == 1.0);
        assert!(intake_scale(1.0, gauge(1.0, 0.87, -12.9), limit, pa, -12.9, 0.02, &t) == 1.0);
        let off = Tune {
            warm_map: 0.0,
            ..Tune::default()
        };
        assert!((settle(1.027, hot, &off) - 21.95).abs() < 0.02);
        // A frame hitch cannot overshoot the temperature term.
        assert!(
            intake_scale(1.0, 15.0, limit, pa, hot, 5.0, &t)
                <= kelvin(hot) / standard_k(pa) + 1e-12
        );
    }
}
