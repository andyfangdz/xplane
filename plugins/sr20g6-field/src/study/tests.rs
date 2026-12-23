use super::window::{fixed, signed};
use super::*;
use crate::{
    board::Board,
    commands::{Action, Commands},
    runtime::testing::runtime,
    sim::fake::FakeSim,
};
use sr20g6_core::braking::Phase;
use sr20g6_core::elec::Breaker;
use sr20g6_ui::{
    page::{Block, Page, Text, Tone, text},
    view::Action as Ui,
};
use std::rc::Rc;

fn drawn(rt: &mut Runtime, tab: i32) -> Page {
    rt.study.tab = tab;
    page(rt)
}

/// The rows of the page's tables, in order.
fn tables(page: &Page) -> Vec<Vec<Vec<Text>>> {
    page.body
        .iter()
        .filter_map(|block| match block {
            Block::Table { header, rows } => {
                let mut all = Vec::new();
                if !header.is_empty() {
                    all.push(header.clone());
                }
                all.extend(rows.iter().cloned());
                Some(all)
            }
            _ => None,
        })
        .collect()
}

fn cell(page: &Page, table: usize, row: usize, column: usize) -> String {
    tables(page)[table][row][column].text.clone()
}

/// A parked aircraft with the engine stopped and the plugin active.
fn parked() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = runtime();
    rt.flight.matched = 1.0;
    rt.flight.active = 1.0;
    rt.flight.have_sample = true;
    rt.flight.park = 1.0;
    rt.flight.fuel_gal = [20.0, 21.5];
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 1);
    (rt, sim)
}

/// An aircraft running on the ground with power and the displays up.
fn running() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = parked();
    start(&mut rt, &mut Board::default(), &mut Commands::default());
    rt.flight.park = 0.0;
    rt.flight.running = 1.0;
    rt.flight.rpm = 2500.0;
    rt.flight.map_inhg = 24.25;
    rt.flight.gph = 10.0;
    rt.flight.fuel_pressure = 25.0;
    rt.flight.oil_f = 180.0;
    rt.flight.lb = 2900.0;
    rt.electrics.bound = true;
    rt.electrics.ready = 1.0;
    rt.electrics.volts = [28.0, 28.1, 27.5];
    rt.electrics.amps = [12.0, -3.0, 0.0];
    rt.electrics.battery_amps = [1.25, 0.0];
    rt.electrics.charge_pct = [97.0, 100.0];
    rt.electrics.reserve_min = [-1.0, 42.0];
    rt.electrics.switches.bind(&*sim);
    rt.eis.registered = 1.0;
    rt.eis.oil_psi = 60.0;
    rt.eis.standby_baro.bind(&*sim);
    (rt, sim)
}

#[test]
fn printf_numbers() {
    assert_eq!(fixed(1.25, 1), "1.2");
    assert_eq!(fixed(0.5, 0), "0");
    assert_eq!(fixed(2.5, 0), "2");
    assert_eq!(fixed(1.005, 2), "1.00");
    assert_eq!(fixed(-0.0, 0), "-0");
    assert_eq!(fixed(f64::NAN, 1), "nan");
    assert_eq!(fixed(-f64::NAN, 0), "-nan(ind)");
    assert_eq!(fixed(f64::INFINITY, 1), "inf");
    assert_eq!(fixed(f64::NEG_INFINITY, 1), "-inf");
    assert_eq!(signed(0.0, 0), "+0");
    assert_eq!(signed(-0.4, 0), "-0");
    assert_eq!(signed(12.0, 1), "+12.0");
    assert_eq!(signed(f64::NAN, 0), "+nan");
}

#[test]
fn start_lists_values_and_commands() {
    let (mut rt, _sim) = runtime();
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(start(&mut rt, &mut board, &mut commands));
    // 46 Systems values, then the crew alerting system's.
    let test_values = ["ann_test", "ann_test_chimes", "ann_test_played"];
    assert_eq!(board.len(), 46 + 18 + crate::cas::LINES + test_values.len());
    for key in test_values {
        assert_eq!(board.read(&rt, key), Some(0.));
    }
    assert_eq!(board.entries()[0].key, "accessory_connected");
    assert_eq!(board.entries()[45].key, "oil_25_seconds");
    assert_eq!(board.read(&rt, "accessory_connected"), Some(1.0));
    assert_eq!(board.read(&rt, "oil_25_seconds"), Some(-1.0));
    assert_eq!(commands.entries.len(), 32);
    assert_eq!(
        commands.entries[31].action,
        Action::Study(crate::cas::BUTTON)
    );
    for (i, entry) in commands.entries.iter().take(31).enumerate() {
        assert_eq!(entry.action, Action::Study(i));
        assert_eq!(entry.menu, i < 4 || i == 21 || i == 22, "{}", entry.key);
        assert_eq!(entry.key, BUTTONS[i].0);
    }
    assert_eq!(commands.entries[21].key, "braking");
    assert_eq!(commands.entries[25].key, "accessory");
    assert_eq!(commands.entries[26].key, "vent_panel");
    assert_eq!(commands.entries[30].key, "vent_recirc");
    assert!(rt.study.gps_scale.bound() && rt.study.supplemental.bound());
    // A second start finds the names taken.
    assert!(!start(&mut rt, &mut board, &mut commands));
}

#[test]
fn tabs_show_cold_and_running() {
    let (mut rt, _sim) = runtime();
    for tab in 0..6 {
        let shown = drawn(&mut rt, tab);
        assert!(shown.has("Waiting for an active Field Edition flight."));
        assert_eq!(shown.tabs, TABS);
        assert_eq!(shown.tab, tab as usize);
    }
    // Sampled but cold and dark: every tab shows.
    let (mut rt, _sim) = parked();
    for tab in 0..6 {
        let shown = drawn(&mut rt, tab);
        assert!(!shown.has("Waiting for an active Field Edition flight."));
    }
    let shown = drawn(&mut rt, PANEL);
    assert!(shown.has("Electrical data unavailable"));
    let shown = drawn(&mut rt, BRAKING);
    assert!(shown.has("LANDING ROLL     /     STANDBY"));
    assert!(shown.has("No completed landing."));
    let shown = drawn(&mut rt, ALERTS);
    assert!(shown.has("Brake    estimate  nan F"));
    // Unpowered: the crew alerting list is empty.
    assert!(shown.has("No messages"));
    assert!(shown.has("Extra load   M1 0.0 A    M2 0.0 A"));

    let (mut rt, _sim) = running();
    let shown = drawn(&mut rt, RAMP);
    assert!(shown.has("FUEL SAMPLES      /      Left  20.0 US gal     Right  21.5 US gal"));
    assert_eq!(
        shown.tone_of("Unpause with the aircraft stationary and the propeller stopped."),
        Some(Tone::Amber)
    );
    // Not parked: the walkaround items are refused and shown disabled.
    for id in 4..=12 {
        assert!(!shown.control(id).unwrap().enabled, "{id}");
    }
    let shown = drawn(&mut rt, PANEL);
    assert_eq!(cell(&shown, 0, 0, 0), "M BUS 1   28.0 V   0 A");
    assert_eq!(cell(&shown, 0, 1, 1), "ALT 2   -3 A   OFF");
    assert_eq!(cell(&shown, 0, 2, 0), "BAT 1   +1.2 A   97%");
    assert_eq!(cell(&shown, 0, 3, 0), "Relay open");
    assert_eq!(cell(&shown, 0, 3, 1), "Relay open   ~42 min");
    assert!(shown.has("ALT 1 overvolt") && shown.has("FUEL FLOW SENSOR"));
    assert!(shown.has("All circuit breakers in"));
    assert!(shown.has("Fuel difference   0.0 gal    "));
    assert!(shown.has("Low fuel     Left  --       Right  --       Total  --"));
    assert!(shown.controls().iter().all(|c| c.enabled));
    let shown = drawn(&mut rt, MODES);
    assert!(shown.has("NATIVE FLIGHT GUIDANCE     /     2900 lb"));
    assert!(shown.has("GPS 1   ---      GPS 2   ---"));
    assert_eq!(shown.tone_of("CDI   OCN     GPS   FLAG"), Some(Tone::Grey));
    for n in 0..2 {
        let id = window::FAULT + crate::electrics::Fault::Gps1 as u32 + n;
        assert!(shown.control(id).unwrap().enabled);
        apply(&mut rt, Ui::Press(id));
        assert!(page(&rt).control(id).unwrap().selected);
        assert!(drawn(&mut rt, PANEL).control(id).is_none());
        drawn(&mut rt, MODES);
        apply(&mut rt, Ui::Press(id));
        assert!(!page(&rt).control(id).unwrap().selected);
    }
    assert!(shown.has("Servos   OFF"));
    let shown = drawn(&mut rt, ENGINE);
    assert!(shown.has("IO-390     /     LIVE"));
    assert!(shown.has("2500 RPM      24.2 inHg      10.0 GPH      25.0 psi fuel"));
    assert!(shown.has("Indicated oil   60.0 psi     180 F       Boost   OFF       Key   0"));
    assert!(shown.has("ALT 1   OFF     ALT 2   OFF       Batteries   OFF / OFF"));
    assert!(shown.has("Oil supply  100%      Governor fault  --     Power loss  0.0%"));
    let intake = shown.control(13).unwrap();
    assert_eq!(
        intake.name[0],
        text("Simulate restricted intake", Tone::Cyan)
    );
    assert_eq!(intake.state, Some(text("Intake normal", Tone::Grey)));
    let shown = drawn(&mut rt, ALERTS);
    assert!(shown.has("Blower  0 / 3    Heat  0%    A/C  OFF    Controls off"));
    assert_eq!(
        shown.control(25).unwrap().name[0].text,
        "12V device   36 W connected"
    );
    assert!(shown.has("0.00 inHg"));
    assert!(shown.has("Floor valve  closed     Windshield valve  closed"));
    assert!(shown.control(window::OUTLET).unwrap().selected);
    assert!(shown.control(window::BARO_SYNC).unwrap().enabled);
}

#[test]
fn guidance_history_and_open_breakers() {
    let (mut rt, sim) = running();
    sim.set_int("sim/cockpit2/autopilot/flight_director_mode", 0, 2);
    sim.set_int("sim/cockpit2/autopilot/heading_mode", 0, 13);
    sim.set_int("sim/cockpit2/autopilot/altitude_mode", 0, 6);
    for _ in 0..75 {
        step(&mut rt, 1.0);
    }
    sim.set_int("sim/cockpit2/autopilot/heading_mode", 0, 1);
    step(&mut rt, 1.0);
    assert_eq!(rt.study.transitions, 2.0);
    let shown = drawn(&mut rt, MODES);
    // Table 0 is the channel states, table 1 the mode changes.
    assert_eq!(cell(&shown, 1, 0, 2), "Lateral");
    assert_eq!(cell(&shown, 1, 1, 0), "01:16");
    assert_eq!(cell(&shown, 1, 1, 2), "HDG");
    assert_eq!(tables(&shown)[1][1][0].tone, Tone::Green);
    assert_eq!(cell(&shown, 1, 2, 0), "00:01");
    assert_eq!(cell(&shown, 1, 2, 2), "GPSS");
    assert_eq!(cell(&shown, 1, 2, 3), "ALT");
    assert_eq!(cell(&shown, 1, 2, 1), "FD + AP");
    assert_eq!(tables(&shown)[1][2][0].tone, Tone::White);
    let vo = sr20g6_core::wb::maneuver_kias(2900.0);
    assert!(shown.has(&format!("Maneuver   {vo:.1}")));
    rt.study.glide = 0.0;
    assert_eq!(
        drawn(&mut rt, MODES).tone_of("Clean glide   ---"),
        Some(Tone::Grey)
    );

    rt.electrics.open_count = 1.0;
    rt.electrics.open[Breaker::Pitot as usize] = 2.0;
    let shown = drawn(&mut rt, PANEL);
    let label = sr20g6_core::elec::BREAKERS[Breaker::Pitot as usize].label;
    assert_eq!(
        shown.tone_of(&format!("Open:   {label}")),
        Some(Tone::Amber)
    );
}

fn press(rt: &mut Runtime, id: u32) {
    apply(rt, Ui::Press(id));
}

#[test]
fn controls_select_tabs_and_operate() {
    let (mut rt, sim) = parked();
    apply(&mut rt, Ui::Tab(ENGINE as usize));
    assert_eq!(rt.study.tab, ENGINE);
    apply(&mut rt, Ui::Tab(ALERTS as usize));
    assert_eq!(rt.study.tab, ALERTS);
    apply(&mut rt, Ui::Tab(6));
    assert_eq!(rt.study.tab, ALERTS);

    // Walkaround: a drain, the gascolator, the dipstick, door, chocks.
    apply(&mut rt, Ui::Tab(RAMP as usize));
    let shown = page(&rt);
    for id in 4..=12 {
        assert!(shown.control(id).unwrap().enabled, "{id}");
    }
    rt.study.water.bind(&*sim);
    press(&mut rt, 5);
    assert_eq!(rt.study.cups[1], 1);
    assert_eq!(rt.study.samples, 1.0);
    assert_eq!(
        page(&rt).control(5).unwrap().state,
        Some(text("CLEAR", Tone::Green))
    );
    press(&mut rt, 8);
    assert_eq!(rt.study.draining, 4);
    // A gascolator sample in progress is not restarted.
    assert!(!page(&rt).control(8).unwrap().enabled);
    press(&mut rt, 9);
    assert_eq!(rt.study.dipstick, 1.0);
    let dipstick = page(&rt).control(9).unwrap().clone();
    assert!(dipstick.name[1].text.ends_with(" qt"));
    assert_eq!(dipstick.state.unwrap().text, "Reseat dipstick");
    press(&mut rt, 10);
    press(&mut rt, 11);
    press(&mut rt, 12);
    assert_eq!(
        *sim.pressed.borrow(),
        [
            "sim/flight_controls/door_toggle_3",
            "sim/flight_controls/toggle_chocks"
        ]
    );
    assert_eq!(rt.study.inspection, 1.0);
    assert!(page(&rt).has("Stall sensor"));
    // A right click does nothing in this window.
    apply(&mut rt, Ui::Secondary(4));
    assert_eq!(rt.study.cups[0], 0);

    // Alerts: accessory, tests, outlet, standby baro; nothing while paused.
    apply(&mut rt, Ui::Tab(ALERTS as usize));
    press(&mut rt, 25);
    assert_eq!(rt.study.socket, 0.0);
    press(&mut rt, 24);
    press(&mut rt, 23);
    assert_eq!((rt.study.brake_test, rt.study.co_test), (1.0, 1.0));
    press(&mut rt, window::OUTLET + 3);
    assert_eq!(rt.study.cabin.outlet, 0);
    rt.electrics.ready = 1.0;
    rt.electrics.model.fed[Breaker::CabinAir.index()] = true;
    cabin::sample(&mut rt);
    press(&mut rt, window::OUTLET + 3);
    assert_eq!(rt.study.cabin.outlet, 3);
    // Without the displays or power the barometer buttons are refused.
    assert!(!page(&rt).control(window::BARO_SYNC).unwrap().enabled);
    rt.eis.last_baro = 29.92;
    press(&mut rt, window::BARO_SYNC);
    assert_eq!(rt.eis.last_baro, 29.92);
    rt.eis.registered = 1.0;
    rt.electrics.volts[2] = 28.0;
    assert!(page(&rt).control(window::BARO_SYNC).unwrap().enabled);
    press(&mut rt, window::BARO_SYNC);
    assert!(rt.eis.last_baro.is_nan());
    press(&mut rt, window::BARO_DOWN);
    assert_eq!(
        sim.pressed.borrow().last().unwrap(),
        "sim/instruments/barometer_stby_down"
    );
    press(&mut rt, window::BARO_UP);
    assert_eq!(
        sim.pressed.borrow().last().unwrap(),
        "sim/instruments/barometer_stby_up"
    );
    sim.set_int("sim/time/paused", 0, 1);
    assert!(page(&rt).controls().iter().all(|c| !c.enabled));
    press(&mut rt, 25);
    press(&mut rt, window::OUTLET);
    assert_eq!((rt.study.socket, rt.study.cabin.outlet), (0.0, 3));
    sim.set_int("sim/time/paused", 0, 0);

    // Electrical: a practice fault and the reset button.
    apply(&mut rt, Ui::Tab(PANEL as usize));
    press(&mut rt, window::FAULT + 2);
    assert_eq!(rt.electrics.fault[2], 1.0);
    press(&mut rt, window::FAULT + 2);
    assert_eq!(rt.electrics.fault[2], 0.0);
    rt.flight.restricted = 1.0;
    press(&mut rt, window::RESET);
    assert_eq!(
        (rt.study.co_test, rt.study.brake_test, rt.flight.restricted),
        (0.0, 0.0, 0.0)
    );
    press(&mut rt, window::BREAKER_WINDOW);
    assert!(sim.window_visible(Window::Breakers));
    // Paused, the electrical controls are refused too.
    sim.set_int("sim/time/paused", 0, 1);
    press(&mut rt, window::FAULT);
    assert_eq!(rt.electrics.fault[0], 0.0);
    sim.set_int("sim/time/paused", 0, 0);

    // Start tab: the intake blockage needs the aircraft's knob.
    apply(&mut rt, Ui::Tab(ENGINE as usize));
    sim.missing
        .borrow_mut()
        .push("laminar/sr22/alt_air_pull".to_owned());
    press(&mut rt, 13);
    assert_eq!(rt.flight.restricted, 0.0);
    sim.missing.borrow_mut().clear();
    press(&mut rt, 13);
    assert_eq!(rt.flight.restricted, 1.0);
    let intake = page(&rt).control(13).unwrap().clone();
    assert_eq!(
        intake.name[0],
        text("Clear intake restriction", Tone::Amber)
    );
    assert_eq!(intake.state, Some(text("Test selected", Tone::Amber)));
    press(&mut rt, 13);
    assert_eq!(rt.flight.restricted, 0.0);
}

#[test]
fn commands_show_tabs_and_need_a_parked_aircraft() {
    let (mut rt, sim) = parked();
    dispatch(&mut rt, 22);
    assert_eq!(rt.study.tab, ALERTS);
    assert!(sim.window_visible(Window::Systems));
    dispatch(&mut rt, 22);
    assert!(!sim.window_visible(Window::Systems));
    dispatch(&mut rt, 21);
    assert_eq!(rt.study.tab, BRAKING);
    assert!(sim.window_visible(Window::Systems));
    dispatch(&mut rt, 1);
    assert_eq!(rt.study.tab, PANEL);
    assert!(sim.window_visible(Window::Systems));

    sim.show_window(Window::Systems, false);
    dispatch(&mut rt, 19);
    assert_eq!(rt.study.tab, RAMP);
    assert!(sim.window_visible(Window::Systems));
    assert_eq!(rt.study.dipstick, 1.0);
    dispatch(&mut rt, 20);
    assert_eq!(rt.study.inspection, 1.0);

    // A turning propeller refuses the ramp items.
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 1.0);
    dispatch(&mut rt, 9);
    assert_eq!(rt.study.dipstick, 1.0);
    sim.set_float("sim/flightmodel/engine/ENGN_tacrad", 0, 0.0);
    dispatch(&mut rt, 9);
    assert_eq!(rt.study.dipstick, 0.0);

    // Another aircraft refuses everything.
    sim.with("sim/aircraft/view/acf_ICAO", |value| {
        value.b = b"C172".to_vec()
    });
    dispatch(&mut rt, 25);
    assert_eq!(rt.study.socket, 1.0);
}

#[test]
fn counts_a_single_frame_return_without_counting_a_wheel_transfer() {
    let (mut rt, sim) = running();
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 35.);
    sim.set_float("sim/flightmodel/position/local_vy", 0, 0.2);
    sim.set_float("sim/flightmodel2/gear/tire_vertical_force_n_mtr", 2, 13.);
    sim.set_float("sim/flightmodel2/gear/total_deflection_rate", 2, -0.04);
    let mut sample = |wheels: [i32; 3]| {
        for (i, value) in wheels.into_iter().enumerate() {
            sim.set_int("sim/flightmodel2/gear/on_ground", i, value);
        }
        wheel_sample(&mut rt, 0.02);
        (rt.study.wheels_off, rt.study.mains_off)
    };
    sim.set_float("sim/flightmodel/forces/fnrml_gear", 0, 8600.);
    assert_eq!(sample([1, 1, 1]), (0.0, 0.0));
    assert_eq!(sample([1, 0, 1]), (0.0, 0.0));
    assert_eq!(sample([1, 1, 0]), (0.0, 0.0));
    assert_eq!(sample([1, 0, 0]), (0.0, 1.0));
    assert_eq!(sample([0, 0, 0]), (1.0, 1.0));
    sim.set_float("sim/flightmodel/forces/fnrml_gear", 0, 13.);
    assert_eq!(sample([0, 0, 1]), (1.0, 1.0));
    assert_eq!(sample([0, 0, 0]), (2.0, 2.0));
    assert_eq!(sample([0, 0, 0]), (2.0, 2.0));
    assert!(
        !sim.logged
            .borrow()
            .iter()
            .any(|s| s.contains("[SR20 wheels]"))
    );
    for _ in 0..30 {
        assert_eq!(sample([0, 0, 0]), (2., 2.));
    }
    let logs = sim.logged.borrow();
    let frame = logs
        .iter()
        .find(|s| s.contains("[SR20 wheels] t=0.020000 "))
        .unwrap();
    for value in [
        "ground=[0, 0, 1]",
        "gear_N=13.000",
        "vy_mps=0.20000",
        "13.000]",
        "-0.04000]",
    ] {
        assert!(frame.contains(value), "{frame}");
    }
    assert_eq!(rt.study.contact_s, 0.02);
    assert_eq!(rt.study.contact_peak_n, 13.);
}

#[test]
fn step_drives_recorder_alerts_and_loads() {
    let (mut rt, sim) = running();
    // Airborne above 50 kt for three seconds arms the recorder.
    sim.set_int("sim/flightmodel/failures/onground_any", 0, 0);
    sim.set_float("sim/flightmodel/position/groundspeed", 0, 40.0);
    for _ in 0..16 {
        step(&mut rt, 0.2);
    }
    assert_eq!(rt.study.recorder.phase, Phase::Armed);
    assert_eq!(rt.study.brake_phase, 1.0);
    assert!(drawn(&mut rt, BRAKING).has("LANDING ROLL     /     ARMED"));

    // Alerts follow the parking brake and the CO test.
    sim.set_float("sim/flightmodel/controls/parkbrake", 0, 1.0);
    rt.study.co_test = 1.0;
    // The pilot display is on, so the crew alerting system shows them.
    rt.electrics.ready = 1.0;
    rt.electrics.model.fed[sr20g6_core::elec::Breaker::PfdA.index()] = true;
    step(&mut rt, 0.2);
    assert!(rt.study.online);
    assert_eq!(rt.study.alerts.park, 2.0);
    assert_eq!(rt.study.alerts.co, 3.0);
    // The window lists the crew alerting system's messages, warnings first.
    let shown = drawn(&mut rt, ALERTS);
    let rows = &tables(&shown)[0];
    let row = |name: &str| {
        rows.iter()
            .position(|r| r[0].text == name)
            .unwrap_or_else(|| panic!("{name} in {rows:?}"))
    };
    assert_eq!(rows[row("PARK BRAKE")][1], text("CAUTION", Tone::Amber));
    assert_eq!(rows[row("CO LVL HIGH")][1], text("WARNING", Tone::Red));
    assert_eq!(rows[row("CO LVL HIGH")][0], text("CO LVL HIGH", Tone::Red));
    assert!(row("CO LVL HIGH") < row("PARK BRAKE"));
    assert_eq!(
        shown.control(23).unwrap().name[0],
        text("CO    TEST   60 ppm", Tone::Amber)
    );

    // The displays and the accessory load main bus 1.
    let load = sim.value("sim/cockpit2/electrical/plugin_bus_load_amps").f[0];
    assert_eq!(load, ((25.2 + 36.0) / 28.0) as f32);
    assert_eq!(rt.study.added[0], f64::from(load));
    // A value someone else put in the slot is left alone.
    sim.set_float("sim/cockpit2/electrical/plugin_bus_load_amps", 0, 5.0);
    step(&mut rt, 0.2);
    assert_eq!(rt.study.added[0], 0.0);
    assert_eq!(
        sim.value("sim/cockpit2/electrical/plugin_bus_load_amps").f[0],
        5.0
    );

    // Without wheel data the recorder stops.
    sim.missing
        .borrow_mut()
        .push("sim/flightmodel2/gear/tire_skid_ratio".to_owned());
    rt.study.skid.bind(&*sim);
    step(&mut rt, 0.2);
    assert_eq!(rt.study.brake_phase, -1.0);
    assert!(drawn(&mut rt, BRAKING).has("LANDING ROLL     /     NO WHEEL DATA"));
}

#[test]
fn gascolator_and_magneto_check() {
    let (mut rt, sim) = parked();
    start(&mut rt, &mut Board::default(), &mut Commands::default());
    dispatch(&mut rt, 8);
    assert_eq!(rt.study.draining, 4);
    step(&mut rt, 1.0);
    assert_eq!(
        drawn(&mut rt, RAMP).control(8).unwrap().state,
        Some(text("2.0 s", Tone::Amber))
    );
    step(&mut rt, 2.0);
    assert_eq!(rt.study.draining, -1);
    assert_eq!(rt.study.cups[4], 1);

    // Run-up: both magnetos, then the left one.
    rt.flight.park = 0.0;
    rt.flight.running = 1.0;
    rt.flight.rpm = 1800.0;
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 3);
    for _ in 0..21 {
        step(&mut rt, 0.1);
    }
    assert_eq!(rt.study.eng.both, 1800.0);
    sim.set_int("sim/cockpit2/engine/actuators/ignition_key", 0, 2);
    rt.flight.rpm = 1700.0;
    for _ in 0..40 {
        step(&mut rt, 0.1);
    }
    assert!(rt.study.eng.measured[0]);
    let shown = drawn(&mut rt, ENGINE);
    let magnetos = &tables(&shown)[0][0];
    let texts: Vec<_> = magnetos.iter().map(|t| t.text.as_str()).collect();
    assert_eq!(
        texts,
        ["Both   1800 RPM", "Left drop", "100", "Right drop", "---"]
    );
    assert_eq!(magnetos[4].tone, Tone::Grey);
    assert!(shown.has("Prestart peaks   0.00 GPH     0.0 psi fuel"));
    assert!(shown.has("Oil pressure rise   ---"));
}

const FAN: &str = "laminar/sr22/climate_fan_speed";
const MIX: &str = "laminar/sr22/temp_control";
const COLD: &str = "sim/cockpit2/pressurization/actuators/air_cond_on";
const DIMMER: &str = "sim/cockpit2/electrical/instrument_brightness_ratio_auto";

fn cabin_rig() -> (Runtime, Rc<FakeSim>, Board) {
    let (mut rt, sim) = running();
    let mut board = Board::default();
    electrics::start(&mut rt, &mut Board::default(), &mut Commands::default());
    assert!(cabin::publish(&mut board));
    rt.electrics.ready = 1.0;
    for cb in [
        Breaker::AcCond,
        Breaker::AcCompr,
        Breaker::CabinAir,
        Breaker::CabinFan,
    ] {
        rt.electrics.model.fed[cb.index()] = true;
    }
    rt.study.tab = ALERTS;
    sim.set_float(FAN, 0, 3.0);
    sim.set_float(DIMMER, 4, 0.625);
    (rt, sim, board)
}

#[test]
fn ventilation_commands_and_window_drive_the_same_two_valves() {
    let (mut rt, sim, board) = cabin_rig();
    let lamps = [
        "vent_panel_lamp",
        "vent_feet_lamp",
        "vent_split_lamp",
        "vent_defrost_lamp",
    ];
    for i in [1, 3, 0, 2] {
        dispatch(&mut rt, 26 + i);
        for (k, lamp) in lamps.iter().enumerate() {
            assert_eq!(
                board.read(&rt, lamp),
                Some(if k == i { 0.625 } else { 0.0 })
            );
        }
        assert_eq!(
            board.read(&rt, "cabin_floor_open"),
            Some(crate::flight::num(i == 1 || i == 2))
        );
        assert_eq!(
            board.read(&rt, "cabin_defrost_open"),
            Some(crate::flight::num(i >= 2))
        );
        let id = window::OUTLET + i as u32;
        assert!(page(&rt).control(id).unwrap().selected);
        press(&mut rt, window::OUTLET);
        assert_eq!(rt.study.cabin.outlet, 0);
        press(&mut rt, id);
        assert_eq!(board.read(&rt, "cabin_outlet"), Some(i as f64));
    }
    assert!(page(&rt).has("Floor valve  open     Windshield valve  open"));
    sim.set_float(DIMMER, 4, 0.0);
    cabin::sample(&mut rt);
    assert_eq!(board.read(&rt, "vent_split_lamp"), Some(0.0));
    assert_eq!(rt.study.cabin.outlet, 2);
    sim.set_float(DIMMER, 4, 1.0);
    for breaker in [Breaker::CabinFan, Breaker::CabinAir] {
        rt.electrics.model.fed[breaker.index()] = false;
        dispatch(&mut rt, 29);
        assert_eq!(rt.study.cabin.blower, 0.0);
        assert_eq!(
            board.read(&rt, "vent_defrost_lamp"),
            Some(crate::flight::num(breaker == Breaker::CabinFan))
        );
        rt.electrics.model.fed[breaker.index()] = true;
        if breaker == Breaker::CabinFan {
            dispatch(&mut rt, 28);
        }
    }
    assert_eq!(rt.study.cabin.outlet, 2);
    assert!(!page(&rt).control(window::OUTLET).unwrap().enabled);
}

#[test]
fn cabin_fresh_air_heat_and_cooling_are_interlocked() {
    let (mut rt, sim, board) = cabin_rig();
    sim.set_float(MIX, 0, 0.75);
    for fan in 0..=3 {
        sim.set_float(FAN, 0, fan as f32);
        dispatch(&mut rt, 30);
        let c = &rt.study.cabin;
        assert_eq!(c.blower, f64::from(fan));
        assert!(!c.recirc && !c.ac);
        assert_eq!(c.hot, if fan == 0 { 0.0 } else { 0.75 });
    }
    sim.set_int(COLD, 0, 1);
    dispatch(&mut rt, 30);
    assert_eq!(rt.study.cabin.hot, 0.0);
    assert!(rt.study.cabin.ac && !rt.study.cabin.recirc);
    assert_eq!(board.read(&rt, "vent_ac_lamp"), Some(0.625));
    sim.set_float(MIX, 0, 0.0);
    dispatch(&mut rt, 30);
    assert_eq!(board.read(&rt, "vent_recirc_lamp"), Some(0.625));
    assert!(page(&rt).control(window::RECIRC).unwrap().selected);
    press(&mut rt, window::RECIRC);
    assert!(!rt.study.cabin.recirc);
    for lose in [FAN, MIX, COLD, "engine"] {
        press(&mut rt, window::RECIRC);
        assert!(rt.study.cabin.recirc);
        match lose {
            FAN => sim.set_float(FAN, 0, 0.0),
            MIX => sim.set_float(MIX, 0, 0.025),
            COLD => sim.set_int(COLD, 0, 0),
            _ => rt.flight.running = 0.0,
        }
        cabin::sample(&mut rt);
        assert!(!rt.study.cabin.recirc && !rt.study.cabin.can_recirc);
        assert_eq!(rt.study.cabin.ac, lose == MIX);
        assert!(!page(&rt).control(window::RECIRC).unwrap().enabled);
        sim.set_float(FAN, 0, 3.0);
        sim.set_float(MIX, 0, 0.0);
        sim.set_int(COLD, 0, 1);
        rt.flight.running = 1.0;
        cabin::sample(&mut rt);
        assert!(rt.study.cabin.can_recirc && !rt.study.cabin.recirc);
    }
    for key in [FAN, MIX, COLD, DIMMER] {
        assert_eq!(sim.value(key).writes, 0);
    }
}

#[test]
fn loss_of_cooling_releases_recirculation_and_respects_external_failures() {
    let (mut rt, sim, _) = cabin_rig();
    sim.set_int(COLD, 0, 1);
    for breaker in [
        Breaker::AcCond,
        Breaker::AcCompr,
        Breaker::CabinFan,
        Breaker::CabinAir,
    ] {
        dispatch(&mut rt, 30);
        assert!(rt.study.cabin.recirc);
        rt.electrics.model.fed[breaker.index()] = false;
        cabin::sample(&mut rt);
        let c = &rt.study.cabin;
        assert!(!c.recirc && !c.ac);
        assert_eq!(
            c.blower > 0.0,
            matches!(breaker, Breaker::AcCond | Breaker::AcCompr)
        );
        rt.electrics.model.fed[breaker.index()] = true;
    }
    let hvac = "sim/operation/failures/rel_HVAC";
    sim.set_int(hvac, 0, 4);
    dispatch(&mut rt, 30);
    assert!(rt.study.cabin.recirc);
    sim.set_int(hvac, 0, 6);
    cabin::sample(&mut rt);
    assert!(!rt.study.cabin.ac && !rt.study.cabin.recirc);
    assert_eq!(sim.value(hvac).writes, 0);
}

#[test]
fn late_climate_knobs_invalid_inputs_and_blocked_commands() {
    let (mut rt, sim, board) = cabin_rig();
    sim.set_int(COLD, 0, 1);
    sim.missing
        .borrow_mut()
        .extend([FAN.to_owned(), MIX.to_owned()]);
    dispatch(&mut rt, 30);
    assert!(!rt.study.cabin.ac);
    sim.missing.borrow_mut().clear();
    sim.set_float(MIX, 0, f32::NAN);
    dispatch(&mut rt, 30);
    assert!(rt.study.cabin.ac && !rt.study.cabin.recirc);
    sim.set_float(FAN, 0, f32::NAN);
    sim.set_float(DIMMER, 4, f32::NAN);
    cabin::sample(&mut rt);
    assert!(!rt.study.cabin.ac);
    assert_eq!(board.read(&rt, "vent_panel_lamp"), Some(0.0));
    sim.set_float(FAN, 0, 1.0);
    sim.set_float(MIX, 0, 0.0);
    for key in [rt.refs.paused.name, rt.refs.replay.name] {
        sim.set_int(key, 0, 1);
        dispatch(&mut rt, 27);
        dispatch(&mut rt, 30);
        assert_eq!(rt.study.cabin.outlet, 0);
        assert!(!rt.study.cabin.recirc);
        sim.set_int(key, 0, 0);
    }
    rt.flight.active = 0.0;
    dispatch(&mut rt, 29);
    assert_eq!(rt.study.cabin.outlet, 0);
}

#[test]
fn clear_forgets_the_flight() {
    let (mut rt, sim) = running();
    step(&mut rt, 1.0);
    rt.study.co_test = 1.0;
    rt.study.dipstick = 1.0;
    rt.study.cups[2] = 2;
    rt.study.socket = 0.0;
    rt.study.alerts.park = 2.0;
    rt.flight.restricted = 1.0;
    sim.show_window(Window::Systems, true);
    assert!(rt.study.added[0] > 0.0);
    clear(&mut rt);
    assert_eq!(rt.study.added, [0.0; 2]);
    assert_eq!(
        sim.value("sim/cockpit2/electrical/plugin_bus_load_amps").f[0],
        0.0
    );
    assert_eq!(rt.study.transitions, 0.0);
    assert_eq!(rt.study.cups, [0; 5]);
    assert_eq!(rt.study.eng, Log::default());
    assert_eq!(rt.study.alerts.park, 0.0);
    assert!(rt.study.alerts.brake_f.is_nan());
    assert_eq!((rt.study.co_test, rt.study.dipstick), (0.0, 0.0));
    assert_eq!(rt.flight.restricted, 0.0);
    assert!(!rt.study.cabin.powered && !rt.study.cabin.recirc);
    assert_eq!(rt.study.cabin.blower, 0.0);
    // The accessory switch is kept.
    assert_eq!(rt.study.socket, 0.0);
    assert!(!sim.window_visible(Window::Systems));
}
