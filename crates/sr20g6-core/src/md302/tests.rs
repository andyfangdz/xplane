use super::*;

fn powered() -> Inputs {
    Inputs {
        powered: true,
        on_ground: true,
        airspeed_kt: 0.0,
    }
}

fn flying() -> Inputs {
    Inputs {
        powered: false,
        on_ground: false,
        airspeed_kt: 120.0,
    }
}

fn run(m: &mut Md302, seconds: f64, inputs: &Inputs) {
    let mut t = 0.0;
    while t < seconds - 1e-9 {
        m.step(0.1, inputs);
        t += 0.1;
    }
}

#[test]
fn a_cold_module_tests_for_five_seconds_then_shows() {
    let mut m = Md302::default();
    m.step(0.1, &Inputs::default());
    assert_eq!(m.mode, Mode::Off);
    assert!(!m.showing());
    run(&mut m, 4.8, &powered());
    assert_eq!(m.mode, Mode::Starting);
    assert!(!m.showing());
    run(&mut m, 0.4, &powered());
    assert_eq!(m.mode, Mode::Aircraft);
    assert!(m.showing() && !m.on_battery());
}

#[test]
fn a_flight_that_begins_powered_starts_running() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    assert_eq!(m.mode, Mode::Aircraft);
}

#[test]
fn loss_of_power_in_flight_runs_an_hour_on_its_battery() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    m.step(0.1, &flying());
    assert!(m.on_battery() && m.showing());
    run(&mut m, 47.0 * 60.0, &flying());
    assert!(m.showing() && !m.low_battery());
    run(&mut m, 2.0 * 60.0, &flying());
    assert!(m.showing() && m.low_battery(), "{}", m.minutes());
    run(&mut m, 11.5 * 60.0, &flying());
    assert_eq!(m.mode, Mode::Off);
    assert!(!m.showing() && m.charge == 0.0);
    // Stays dark until aircraft power returns, then tests again.
    run(&mut m, 10.0, &flying());
    assert_eq!(m.mode, Mode::Off);
    run(&mut m, 1.0, &powered());
    assert_eq!(m.mode, Mode::Starting);
}

#[test]
fn a_shortened_battery_lasts_as_long_as_it_is_told() {
    let mut m = Md302 {
        capacity_min: 2.0,
        ..Md302::default()
    };
    m.step(0.1, &powered());
    run(&mut m, 119.0, &flying());
    assert!(m.showing());
    run(&mut m, 1.5, &flying());
    assert_eq!(m.mode, Mode::Off);
}

#[test]
fn power_returning_recharges_slowly() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    run(&mut m, 30.0 * 60.0, &flying());
    let low = m.charge;
    assert!((low - 0.5).abs() < 0.01);
    run(&mut m, 60.0 * 60.0, &powered());
    assert!(m.mode == Mode::Aircraft && (m.charge - 1.0).abs() < 1e-9);
}

#[test]
fn on_the_ground_with_no_airspeed_it_counts_down_and_switches_off() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    let parked = Inputs {
        powered: false,
        on_ground: true,
        airspeed_kt: 0.0,
    };
    run(&mut m, 30.0, &parked);
    assert_eq!(m.mode, Mode::Countdown);
    assert!(m.showing() && (m.countdown_s - 30.0).abs() < 0.2);
    run(&mut m, 30.5, &parked);
    assert_eq!(m.mode, Mode::Off);

    // Answering ON keeps it running on its battery.
    let mut m = Md302::default();
    m.step(0.1, &powered());
    run(&mut m, 10.0, &parked);
    m.stay_on();
    run(&mut m, 120.0, &parked);
    assert_eq!(m.mode, Mode::Battery);
    m.power_off();
    assert_eq!(m.mode, Mode::Off);

    // A takeoff roll is not a shutdown: airspeed is sensed.
    let mut m = Md302::default();
    m.step(0.1, &powered());
    let rolling = Inputs {
        airspeed_kt: 60.0,
        ..parked
    };
    run(&mut m, 120.0, &rolling);
    assert_eq!(m.mode, Mode::Battery);
}

#[test]
fn power_off_by_hand_only_on_its_battery() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    m.power_off();
    assert_eq!(m.mode, Mode::Aircraft);
    m.stay_on();
    assert_eq!(m.mode, Mode::Aircraft);
}

#[test]
fn its_own_failure_removes_every_indication() {
    let mut m = Md302::default();
    m.step(0.1, &powered());
    m.failed = true;
    assert!(!m.showing());
    m.step(0.1, &powered());
    assert!(m.mode == Mode::Aircraft && !m.showing());
    m.failed = false;
    assert!(m.showing());
}

#[test]
fn bad_inputs_do_not_break_it() {
    let mut m = Md302::default();
    m.step(f64::NAN, &powered());
    m.step(-1.0, &flying());
    let nan = Inputs {
        airspeed_kt: f64::NAN,
        ..flying()
    };
    m.step(0.1, &nan);
    assert!(m.charge.is_finite() && m.showing());
    // An unknown airspeed on the ground counts as none.
    let ground = Inputs {
        on_ground: true,
        ..nan
    };
    m.step(0.1, &ground);
    assert_eq!(m.mode, Mode::Countdown);
}
