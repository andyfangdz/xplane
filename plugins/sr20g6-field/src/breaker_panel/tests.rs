//! What the breaker window shows and what its controls do.
use super::*;
use crate::{
    board::Board,
    runtime::testing,
    sim::{Sim, fake::FakeSim},
};
use sr20g6_core::elec::Breaker;
use sr20g6_ui::view::Action as Ui;
use std::rc::Rc;

/// A flying runtime with BAT 1 on and the network solved.
fn flying_runtime() -> (Runtime, Rc<FakeSim>) {
    let (mut rt, sim) = testing::runtime();
    rt.flight.active = 1.0;
    rt.flight.matched = 1.0;
    rt.flight.have_sample = true;
    let mut board = Board::default();
    let mut commands = Commands::default();
    electrics::start(&mut rt, &mut board, &mut commands);
    sim.set_float(rt.electrics.capacity.name, 0, 240.0);
    sim.with(rt.electrics.charge.name, |v| {
        v.f[0] = 240.0;
        v.f[1] = 240.0;
    });
    sim.set_int(rt.electrics.switches.name, 0, 1);
    electrics::step(&mut rt, 0.05);
    assert!(rt.electrics.ready != 0.0);
    (rt, sim)
}

fn press(breaker: Breaker) -> Ui {
    Ui::Press(breaker.index() as u32)
}

fn short(breaker: Breaker) -> Ui {
    Ui::Secondary(breaker.index() as u32)
}

#[test]
fn command_is_listed() {
    let (mut rt, _sim) = testing::runtime();
    let mut commands = Commands::default();
    assert!(start(&mut rt, &mut commands));
    assert_eq!(commands.entries.len(), 1);
    let entry = &commands.entries[0];
    assert_eq!(
        (entry.key.as_str(), entry.description.as_str()),
        ("breakers", "Circuit breaker panel")
    );
    assert!(entry.action == Action::BreakerPanel && entry.menu);
}

#[test]
fn every_breaker_sits_in_its_handbook_slot() {
    let (rt, _sim) = flying_runtime();
    let page = page(&rt);
    let Some(Block::Controls { columns, items }) = page.body.get(2) else {
        panic!("no breaker grid: {page:?}");
    };
    assert_eq!((*columns, items.len()), (COLUMNS, COLUMNS * ROWS));
    for breaker in Breaker::ALL {
        let spec = BREAKERS[breaker.index()];
        let slot = spec.row as usize * COLUMNS + spec.column as usize;
        let control = items[slot].as_ref().expect("breaker in its slot");
        assert_eq!(control.id, breaker.index() as u32);
        assert_eq!(control.name[1].text, spec.label);
    }
    // Column 0, row 0 holds no breaker; the first box of column 0 is row 3.
    assert!(items[0].is_none());
    let conv = &items[3 * COLUMNS].as_ref().unwrap();
    assert_eq!(conv.id, Breaker::ConvLights.index() as u32);
    assert_eq!(
        items.iter().flatten().count(),
        Breaker::COUNT,
        "one control per breaker"
    );
}

#[test]
fn clicks_pull_reset_and_short_breakers() {
    let (mut rt, _sim) = flying_runtime();
    apply(&mut rt, press(Breaker::Nav));
    assert_eq!(rt.electrics.open[Breaker::Nav.index()], 1.0);
    assert_eq!(rt.electrics.open_count, 1.0);

    // A right click shorts the circuit; a feeder has no practice short and
    // does not offer one.
    apply(&mut rt, short(Breaker::Pitot));
    assert_eq!(rt.electrics.shorted[Breaker::Pitot.index()], 1.0);
    apply(&mut rt, short(Breaker::EssPower));
    assert_eq!(rt.electrics.shorted[Breaker::EssPower.index()], 0.0);
    let page = page(&rt);
    let ess = page.control(Breaker::EssPower.index() as u32).unwrap();
    assert!(!ess.secondary);
    assert!(
        page.control(Breaker::Pitot.index() as u32)
            .unwrap()
            .secondary
    );

    // The reset button pushes everything in and clears the intake blockage.
    rt.flight.restricted = 1.0;
    rt.flight.bypassed = 1.0;
    assert!(page.control(RESET).unwrap().enabled);
    apply(&mut rt, Ui::Press(RESET));
    assert_eq!(rt.electrics.open_count, 0.0);
    assert_eq!(rt.electrics.shorted[Breaker::Pitot.index()], 0.0);
    assert_eq!((rt.flight.restricted, rt.flight.bypassed), (0.0, 0.0));
}

#[test]
fn nothing_happens_while_not_flying() {
    let (mut rt, sim) = flying_runtime();
    sim.set_int(rt.refs.paused.name, 0, 1);
    apply(&mut rt, press(Breaker::Nav));
    apply(&mut rt, short(Breaker::Nav));
    assert_eq!(rt.electrics.open_count, 0.0);
    assert_eq!(rt.electrics.shorted[Breaker::Nav.index()], 0.0);
    // Paused, the panel is still shown, with its controls disabled.
    let shown = page(&rt);
    assert!(shown.controls().iter().all(|c| !c.enabled));
    assert!(shown.has("NAV LIGHTS"));
    sim.set_int(rt.refs.paused.name, 0, 0);

    rt.flight.active = 0.0;
    apply(&mut rt, press(Breaker::Nav));
    assert_eq!(rt.electrics.open_count, 0.0);
    assert!(page(&rt).controls().iter().all(|c| !c.enabled));
    rt.flight.active = 1.0;
    assert!(page(&rt).controls().iter().all(|c| c.enabled));

    *sim.aircraft.borrow_mut() = "Other.acf".to_owned();
    apply(&mut rt, press(Breaker::Nav));
    assert_eq!(rt.electrics.open_count, 0.0);
    dispatch(&mut rt);
    assert!(!sim.window_visible(Window::Breakers));
}

#[test]
fn command_toggles_and_hide_closes_the_window() {
    let (mut rt, sim) = flying_runtime();
    dispatch(&mut rt);
    assert!(sim.window_visible(Window::Breakers));
    dispatch(&mut rt);
    assert!(!sim.window_visible(Window::Breakers));
    toggle(&mut rt);
    hide(&mut rt);
    assert!(!sim.window_visible(Window::Breakers));
}

#[test]
fn the_page_shows_states_and_ratings() {
    let (mut rt, _sim) = flying_runtime();
    apply(&mut rt, press(Breaker::Pitot));
    let shown = page(&rt);
    let pitot = shown.control(Breaker::Pitot.index() as u32).unwrap();
    assert_eq!(pitot.name[1], text("PITOT HEAT", Tone::Amber));
    assert_eq!(pitot.state, Some(text("OUT", Tone::Amber)));
    assert_eq!(shown.tone_of("1 open"), Some(Tone::Amber));
    let com = shown.control(Breaker::Com1.index() as u32).unwrap();
    assert_eq!(com.state.as_ref().unwrap().text, "7.5");
    // MAIN BUS 1 is live on BAT 1: a closed breaker there has a green rating.
    let avionics = shown.control(Breaker::Avionics.index() as u32).unwrap();
    assert_eq!(avionics.state, Some(text("10", Tone::Green)));
    assert_eq!(avionics.name[0].text, "M1");
    assert_eq!(shown.controls().len(), Breaker::COUNT + 1);

    rt.flight.have_sample = false;
    let shown = page(&rt);
    assert!(shown.has("Waiting for an active Field Edition flight."));
    assert!(shown.controls().is_empty());
}
