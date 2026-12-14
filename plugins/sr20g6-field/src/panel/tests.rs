use super::*;
use crate::{
    runtime::testing::runtime,
    sim::{Sim, fake::FakeSim},
};

/// A parked aircraft the service commands accept.
fn parked(rt: &mut Runtime, sim: &FakeSim) {
    sim.set_float("sim/flightmodel/weight/m_total", 0, 1300.0);
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    rt.flight.active = 1.0;
}

#[test]
fn start_lists_six_menu_commands() {
    let (mut rt, _sim) = runtime();
    let mut commands = Commands::default();
    assert!(start(&mut rt, &mut commands));
    assert!(rt.panel.measured_cg.bound());
    assert_eq!(commands.entries.len(), 6);
    for (index, entry) in commands.entries.iter().enumerate() {
        assert_eq!(entry.key, ACTIONS[index].0);
        assert_eq!(entry.description, ACTIONS[index].1);
        assert_eq!(entry.action, Action::Panel(index));
        assert!(entry.menu);
    }
}

#[test]
fn monitor_and_compare_switch_the_window() {
    let (mut rt, sim) = runtime();
    rt.flight.notice = "Oil topped up";
    command(&mut rt, 0);
    assert!(sim.window_visible(Window::Log));
    assert_eq!(rt.flight.notice, "");
    command(&mut rt, 5);
    assert!(sim.window_visible(Window::Log));
    assert!(rt.panel.comparing);
    command(&mut rt, 5);
    assert!(!sim.window_visible(Window::Log));
    command(&mut rt, 0);
    assert!(sim.window_visible(Window::Log));
    assert!(!rt.panel.comparing);
}

#[test]
fn top_up_and_service_need_a_parked_aircraft() {
    let (mut rt, sim) = runtime();
    rt.flight.condition.oil_qt = 5.0;
    rt.panel.comparing = true;
    command(&mut rt, 1);
    assert_eq!(
        rt.flight.notice,
        "Service unavailable. Park, stop the engine and unpause."
    );
    assert_eq!(rt.flight.condition.oil_qt, 5.0);
    assert!(!rt.panel.comparing);
    assert!(sim.window_visible(Window::Log));

    parked(&mut rt, &sim);
    command(&mut rt, 1);
    assert_eq!(rt.flight.notice, "Oil topped up");
    assert_eq!(rt.flight.condition.oil_qt, 7.0);
    assert!(rt.flight.dirty);

    rt.flight.condition.wear = 0.5;
    rt.flight.condition.inspection_hours = 3.0;
    rt.flight.condition.hours = 3.0;
    command(&mut rt, 2);
    assert_eq!(rt.flight.notice, "Service completed");
    assert_eq!(rt.flight.condition.wear, 0.0);
    assert_eq!(rt.flight.condition.inspection_hours, 0.0);

    sim.set_int("sim/time/paused", 0, 1);
    rt.flight.condition.wear = 0.5;
    command(&mut rt, 2);
    assert_eq!(rt.flight.condition.wear, 0.5);
}

#[test]
fn commands_do_nothing_in_another_aircraft() {
    let (mut rt, sim) = runtime();
    parked(&mut rt, &sim);
    *sim.aircraft.borrow_mut() = "C172.acf".into();
    rt.flight.condition.oil_qt = 5.0;
    for index in 0..ACTIONS.len() {
        command(&mut rt, index);
    }
    assert_eq!(rt.flight.condition.oil_qt, 5.0);
    assert!(!sim.window_visible(Window::Log));
    assert_eq!(rt.eis.selected, 1.0);
}

#[test]
fn toggle_eis_flips_the_selection() {
    let (mut rt, _sim) = runtime();
    command(&mut rt, 3);
    assert_eq!(rt.eis.selected, 0.0);
    command(&mut rt, 3);
    assert_eq!(rt.eis.selected, 1.0);
}

#[test]
fn the_engine_log_shows_the_condition() {
    let (mut rt, _sim) = runtime();
    rt.flight.condition.hours = 12.345;
    let shown = page(&rt);
    assert!(shown.tabs.is_empty() && shown.controls().is_empty());
    assert_eq!(shown.tone_of("Total time     12.35 h"), Some(Tone::Grey));
    assert!(shown.has("Deposits    0%"));
    assert_eq!(shown.tone_of("Monitoring suspended"), Some(Tone::Amber));
    assert!(!shown.has("CHT"));
    assert_eq!(
        shown.tone_of("Service requires a stationary aircraft and stopped engine."),
        Some(Tone::Grey)
    );

    rt.flight.active = 1.0;
    rt.flight.oat = 7.0;
    rt.flight.fpm = -350.0;
    rt.flight.cht_f = [470.0, 440.0, 400.0, 400.0];
    rt.flight.park = 1.0;
    let shown = page(&rt);
    assert_eq!(shown.tone_of("No service alerts"), Some(Tone::Green));
    let table = shown
        .body
        .iter()
        .find_map(|block| match block {
            Block::Table { header, rows } if header.len() == 6 => Some(rows.clone()),
            _ => None,
        })
        .expect("cylinder table");
    assert_eq!(table[0][0], text("CHT", Tone::Grey));
    assert_eq!(table[0][1], text("470", Tone::Red));
    assert_eq!(table[0][2], text("440", Tone::Amber));
    assert_eq!(table[0][3], text("400", Tone::White));
    assert_eq!(table[1][0], text("EGT", Tone::Grey));
    assert!(shown.has("LIVE    /    0 lb      PA 0 ft      OAT +7.0 C"));
    assert!(shown.has("0 KIAS       0 KTAS       -350 fpm       L 0.0   R 0.0 gal"));
    assert_eq!(
        shown.tone_of("Service available in Plugins > SR20 G6"),
        Some(Tone::Green)
    );
}

#[test]
fn the_comparison_waits_for_live_data() {
    let (mut rt, _sim) = runtime();
    rt.panel.comparing = true;
    let shown = page(&rt);
    assert_eq!(
        shown.tone_of("Waiting for live SR20 data"),
        Some(Tone::Amber)
    );

    rt.flight.matched = 1.0;
    rt.flight.have_sample = true;
    let shown = page(&rt);
    assert!(shown.has("No load entered"));
    assert!(shown.has("Open MFD weight and balance to import the load."));
    assert!(shown.has("Gross weight (lb)") && shown.has("Plan - sim"));
    assert!(shown.has("Best glide, flaps UP"));
}

#[test]
fn numbers_print_as_the_c_runtime_does() {
    assert_eq!(fixed(2.345, 1), "2.3");
    assert_eq!(signed(0.0, 0), "+0");
    assert_eq!(signed(-1.25, 1), "-1.2");
    assert_eq!(fixed(f64::NAN, 1), "nan");
    assert_eq!(fixed(-f64::NAN, 1), "-nan(ind)");
    assert_eq!(signed(f64::INFINITY, 0), "+inf");
    assert_eq!(fixed(f64::NEG_INFINITY, 2), "-inf");
}
