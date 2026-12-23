//! The engine-log window and its six commands.
//!
//! An aircraft-local utility window. It never draws into an avionics device.
#[cfg(test)]
mod tests;

use crate::{
    commands::{Action, Commands},
    eis,
    engine::{self, matches, on},
    flight::{LB_PER_KG, num},
    runtime::Runtime,
    sim::{Ref, Window},
};
use sr20g6_core::wb::{self, Check, Measured};
use sr20g6_ui::page::{Block, Page, Text, Tone, text};

/// Window width when first shown.
pub const WIDTH: i32 = 540;
/// Window height when first shown: the engine log without scrolling.
pub const HEIGHT: i32 = 500;

/// The window's commands: name after the prefix and description, in order.
pub const ACTIONS: [(&str, &str); 6] = [
    ("monitor", "Show or hide engine log and POH references"),
    ("top_up", "Top up oil"),
    ("service", "Service engine and reset inspection interval"),
    ("toggle_eis", "Toggle four-cylinder MFD engine instruments"),
    ("weight_balance", "Show or hide MFD weight and balance"),
    ("compare", "Compare loading and POH speeds"),
];

/// State of the engine-log window.
#[derive(Clone, Debug)]
pub struct State {
    /// Whether the window shows the load comparison instead of the engine log.
    pub comparing: bool,
    /// The flight model's centre of gravity offset.
    pub measured_cg: Ref,
}

impl Default for State {
    fn default() -> Self {
        Self {
            comparing: false,
            measured_cg: Ref::new("sim/flightmodel2/misc/cg_offset_z"),
        }
    }
}

/// Bind the window's datarefs and list its commands. False refuses to load.
pub fn start(rt: &mut Runtime, commands: &mut Commands) -> bool {
    let sim = rt.sim.clone();
    rt.panel.measured_cg.bind(&*sim);
    for (index, (key, description)) in ACTIONS.iter().enumerate() {
        commands.add(key, description, Action::Panel(index), true);
    }
    true
}

/// A number with a fixed count of decimals, as the C runtime prints it.
fn fixed(value: f64, digits: usize) -> String {
    if value.is_finite() {
        format!("{value:.digits$}")
    } else {
        special(value, false)
    }
}

/// The same with an explicit sign.
fn signed(value: f64, digits: usize) -> String {
    if value.is_finite() {
        format!("{value:+.digits$}")
    } else {
        special(value, true)
    }
}

/// NaN and infinity as the C runtime prints them.
fn special(value: f64, plus: bool) -> String {
    let text = if value.is_nan() {
        if value.is_sign_negative() {
            "-nan(ind)"
        } else {
            "nan"
        }
    } else if value < 0.0 {
        "-inf"
    } else {
        "inf"
    };
    if plus && !text.starts_with('-') {
        format!("+{text}")
    } else {
        text.to_owned()
    }
}

/// What the simulator says the aircraft carries. These reads are independent
/// of the multifunction display: opening the window imports, confirms,
/// initialises or writes nothing.
#[allow(clippy::field_reassign_with_default)]
fn load_readback(rt: &Runtime) -> Measured {
    let sim = &*rt.sim;
    let mut measured = Measured::default();
    // The total mass is a float in kg. Round conversion noise at exact
    // handbook stations: 2300 lb could otherwise read 2299.999998 lb.
    measured.gross_lb =
        (f64::from(rt.refs.weight.scalar(sim)) * LB_PER_KG * 1000.0).round() / 1000.0;
    if rt.panel.measured_cg.bound() {
        measured.offset_m = f64::from(rt.panel.measured_cg.scalar(sim));
    }
    let mut kg = [0.0_f32; 3];
    if rt.eis.stations.bound() && sim.get_vf(rt.eis.stations.handle, 0, &mut kg) == 3 {
        measured.front_lb = f64::from(kg[0]) * LB_PER_KG;
        measured.rear_lb = f64::from(kg[1]) * LB_PER_KG;
        measured.baggage_lb = f64::from(kg[2]) * LB_PER_KG;
    }
    if sim.get_vf(rt.refs.tanks.handle, 0, &mut kg[..2]) == 2 {
        measured.tanks_gal = f64::from(kg[0] + kg[1]) * LB_PER_KG / wb::FUEL_LB_PER_GAL;
    }
    if on(rt.eis.registered) && rt.eis.stats.remaining.is_finite() {
        measured.totalizer_gal = rt.eis.stats.remaining;
        if measured.totalizer_gal > 56.0 && measured.totalizer_gal < 56.01 {
            measured.totalizer_gal = 56.0;
        }
    }
    measured
}

/// One row of the load comparison: name, simulator, plan and difference.
fn row(name: &str, check: &Check, digits: usize) -> Vec<Text> {
    let cell = |v: f64, tone: Tone, delta: bool| {
        if !v.is_finite() {
            text("----", Tone::Grey)
        } else if delta {
            text(signed(v, digits), tone)
        } else {
            text(fixed(v, digits), tone)
        }
    };
    let delta = check.planned - check.actual;
    let difference = if !check.available() {
        text("----", Tone::Grey)
    } else if delta.abs() < if digits == 1 { 0.05 } else { 0.005 } {
        text("Match", Tone::Green)
    } else {
        let tone = if check.differs() {
            Tone::Amber
        } else {
            Tone::Grey
        };
        cell(delta, tone, true)
    };
    vec![
        text(name, Tone::White),
        cell(check.actual, Tone::White, false),
        cell(check.planned, Tone::White, false),
        difference,
    ]
}

/// One handbook speed line: name, speed and the weights it covers.
fn speed(name: &str, value: f64, range: &str) -> Vec<Text> {
    vec![
        text(name, Tone::White),
        if value.is_finite() {
            text(format!("{} KIAS", fixed(value, 1)), Tone::White)
        } else {
            text("----", Tone::Grey)
        },
        text(range, Tone::Grey),
    ]
}

/// The load comparison page: the simulator's loading against the plan on the
/// multifunction display, and the handbook speeds for the weight.
fn load_comparison(rt: &Runtime) -> Page {
    let sim = &*rt.sim;
    let heading = text("SIMULATOR   /   LOAD COMPARISON", Tone::Cyan);
    if !on(rt.flight.enabled)
        || !on(rt.flight.matched)
        || !rt.flight.have_sample
        || rt.refs.replay.integer(sim) != 0
    {
        return Page {
            body: vec![
                Block::Heading(heading, None),
                Block::Line(vec![text("Waiting for live SR20 data", Tone::Amber)]),
            ],
            ..Page::default()
        };
    }
    let edit = &rt.eis.editor;
    let plan = if edit.stage != 0 {
        &edit.plan
    } else {
        &rt.eis.saved_plan
    };
    let preview = edit.stage != 0 && edit.changed_fuel;
    let measured = load_readback(rt);
    let c = wb::compare(
        &measured,
        plan,
        if preview {
            edit.current_fuel(edit.original, rt.eis.stats.used)
        } else {
            wb::MISSING
        },
    );
    let source = if !plan.valid {
        "No load entered"
    } else if edit.stage != 0 {
        "MFD preview"
    } else if plan.verified {
        "Confirmed plan"
    } else {
        "Imported load"
    };
    let mut body = vec![Block::Heading(heading, Some(text(source, Tone::Grey)))];
    let fuel = if preview {
        "Fuel preview (gal)"
    } else {
        "Fuel totalizer (gal)"
    };
    body.push(Block::Table {
        header: vec![
            text("", Tone::Grey),
            text("X-Plane", Tone::Grey),
            text("W&B plan", Tone::Grey),
            text("Plan - sim", Tone::Grey),
        ],
        rows: vec![
            row("Front row (lb)", &c.front, 1),
            row("Rear row (lb)", &c.rear, 1),
            row("Baggage (lb)", &c.baggage, 1),
            row("Payload (lb)", &c.payload, 1),
            row(fuel, &c.fuel, 2),
            row("Gross weight (lb)", &c.gross, 1),
            row("CG station (in)", &c.station, 2),
        ],
    });
    if preview && c.totalizer.available() {
        let tone = if c.totalizer.differs() {
            Tone::Amber
        } else {
            Tone::Grey
        };
        body.push(Block::Line(vec![
            text(format!("Tanks {} gal", fixed(measured.tanks_gal, 2)), tone),
            text(
                format!("Live totalizer {} gal", fixed(measured.totalizer_gal, 2)),
                tone,
            ),
        ]));
    } else if !c.totalizer.available() {
        body.push(Block::Line(vec![text(
            "Live fuel comparison unavailable",
            Tone::Amber,
        )]));
    } else if rt.refs.paused.integer(sim) != 0 {
        body.push(Block::Line(vec![text(
            "Paused    /    Totalizer held at last sample",
            Tone::Grey,
        )]));
    }
    let status = if c.mismatch() {
        "Mismatch    /    Check the highlighted differences"
    } else if !plan.valid {
        "Open MFD weight and balance to import the load."
    } else if !c.complete() {
        "Incomplete comparison    /    Check missing values"
    } else {
        "Loads agree within display tolerances"
    };
    let tone = if c.mismatch() {
        Tone::Amber
    } else if c.complete() {
        Tone::Green
    } else {
        Tone::Grey
    };
    body.push(Block::Line(vec![text(status, tone)]));
    body.push(Block::Gap);
    body.push(Block::Heading(
        if measured.gross_lb.is_finite() {
            text(
                format!(
                    "POH SPEEDS    /    X-PLANE WEIGHT    {} lb",
                    fixed(measured.gross_lb, 1)
                ),
                Tone::Cyan,
            )
        } else {
            text("POH SPEEDS    /    WEIGHT UNAVAILABLE", Tone::Grey)
        },
        None,
    ));
    body.push(Block::Table {
        header: Vec::new(),
        rows: vec![
            speed(
                "Best glide, flaps UP",
                wb::glide_kias(measured.gross_lb),
                "2600 - 3150 lb",
            ),
            speed(
                "Maneuvering VO",
                wb::maneuver_kias(measured.gross_lb),
                "2300 - 3150 lb",
            ),
        ],
    });
    body.push(Block::Note(text(
        "Interpolated. Glide assumes power off and windmilling.",
        Tone::Grey,
    )));
    Page {
        body,
        footer: vec![
            Block::Note(text(
                "Read only. Change the load in X-Plane Weight & Balance.",
                Tone::Grey,
            )),
            Block::Note(text(
                "Update the totalizer separately on the MFD fuel page.",
                Tone::Grey,
            )),
        ],
        ..Page::default()
    }
}

/// The service alert the engine log shows, most urgent first.
fn warning(rt: &Runtime) -> Option<&'static str> {
    let flight = &rt.flight;
    let effects = &flight.effects;
    let transients = &flight.engine_transients;
    if !on(flight.state_ok) {
        Some("Condition file unavailable. Check Log.txt.")
    } else if !on(flight.enabled) {
        Some("Condition model disabled")
    } else if !on(flight.active) {
        Some("Monitoring suspended")
    } else if rt.engine.conflict {
        Some("Another system changed engine rating. Derate suspended.")
    } else if effects.starvation > 0.0 {
        Some("Oil starvation")
    } else if effects.oil_low {
        Some("Low oil")
    } else if effects.overheat {
        Some("High engine temperature")
    } else if transients.cooldown_s > 0.0 {
        Some("Starter cooling")
    } else if transients.start_roughness > 0.0 {
        Some("Uneven start")
    } else if effects.cold_abuse {
        Some("High power with cold oil")
    } else if effects.roughness > 0.0 {
        Some("Fouled plugs")
    } else if effects.inspection_due {
        Some("50-hour inspection due")
    } else {
        None
    }
}

/// What the window shows: the engine log, or the load comparison.
pub fn page(rt: &Runtime) -> Page {
    if rt.panel.comparing {
        return load_comparison(rt);
    }
    let flight = &rt.flight;
    let condition = &flight.condition;
    let white = |s: String| text(s, Tone::White);
    let mut body = vec![
        Block::Heading(
            text("IO-390   /   ENGINE LOG", Tone::Cyan),
            Some(text(
                format!("Total time     {} h", fixed(condition.hours, 2)),
                Tone::Grey,
            )),
        ),
        Block::Line(vec![
            white(format!("Sump       {} qt", fixed(condition.oil_qt, 2))),
            white(format!(
                "Last service    {} h ago",
                fixed(condition.inspection_hours, 1)
            )),
        ]),
        Block::Line(vec![
            white(format!(
                "Deposits    {}%",
                fixed(100.0 * condition.fouling, 0)
            )),
            white(format!("Wear     {}%", fixed(100.0 * condition.wear, 1))),
            white(format!("Power loss    {}%", fixed(100.0 * flight.loss, 1))),
        ]),
    ];
    let alert = warning(rt);
    body.push(Block::Line(vec![text(
        alert.unwrap_or("No service alerts"),
        if alert.is_some() {
            Tone::Amber
        } else {
            Tone::Green
        },
    )]));
    body.push(Block::Gap);
    body.push(Block::Heading(
        text("CYLINDER MONITOR    /    F", Tone::Cyan),
        None,
    ));
    if on(flight.active) || (on(flight.matched) && flight.have_sample) {
        let mut header = vec![text("", Tone::Grey)];
        let mut cht = vec![text("CHT", Tone::Grey)];
        let mut egt = vec![text("EGT", Tone::Grey)];
        for n in 0..4 {
            header.push(text(format!("#{}", n + 1), Tone::Grey));
            let value = flight.cht_f[n];
            let tone = if value > 465.0 {
                Tone::Red
            } else if value >= 435.0 {
                Tone::Amber
            } else {
                Tone::White
            };
            cht.push(text(fixed(value, 0), tone));
            egt.push(text(fixed(flight.egt_f[n], 0), Tone::White));
        }
        header.push(text("Oil", Tone::Grey));
        cht.push(text(
            fixed(flight.oil_f, 0),
            if flight.oil_f > 235.0 {
                Tone::Red
            } else {
                Tone::White
            },
        ));
        egt.push(text("", Tone::White));
        body.push(Block::Table {
            header,
            rows: vec![cht, egt],
        });
        body.push(Block::Gap);
        body.push(Block::Heading(
            text(
                format!(
                    "{}    /    {} lb      PA {} ft      OAT {} C",
                    if on(flight.active) {
                        "LIVE"
                    } else {
                        "LAST SAMPLE"
                    },
                    fixed(flight.lb, 0),
                    fixed(flight.pa, 0),
                    signed(flight.oat, 1)
                ),
                Tone::Cyan,
            ),
            None,
        ));
        body.push(Block::Line(vec![white(format!(
            "{} RPM      {} inHg      {} GPH      {}% shaft",
            fixed(flight.rpm, 0),
            fixed(flight.indicated_map_inhg(), 1),
            fixed(flight.gph, 1),
            fixed(flight.power_pct, 0)
        ))]));
        body.push(Block::Line(vec![white(format!(
            "{} KIAS       {} KTAS       {} fpm       L {}   R {} gal",
            fixed(flight.ias, 0),
            fixed(flight.tas, 0),
            signed(flight.fpm, 0),
            fixed(flight.fuel_gal[0], 1),
            fixed(flight.fuel_gal[1], 1)
        ))]));
        body.push(Block::Gap);
        body.push(Block::Heading(
            text("POH    /    SIMULATOR REFERENCES", Tone::Cyan),
            None,
        ));
        if on(flight.cruise_valid) {
            let mut line = vec![white(format!(
                "Cruise at 2,600 lb     {}%     {} KTAS",
                fixed(flight.cruise.power_pct, 0),
                fixed(flight.cruise.ktas, 0)
            ))];
            if flight.cruise.flow_valid {
                line.push(white(format!("{} GPH", fixed(flight.cruise.gph, 1))));
            }
            body.push(Block::Line(line));
        } else {
            body.push(Block::Line(vec![text(
                "Cruise     Outside tabulated RPM, MAP or atmosphere",
                Tone::Grey,
            )]));
        }
        if on(flight.climb_valid) {
            body.push(Block::Line(vec![white(format!(
                "Climb at full power      {} KIAS     {} fpm",
                fixed(flight.climb.kias, 0),
                signed(flight.climb.fpm, 0)
            ))]));
        } else {
            body.push(Block::Line(vec![text(
                "Climb      Outside tabulated conditions",
                Tone::Grey,
            )]));
        }
        if flight.climb_flow > 0.0 {
            body.push(Block::Line(vec![white(format!(
                "Full power at ISA        {} GPH",
                fixed(flight.climb_flow, 1)
            ))]));
        }
    }
    let park = on(flight.park);
    let footer = if !flight.notice.is_empty() {
        flight.notice
    } else if park {
        "Service available in Plugins > SR20 G6"
    } else {
        "Service requires a stationary aircraft and stopped engine."
    };
    Page {
        body,
        footer: vec![Block::Line(vec![text(
            footer,
            if park { Tone::Green } else { Tone::Grey },
        )])],
        ..Page::default()
    }
}

/// Carry out one of the window's commands, by position in its list.
pub fn command(rt: &mut Runtime, index: usize) {
    if index >= ACTIONS.len() || !matches(rt) {
        return;
    }
    let sim = rt.sim.clone();
    match index {
        0 | 5 => {
            rt.flight.notice = "";
            let next = index == 5;
            let show = next != rt.panel.comparing || !sim.window_visible(Window::Log);
            rt.panel.comparing = next;
            sim.show_window(Window::Log, show);
        }
        3 => {
            rt.eis.selected = num(!on(rt.eis.selected));
            eis::reset_keys(rt);
        }
        4 => eis::toggle_wb(rt),
        _ => {
            rt.panel.comparing = false;
            if !on(rt.flight.active)
                || rt.refs.paused.integer(&*sim) != 0
                || rt.refs.replay.integer(&*sim) != 0
                || !engine::sample(rt)
                || !on(rt.flight.park)
            {
                rt.flight.notice = "Service unavailable. Park, stop the engine and unpause.";
            } else {
                if index == 1 {
                    rt.flight.condition.top_up();
                    rt.flight.notice = "Oil topped up";
                } else {
                    rt.flight.condition.service();
                    rt.flight.notice = "Service completed";
                }
                rt.flight.dirty = true;
                engine::save(rt);
            }
            sim.show_window(Window::Log, true);
        }
    }
}
