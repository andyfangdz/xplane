use super::*;

const UNAVAILABLE: f64 = f64::NAN;

#[test]
fn powerplant() {
    const { assert!(POWER_SCALE.low == 0.0 && POWER_SCALE.high == 100.0) };
    const { assert!(RPM_SCALE.low == 0.0 && RPM_SCALE.high == 3000.0) };
    const { assert!(MANIFOLD_SCALE.low == 10.0 && MANIFOLD_SCALE.high == 35.0) };
    const { assert!(OIL_TEMP_SCALE.low == 75.0 && OIL_TEMP_SCALE.high == 250.0) };
    const { assert!(OIL_PRESSURE_SCALE.low == 0.0 && OIL_PRESSURE_SCALE.high == 115.0) };
    const { assert!(CHT_SCALE.low == 100.0 && CHT_SCALE.high == 500.0) };
    const { assert!(EGT_SCALE.low == 500.0 && EGT_SCALE.high == 1750.0) };
    assert!(
        power(0.0) == Band::Green && power(100.0) == Band::Green && power(101.0) == Band::White
    );
    assert!(manifold(14.9) == Band::White && manifold(15.0) == Band::Green);
    assert!(manifold(29.5) == Band::Green && manifold(29.6) == Band::White);
    assert!(cht(239.0) == Band::White && cht(240.0) == Band::Green);
    assert!(cht(434.9) == Band::Green && cht(435.0) == Band::Yellow);
    assert!(cht(465.0) == Band::Yellow && cht(465.1) == Band::Red);
    assert!(egt(999.0) == Band::White && egt(1000.0) == Band::Green);
    assert!(egt(1600.0) == Band::Green && egt(1601.0) == Band::White);
    assert!(oil_temp(99.0) == Band::White && oil_temp(100.0) == Band::Green);
    assert!(oil_temp(235.0) == Band::Green && oil_temp(235.1) == Band::Red);
    assert!(oil_pressure(24.9, 700.0) == Band::Red);
    assert!(oil_pressure_arc(25.0) == Band::Yellow && oil_pressure(25.0, 1000.0) == Band::White);
    assert!(
        oil_pressure(25.0, 1001.0) == Band::Yellow && oil_pressure(54.9, 2200.0) == Band::Yellow
    );
    assert!(oil_pressure(55.0, 2200.0) == Band::Green && oil_pressure(95.0, 700.0) == Band::Green);
    assert!(
        oil_pressure(95.1, 700.0) == Band::Yellow && oil_pressure(115.0, 2200.0) == Band::Yellow
    );
    assert!(oil_pressure(115.1, 2200.0) == Band::Red);
    assert_eq!(oil_pressure(24.9, UNAVAILABLE), Band::Red);
    assert_eq!(oil_pressure(30.0, UNAVAILABLE), Band::White);
    assert_eq!(oil_pressure(54.9, -1.0), Band::White);
    assert_eq!(oil_pressure(115.1, UNAVAILABLE), Band::Red);
    assert!(oil_pressure(80.0, UNAVAILABLE) == Band::Green);
    assert!(cht(UNAVAILABLE) == Band::Invalid && egt(UNAVAILABLE) == Band::Invalid);
    assert!(manifold(UNAVAILABLE) == Band::Invalid && power(UNAVAILABLE) == Band::Invalid);
    assert!(
        oil_pressure(UNAVAILABLE, 2200.0) == Band::Invalid
            && oil_temp(UNAVAILABLE) == Band::Invalid
    );
    assert!(readout(Band::Green) == Band::White && readout(Band::Normal) == Band::White);
    for b in [Band::Invalid, Band::White, Band::Red, Band::Yellow] {
        assert!(readout(b) == b);
    }
}

#[test]
fn governor() {
    assert!(display_rpm(2514.9) == 2510.0 && display_rpm(2515.0) == 2520.0);
    assert!(rpm_arc(499.0) == Band::White && rpm_arc(500.0) == Band::Green);
    assert!(rpm_arc(2700.0) == Band::Green && rpm_arc(2701.0) == Band::Red);
    let mut t = Timers::default();
    t.update(12.0, 2709.0, 30.0, 20.0, 5.0, 0.0);
    assert!(rpm(2709.0, &t) == Band::White);
    for speed in [2710, 2730, 2731] {
        let speed = f64::from(speed);
        t.reset();
        let delay_s = if speed > 2730.0 { 5 } else { 10 };
        for _ in 0..delay_s * 60 {
            t.update(1.0 / 60.0, speed, 30.0, 20.0, 5.0, 0.0);
        }
        assert!(rpm(speed, &t) == Band::White);
        t.update(0.0, speed, 30.0, 20.0, 5.0, 0.0);
        assert!(rpm(speed, &t) == Band::White);
        t.update(1.0 / 60.0, speed, 30.0, 20.0, 5.0, 0.0);
        assert!(rpm(speed, &t) == Band::Red);
        t.update(1.0 / 60.0, 2700.0, 30.0, 20.0, 5.0, 0.0);
        assert!(rpm(2700.0, &t) == Band::Green && rpm(speed, &t) == Band::White);
    }
    t.update(9.0, 2720.0, 0.0, 0.0, 0.0, 0.0);
    t.update(4.0, 2750.0, 0.0, 0.0, 0.0, 0.0);
    assert!(rpm(2750.0, &t) == Band::White);
    t.update(2.0, 2720.0, 0.0, 0.0, 0.0, 0.0);
    assert!(rpm(2720.0, &t) == Band::White);
    t.update(9.0, 2720.0, 0.0, 0.0, 0.0, 0.0);
    assert!(rpm(2720.0, &t) == Band::Red);
    t.update(1.0, UNAVAILABLE, 0.0, 0.0, 0.0, 0.0);
    assert!(rpm(UNAVAILABLE, &t) == Band::Invalid && rpm(2720.0, &t) == Band::White);
}

#[test]
fn electrical() {
    for bus in [Bus::Essential, Bus::Main1, Bus::Main2] {
        assert!(
            volts(24.4, bus)
                == if bus == Bus::Essential {
                    Band::Red
                } else {
                    Band::Yellow
                }
        );
        assert!(volts(24.5, bus) == Band::Green && volts(32.0, bus) == Band::Green);
        assert!(volts(32.1, bus) == Band::Red && volts(UNAVAILABLE, bus) == Band::Invalid);
    }
    for generator in [Source::Alt1, Source::Alt2] {
        assert!(
            amps_arc(0.0, generator) == Band::Yellow && amps_arc(1.0, generator) == Band::Yellow
        );
        assert!(
            amps_arc(2.0, generator) == Band::Green && amps_arc(100.0, generator) == Band::Green
        );
    }
    let bat = Source::Battery;
    assert!(amps_arc(-59.0, bat) == Band::Yellow && amps_arc(-5.0, bat) == Band::Yellow);
    assert!(amps_arc(-4.0, bat) == Band::Green && amps_arc(59.0, bat) == Band::Green);
    let mut t = Timers::default();
    for _ in 0..199 {
        t.update(0.1, 2700.0, 1.0, 6.0, -5.0, 0.0);
    }
    assert!(amps(1.0, Source::Alt1, &t) == Band::White && amps(-5.0, bat, &t) == Band::White);
    t.update(0.1, 2700.0, 1.0, 0.0, -5.0, 0.0);
    assert!(
        amps(1.0, Source::Alt1, &t) == Band::Yellow && amps(0.0, Source::Alt2, &t) == Band::White
    );
    t.update(9.9, 2700.0, UNAVAILABLE, 0.0, -5.0, 0.0);
    assert!(amps(-5.0, bat, &t) == Band::White);
    assert!(amps(UNAVAILABLE, Source::Alt1, &t) == Band::Invalid);
    t.update(0.1, 2700.0, 0.0, 0.0, -5.0, 0.0);
    assert!(amps(-5.0, bat, &t) == Band::Yellow && amps(0.0, Source::Alt1, &t) == Band::White);
    t.update(10.0, 2700.0, 0.0, 1.0, -4.0, 0.0);
    assert!(amps(1.0, Source::Alt2, &t) == Band::Yellow && amps(-4.0, bat, &t) == Band::Green);
    t.update(UNAVAILABLE, 2700.0, 0.0, 1.0, -5.0, 0.0);
    assert!(amps(1.0, Source::Alt2, &t) == Band::White && amps(-5.0, bat, &t) == Band::White);
    // AMM 5-30: a lightly loaded ALT 1 on a healthy bus raises no message.
    // ALT 2 has no voltage condition.
    t.reset();
    t.update(25.0, 2700.0, 1.0, 1.0, 0.0, 27.7);
    assert!(
        amps(1.0, Source::Alt1, &t) == Band::White && amps(1.0, Source::Alt2, &t) == Band::Yellow
    );
    t.update(19.0, 2700.0, 1.0, 1.0, 0.0, 26.9);
    assert!(amps(1.0, Source::Alt1, &t) == Band::White);
    t.update(1.0, 2700.0, 1.0, 1.0, 0.0, 26.9);
    assert!(amps(1.0, Source::Alt1, &t) == Band::Yellow);
    t.update(1.0, 2700.0, 1.0, 1.0, 0.0, 27.0);
    assert!(amps(1.0, Source::Alt1, &t) == Band::White);
}

#[test]
fn fuel() {
    let top = FLOW_SCALE.green_high;
    const { assert!(FLOW_SCALE.high == 25.0 && TANK_SCALE.high == 28.0) };
    assert!(flow(21.0, top) == Band::Green && flow(22.0, top) == Band::White);
    assert!(flow(16.0, 16.0) == Band::Green && flow(16.1, 16.0) == Band::White);
    assert!(flow(UNAVAILABLE, top) == Band::Invalid && flow(10.0, UNAVAILABLE) == Band::Invalid);
    assert!(tank(0.0) == Band::Red && tank(9.9) == Band::Yellow && tank(10.0) == Band::Green);
    assert!(tank_alert(0.9, 15.0) == Band::Red && tank_alert(8.0, 9.0) == Band::White);
    assert!(tank_alert(8.0, 8.0) == Band::Yellow && tank_alert(8.2, 8.0) == Band::Normal);
    assert!(totalizer(6.9) == Band::Red && totalizer(7.0) == Band::Yellow);
    assert!(totalizer(10.0) == Band::Yellow && totalizer(10.1) == Band::Green);
    assert!(fuel_total(20.0, 4.0, 2.0) == Band::Red && fuel_total(6.0, 10.0, 10.0) == Band::Red);
    assert!(
        fuel_total(20.0, 5.0, 5.0) == Band::Yellow && fuel_total(8.0, 10.0, 10.0) == Band::Yellow
    );
    assert!(fuel_total(UNAVAILABLE, 1.0, 1.0) == Band::Red);
    assert!(fuel_total(UNAVAILABLE, UNAVAILABLE, 1.0) == Band::Invalid);
}
