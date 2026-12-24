use super::*;
use crate::{board::Board, commands::Commands, runtime::testing};

fn started() -> (Runtime, std::rc::Rc<crate::sim::fake::FakeSim>, Board) {
    let (mut rt, sim) = testing::runtime();
    let mut board = Board::default();
    let mut commands = Commands::default();
    assert!(start(&mut rt, &mut board, &mut commands));
    assert!(commands.entries.iter().any(|c| c.key == "cas_ack"));
    (rt, sim, board)
}

#[test]
fn tone_is_short_bounded_and_not_silent() {
    let pcm = sound::double_chime();
    assert_eq!(
        pcm.len(),
        2 * (sound::SECONDS * f64::from(sound::HZ)) as usize
    );
    let samples: Vec<i16> = pcm
        .as_chunks::<2>()
        .0
        .iter()
        .map(|&b| i16::from_le_bytes(b))
        .collect();
    let peak = samples.iter().map(|s| s.unsigned_abs()).max().unwrap();
    assert!(peak > 8000 && peak < i16::MAX as u16);
    // Ends quietly: no click.
    assert!(samples.last().unwrap().unsigned_abs() < 50);
    // Two strikes: loud near 0 s and again near 0.3 s.
    let rms = |from: f64, to: f64| {
        let a = (from * f64::from(sound::HZ)) as usize;
        let b = (to * f64::from(sound::HZ)) as usize;
        let sum: f64 = samples[a..b].iter().map(|&s| f64::from(s).powi(2)).sum();
        (sum / (b - a) as f64).sqrt()
    };
    assert!(rms(0.30, 0.35) > 2.0 * rms(0.25, 0.30));
}

#[test]
fn published_values_follow_the_model_and_chimes_reach_the_simulator() {
    let (mut rt, sim, board) = started();
    // Power the displays through the model's samples.
    let s = Sample::default();
    rt.cas.cas.update(1.0, &s);
    rt.cas.cas.toggle_practice(Id::Spin);
    rt.cas.cas.practice[Id::ParkBrake.index()] = 2;
    rt.cas.cas.update(0.1, &s);
    let read = |rt: &Runtime, key: &str| board.read(rt, key).unwrap();
    assert_eq!(read(&rt, "cas_warnings"), 1.0);
    assert_eq!(read(&rt, "cas_cautions"), 1.0);
    assert_eq!(read(&rt, "cas_unacked"), 2.0);
    assert_eq!(read(&rt, "cas_softkey"), 3.0);
    assert_eq!(
        read(&rt, "cas_line_0"),
        (Id::Spin.index() + 1) as f64 + 300.0
    );
    assert_eq!(
        read(&rt, "cas_line_1"),
        (Id::ParkBrake.index() + 1) as f64 + 200.0
    );
    assert_eq!(read(&rt, "cas_line_2"), 0.0);
    assert_eq!(read(&rt, "cas_practice"), 2.0);
    assert_eq!(read(&rt, "cas_chimes"), 1.0);
    press(&mut rt);
    assert_eq!(
        read(&rt, "cas_line_1"),
        (Id::Spin.index() + 1) as f64 + 1300.0
    );
    assert_eq!(read(&rt, "cas_softkey"), 2.0);
    // Writing a message number toggles its practice fault.
    assert!(board.write(&mut rt, "cas_practice", (Id::PfdFanFail.index() + 1) as f32));
    assert_eq!(read(&rt, "cas_practice"), 3.0);
    // The plugin's step plays through the simulator: unpowered here, so
    // nothing shows and nothing plays.
    step(&mut rt, 0.1);
    assert_eq!(rt.cas.cas.lines().len(), 0);
    assert!(sim.chimes.borrow().is_empty());
}

#[test]
fn alerts_that_another_program_sounds_are_shown_but_silent() {
    for outside in [0.0, 1.0] {
        let (mut rt, sim, board) = started();
        powered(&mut rt, &sim);
        step(&mut rt, 1.0);
        sim.set_int("sim/cockpit2/switches/avionics_power_on", 0, 0);
        for _ in 0..30 {
            // It has to be repeated, or our own chimes come back.
            assert!(board.write(&mut rt, "cas_sounded_outside", outside));
            step(&mut rt, 0.1);
        }
        assert_eq!(rt.cas.cas.lines()[0].id, Id::AvionicsOff);
        let silent = outside == 1.0;
        assert_eq!(board.read(&rt, "cas_sounded_outside"), Some(outside.into()));
        assert_eq!(sim.chimes.borrow().is_empty(), silent);
        assert_eq!(board.read(&rt, "cas_played") == Some(0.0), silent);
    }
}

#[test]
fn lost_engine_data_drops_only_engine_messages() {
    let (mut rt, _sim, _board) = started();
    rt.eis.registered = 1.0;
    rt.flight.oil_f = 250.0;
    rt.study.alerts.park = 2.0;
    let s = sample(&rt);
    assert!(s.oil_f == 250.0 && s.park == 2.0);
    rt.eis.bad_gea = true;
    let s = sample(&rt);
    assert!(s.oil_f.is_nan() && s.park == 2.0 && s.cht_f.is_nan());
}

/// Displays and the fans fed, the avionics switch on, engine data valid.
fn powered(rt: &mut Runtime, sim: &crate::sim::fake::FakeSim) {
    rt.electrics.ready = 1.0;
    for b in [
        Breaker::PfdA,
        Breaker::MfdA,
        Breaker::Fan1,
        Breaker::Fan2,
        Breaker::Stall,
        Breaker::Gia1,
        Breaker::Gia2,
        Breaker::Com1,
        Breaker::Com2,
        Breaker::Xpndr,
    ] {
        rt.electrics.model.fed[b.index()] = true;
    }
    sim.set_int("sim/cockpit2/switches/avionics_power_on", 0, 1);
    rt.electrics.avionics.bind(sim);
    rt.eis.registered = 1.0;
}

#[test]
fn powered_step_shows_messages_and_plays_tones_through_the_simulator() {
    let (mut rt, sim, board) = started();
    powered(&mut rt, &sim);
    step(&mut rt, 1.0);
    assert!(rt.cas.cas.lines().is_empty(), "{:?}", rt.cas.cas.lines());
    // A real cause: the AVIONICS FAN 2 breaker loses power.
    rt.electrics.model.fed[Breaker::Fan2.index()] = false;
    step(&mut rt, 0.1);
    assert_eq!(rt.cas.cas.lines()[0].id, Id::PfdFanFail);
    assert!(sim.chimes.borrow().is_empty(), "advisories are silent");
    // The avionics switch off is a caution with one chime.
    sim.set_int("sim/cockpit2/switches/avionics_power_on", 0, 0);
    for _ in 0..30 {
        step(&mut rt, 0.1);
    }
    assert_eq!(rt.cas.cas.lines()[0].id, Id::AvionicsOff);
    let chimes = sim.chimes.borrow().clone();
    assert_eq!(chimes, vec![(sound::double_chime().len() / 2, sound::HZ)]);
    assert_eq!(board.read(&rt, "cas_played"), Some(1.0));
    assert_eq!(board.read(&rt, "cas_chimes"), Some(1.0));
    // Losing every display clears the list.
    for b in [Breaker::PfdA, Breaker::MfdA] {
        rt.electrics.model.fed[b.index()] = false;
    }
    step(&mut rt, 0.1);
    assert!(rt.cas.cas.lines().is_empty());
}

/// The pilot display showing two seen messages, and the simulator's window
/// state behind it.
fn two_seen() -> (Runtime, std::rc::Rc<crate::sim::fake::FakeSim>) {
    let (mut rt, sim, _board) = started();
    rt.flight.enabled = 1.0;
    rt.flight.matched = 1.0;
    let s = Sample {
        park: 2.0,
        alt: [2.0, 0.0],
        ..Sample::default()
    };
    rt.cas.cas.update(0.1, &s);
    assert_eq!((rt.cas.cas.lines().len(), rt.cas.cas.unacked()), (2, 0));
    rt.cas.on_pfd = true;
    rt.eis.pilot_overlay.bind(&*sim);
    (rt, sim)
}

const OVERLAY: &str = "sim/cockpit/g1000/g1000_n1_overlay";

#[test]
fn softkey_opens_and_closes_both_alerts_windows_together() {
    let (mut rt, sim) = two_seen();
    // Opening ours lets the simulator open its own window underneath.
    assert!(key(&mut rt) && rt.cas.cas.any_window());
    hold(&mut rt);
    assert!(
        rt.cas.cas.any_window(),
        "the simulator may take a frame to open its own"
    );
    sim.set_int(OVERLAY, 0, 1);
    hold(&mut rt);
    // The second press closes both.
    assert!(key(&mut rt) && !rt.cas.cas.any_window());
    sim.set_int(OVERLAY, 0, 0);
    hold(&mut rt);
    // With nothing listed the key is the simulator's alone.
    rt.cas.cas.update(1.0, &Sample::default());
    assert!(key(&mut rt) && !rt.cas.cas.any_window());
    sim.set_int(OVERLAY, 0, 1);
    hold(&mut rt);
    // A new message: one press acknowledges it and opens ours over the
    // simulator's window, which is open already.
    rt.cas.cas.toggle_practice(Id::Spin);
    rt.cas.cas.update(0.1, &Sample::default());
    assert!(!key(&mut rt) && rt.cas.cas.any_window());
    assert_eq!(rt.cas.cas.unacked(), 0);
    hold(&mut rt);
    // Another one while it is open is only acknowledged.
    rt.cas.cas.toggle_practice(Id::ParkBrake);
    rt.cas.cas.update(0.1, &Sample::default());
    assert!(!key(&mut rt) && rt.cas.cas.any_window());
    assert_eq!(rt.cas.cas.unacked(), 0);
    assert!(key(&mut rt) && !rt.cas.cas.any_window());
}

#[test]
fn a_press_takes_over_from_another_window_of_the_simulators() {
    let (mut rt, sim) = two_seen();
    sim.set_int(OVERLAY, 0, 3);
    hold(&mut rt);
    assert!(key(&mut rt) && rt.cas.cas.any_window());
    hold(&mut rt);
    assert!(
        rt.cas.cas.any_window(),
        "until the simulator has changed its own"
    );
    sim.set_int(OVERLAY, 0, 1);
    hold(&mut rt);
    assert!(rt.cas.cas.any_window() && rt.cas.under);
}

#[test]
fn another_window_of_the_simulators_takes_the_place_of_ours() {
    let (mut rt, sim) = two_seen();
    for other in [3, 0] {
        assert!(key(&mut rt));
        sim.set_int(OVERLAY, 0, 1);
        hold(&mut rt);
        assert!(rt.cas.cas.any_window());
        sim.set_int(OVERLAY, 0, other);
        hold(&mut rt);
        assert!(!rt.cas.cas.any_window() && !rt.cas.under);
    }
}

#[test]
fn acknowledge_command_works_like_the_softkey() {
    let (mut rt, sim) = two_seen();
    press(&mut rt);
    assert!(rt.cas.cas.any_window());
    let sent = sim.pressed.borrow().clone();
    assert_eq!(sent, [SOFTKEY]);
    sim.set_int(OVERLAY, 0, 1);
    press(&mut rt);
    assert!(!rt.cas.cas.any_window());
    assert_eq!(sim.pressed.borrow().len(), 2);
    // On the multifunction display alone the simulator has no such window.
    rt.cas.on_pfd = false;
    press(&mut rt);
    assert!(rt.cas.cas.any_window());
    assert_eq!(sim.pressed.borrow().len(), 2);
}

#[test]
fn fms_knob_scrolls_only_the_open_window() {
    let (mut rt, _sim) = two_seen();
    assert!(!turn(&mut rt, true, 0));
    assert!(key(&mut rt));
    assert!(turn(&mut rt, true, 0));
    assert_eq!(rt.cas.cas.cursor(), 1);
    assert!(turn(&mut rt, true, 3));
    assert_eq!(rt.cas.cas.cursor(), 0);
    rt.cas.on_pfd = false;
    assert!(!turn(&mut rt, true, 2));
    assert_eq!(rt.cas.cas.cursor(), 0);
}

#[test]
fn radio_breakers_and_receiver_failures_have_separate_message_bits() {
    let (mut rt, sim, board) = started();
    powered(&mut rt, &sim);
    rt.eis.gps1.bind(&*sim);
    let read = |rt: &Runtime, key: &str| board.read(rt, key).unwrap();
    step(&mut rt, 1.0);
    assert_eq!(read(&rt, "cas_message_active"), 0.0);
    rt.electrics.model.fed[Breaker::Xpndr.index()] = false;
    step(&mut rt, 0.1);
    assert_eq!(read(&rt, "cas_message_pending"), 64.0);
    assert_eq!(read(&rt, "cas_softkey"), 4.0);
    sim.set_int("sim/operation/failures/rel_gps", 0, 6);
    step(&mut rt, 0.1);
    // Native primary loss removes position on both displays.
    assert_eq!(read(&rt, "cas_message_active"), 73.0);
    assert_eq!(read(&rt, "cas_line_0"), 0.0);
    assert_eq!(read(&rt, "cas_chimes"), 0.0);
    rt.cas.cas.press_on(false);
    assert_eq!(read(&rt, "cas_window_mfd"), 1.0);
    assert_eq!(read(&rt, "cas_window_pfd"), 0.0);
    assert_eq!(read(&rt, "cas_message_pending"), 0.0);
    rt.electrics.model.fed[Breaker::MfdA.index()] = false;
    step(&mut rt, 0.1);
    assert_eq!(read(&rt, "cas_window"), 0.0);
    sim.set_int("sim/cockpit2/switches/avionics_power_on", 0, 0);
    step(&mut rt, 0.1);
    assert_eq!(read(&rt, "cas_message_active"), 0.0);
}
