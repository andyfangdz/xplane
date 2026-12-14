//! The circuit breaker panel as a window, laid out as POH figure 7-11.
//! The 3-D cockpit has no breaker panel to click.
use crate::{
    commands::{Action, Commands},
    electrics, engine,
    runtime::Runtime,
    sim::Window,
};
use sr20g6_core::elec::{BREAKERS, Node};
use sr20g6_ui::{
    page::{Block, Control, Page, Tone, text},
    view,
};

/// Number of breaker columns.
pub const COLUMNS: usize = 4;
/// Number of breaker rows.
pub const ROWS: usize = 15;
/// Window width when first shown.
pub const W: i32 = 760;
/// Window height when first shown.
pub const H: i32 = 620;
/// The window's title.
pub const TITLE: &str = "SR20 G6    |    Circuit breakers";
/// Id of the reset button. Breakers use their index.
pub const RESET: u32 = 1000;

/// Short bus tag drawn beside each breaker, by the bus it hangs on.
const TAG: [&str; Node::COUNT] = [
    "", "", "", "", "", "E1", "E2", "M1", "M2", "M3", "NE", "A1", "A2", "AV", "CV",
];

/// State of the breaker window.
#[derive(Clone, Debug, Default)]
pub struct State {}

/// Whether the panel acts on clicks now.
fn flying(rt: &Runtime) -> bool {
    let sim = &*rt.sim;
    rt.flight.active != 0.0
        && rt.flight.enabled != 0.0
        && rt.flight.matched != 0.0
        && rt.electrics.bound
        && rt.refs.paused.integer(sim) == 0
        && rt.refs.replay.integer(sim) == 0
        && engine::matches(rt)
}

/// List the window's command. False refuses to load.
pub fn start(_rt: &mut Runtime, commands: &mut Commands) -> bool {
    commands.add(
        "breakers",
        "Circuit breaker panel",
        Action::BreakerPanel,
        true,
    );
    true
}

/// Plugin stop.
pub fn stop(_rt: &mut Runtime) {}

/// The rating text of a closed breaker: whole amps without a decimal.
fn rating(value: f64) -> String {
    if value == value.floor() {
        format!("{value:.0}")
    } else {
        format!("{value:.1}")
    }
}

/// Whether a breaker has a practice short. The feeders have none.
fn shortable(index: usize) -> bool {
    use sr20g6_core::elec::Breaker;
    ![Breaker::EssPower, Breaker::Bat2, Breaker::Avionics]
        .into_iter()
        .any(|feeder| feeder.index() == index)
}

/// What the window shows.
pub fn page(rt: &Runtime) -> Page {
    let sim = &*rt.sim;
    let e = &rt.electrics;
    let mut body = vec![
        Block::Heading(text("CIRCUIT BREAKERS", Tone::Cyan), None),
        Block::Note(text(
            "Select to pull or reset.   Right-click shorts a circuit for practice.",
            Tone::Grey,
        )),
    ];
    if rt.flight.enabled == 0.0
        || rt.flight.matched == 0.0
        || !rt.flight.have_sample
        || rt.refs.replay.integer(sim) != 0
        || !e.bound
    {
        body.push(Block::Line(vec![text(
            "Waiting for an active Field Edition flight.",
            Tone::Amber,
        )]));
        return Page {
            body,
            ..Page::default()
        };
    }
    let enabled = flying(rt);
    let mut items = vec![None; COLUMNS * ROWS];
    for (i, breaker) in BREAKERS.iter().enumerate() {
        let state = e.open[i];
        let live = e.node_volts[breaker.bus.index()] > 9.5;
        let ink = if state == 2.0 || e.shorted[i] != 0.0 {
            Tone::Red
        } else if state == 1.0 {
            Tone::Amber
        } else if live {
            Tone::White
        } else {
            Tone::Grey
        };
        let value = if state == 2.0 {
            "TRIP".to_owned()
        } else if state == 1.0 {
            "OUT".to_owned()
        } else {
            rating(breaker.rating)
        };
        let colour = if state != 0.0 {
            ink
        } else if e.blocked[i] != 0.0 {
            Tone::Amber
        } else if live {
            Tone::Green
        } else {
            Tone::Grey
        };
        let slot = breaker.row as usize * COLUMNS + breaker.column as usize;
        if let Some(item) = items.get_mut(slot) {
            *item = Some(Control {
                id: i as u32,
                name: vec![
                    text(TAG[breaker.bus.index()], Tone::Grey),
                    text(breaker.label, ink),
                ],
                state: Some(text(value, colour)),
                enabled,
                selected: false,
                secondary: shortable(i),
            });
        }
    }
    body.push(Block::Controls {
        columns: COLUMNS,
        items,
    });
    let footer = vec![
        Block::Note(text(
            "E1 E2  ESS BUS 1, 2       M1 M2 M3  MAIN BUS 1, 2, 3       NE  NON ESS       \
             A1 A2  A/C BUS 1, 2       AV  AVIONICS       CV  CONV",
            Tone::Grey,
        )),
        Block::Line(vec![
            text(
                format!("{:.0} open", e.open_count),
                if e.open_count != 0.0 {
                    Tone::Amber
                } else {
                    Tone::Grey
                },
            ),
            text(
                "Green rating: bus powered.   Amber rating: X-Plane holds that item failed.",
                Tone::Grey,
            ),
        ]),
        Block::Controls {
            columns: COLUMNS,
            items: vec![
                None,
                None,
                None,
                Some(
                    Control::new(RESET, text("Reset breakers and faults", Tone::Cyan))
                        .enabled(enabled),
                ),
            ],
        },
    ];
    Page {
        body,
        footer,
        ..Page::default()
    }
}

/// Carry out what the pilot did in the window.
pub fn apply(rt: &mut Runtime, action: view::Action) {
    if !flying(rt) {
        return;
    }
    match action {
        view::Action::Press(RESET) => {
            electrics::reset(rt);
            rt.flight.restricted = 0.0;
            rt.flight.bypassed = 0.0;
        }
        view::Action::Press(id) => electrics::toggle(rt, id as i32),
        view::Action::Secondary(id) => electrics::toggle_short(rt, id as i32),
        view::Action::Tab(_) => {}
    }
}

/// Show or hide the window.
pub fn toggle(rt: &mut Runtime) {
    let visible = rt.sim.window_visible(Window::Breakers);
    rt.sim.show_window(Window::Breakers, !visible);
}

/// The window's command was pressed.
pub fn dispatch(rt: &mut Runtime) {
    if rt.flight.enabled != 0.0
        && rt.flight.matched != 0.0
        && engine::matches(rt)
        && rt.refs.replay.integer(&*rt.sim) == 0
    {
        toggle(rt);
    }
}

/// Hide the window.
pub fn hide(rt: &mut Runtime) {
    rt.sim.show_window(Window::Breakers, false);
}

#[cfg(test)]
mod tests;
