//! What the six tabs of the systems window show, and what their controls do.
use super::{
    ALERTS, BRAKING, ENGINE, MODES, PANEL, cargo, chocked, click_blocked, element, flying, operate,
    parked_still, value,
};
use crate::{
    breaker_panel,
    electrics::{self, FAULT_LABEL},
    runtime::Runtime,
};
use sr20g6_core::{
    cas::{Id, Level},
    elec::{BREAKERS, FUSE_LABEL, NODE_LABEL, Node},
    num::max,
};
use sr20g6_ui::{
    page::{Block, Control, Page, Text, Tone, text},
    view,
};

/// Control ids below this are positions in [`super::BUTTONS`], carried out
/// by [`operate`].
pub const FAULT: u32 = 100;
/// First practice part switch.
pub const PART: u32 = 110;
/// Show or hide the circuit breaker panel.
pub const BREAKER_WINDOW: u32 = 120;
/// Connect or remove ground power.
pub const GROUND_POWER: u32 = 121;
/// Reset breakers, faults and tests.
pub const RESET: u32 = 122;
/// Standby barometer down one step.
pub const BARO_DOWN: u32 = 130;
/// Standby barometer up one step.
pub const BARO_UP: u32 = 131;
/// Standby barometer to the displays' setting.
pub const BARO_SYNC: u32 = 132;
/// First cabin air outlet.
pub const OUTLET: u32 = 140;
/// Cabin recirculation switch.
pub const RECIRC: u32 = OUTLET + 4;
/// Acknowledge the crew alerts, or open and close the Alerts window.
pub const CAS_ACK: u32 = 150;
/// First practice fault, by message number in the alerting table.
pub const CAS_PRACTICE: u32 = 160;
/// Practice faults offered in the window: failures the aircraft cannot make
/// on its own, and the flap overspeed for a short session.
const PRACTICE: [Id; 6] = [
    Id::Spin,
    Id::OilTemp,
    Id::PfdFanFail,
    Id::MfdFanFail,
    Id::FlapsOverspeed,
    Id::TakeoffFlaps,
];

/// A number with a fixed count of decimals, as the C library prints it,
/// including its spelling of NaN and infinity.
pub(super) fn fixed(value: f64, digits: usize) -> String {
    if value.is_nan() {
        return if value.is_sign_negative() {
            "-nan(ind)"
        } else {
            "nan"
        }
        .to_owned();
    }
    if value.is_infinite() {
        return if value > 0.0 { "inf" } else { "-inf" }.to_owned();
    }
    format!("{value:.digits$}")
}

/// [`fixed`] with the sign always shown.
pub(super) fn signed(value: f64, digits: usize) -> String {
    if value.is_nan() {
        return if value.is_sign_negative() {
            "-nan(ind)"
        } else {
            "+nan"
        }
        .to_owned();
    }
    if value.is_infinite() {
        return if value > 0.0 { "+inf" } else { "-inf" }.to_owned();
    }
    format!("{value:+.digits$}")
}

fn letters(code: i32, pitch_axis: bool) -> &'static str {
    if pitch_axis {
        return match code {
            3 => "PIT",
            4 => "VS",
            5 => "FLC",
            6 => "ALT",
            8 => "GS / GP",
            9 => "VPTH",
            10 => "TO / GA",
            12 => "FREE",
            19 => "FPA",
            20 => "VNAV SPD",
            _ => "---",
        };
    }
    match code {
        0 => "ROL",
        1 => "HDG",
        2 => "NAV",
        10 => "TO / GA",
        12 => "FREE",
        13 => "GPSS",
        14 => "HDG HOLD",
        18 => "TRK",
        _ => "---",
    }
}

fn cdi(n: i32) -> &'static str {
    match n {
        0 => "NAV 1",
        1 => "NAV 2",
        2 => "GPS 1",
        3 => "GPS 2",
        _ => "---",
    }
}

fn mode(n: i32) -> &'static str {
    match n {
        2 => "ACTIVE",
        1 => "ARMED",
        0 => "OFF",
        _ => "---",
    }
}

fn flag(n: i32) -> &'static str {
    if n < 0 {
        "---"
    } else if n != 0 {
        "ON"
    } else {
        "OFF"
    }
}

fn seq(n: i32) -> &'static str {
    match n {
        0 => "AUTO",
        1 => "OBS",
        2 => "SUSP",
        _ => "---",
    }
}

fn fd(n: i32) -> &'static str {
    match n {
        2 => "FD + AP",
        1 => "FD",
        0 => "OFF",
        _ => "---",
    }
}

/// Tone of an alert level: 3 warning, 2 caution, 1 advisory.
fn health(n: f64) -> Tone {
    if n >= 3.0 {
        Tone::Red
    } else if n >= 2.0 {
        Tone::Amber
    } else if n == 1.0 {
        Tone::White
    } else {
        Tone::Green
    }
}

fn line(runs: Vec<Text>) -> Block {
    Block::Line(runs)
}

fn one(s: impl Into<String>, tone: Tone) -> Block {
    Block::Line(vec![text(s, tone)])
}

fn heading(s: impl Into<String>) -> Block {
    Block::Heading(text(s, Tone::Cyan), None)
}

const DRAINS: [&str; 5] = [
    "Left wing",
    "Left collector",
    "Right wing",
    "Right collector",
    "Gascolator",
];

fn ramp(rt: &Runtime, body: &mut Vec<Block>, footer: &mut Vec<Block>) {
    let sim = &*rt.sim;
    let f = &rt.flight;
    let s = &rt.study;
    let park = f.park != 0.0;
    let ready = flying(rt) && parked_still(rt);
    body.push(heading(format!(
        "FUEL SAMPLES      /      Left  {} US gal     Right  {} US gal",
        fixed(f.fuel_gal[0], 1),
        fixed(f.fuel_gal[1], 1)
    )));
    let mut drains = Vec::new();
    for i in 0..5 {
        let state = if s.draining == i {
            text(format!("{} s", fixed(3.0 - s.draw_time, 1)), Tone::Amber)
        } else {
            const LABEL: [&str; 5] = ["SAMPLE", "CLEAR", "WATER", "DRY", "NO DATA"];
            let cup = s.cups[i as usize];
            let tone = if cup == 0 {
                Tone::Cyan
            } else if cup == 1 {
                Tone::Green
            } else {
                Tone::Amber
            };
            text(LABEL[cup as usize], tone)
        };
        // The gascolator drains for three seconds; it is not restarted.
        let enabled = ready && (i != 4 || s.draining < 0);
        drains.push(
            Control::new(
                4 + i as u32,
                text(
                    DRAINS[i as usize],
                    if park { Tone::White } else { Tone::Grey },
                ),
            )
            .with_state(state)
            .enabled(enabled),
        );
    }
    let dipstick = if s.dipstick != 0.0 {
        let oil_qt = f.condition.oil_qt;
        let mut control = Control::new(9, text("Oil dipstick", Tone::White))
            .with_state(text("Reseat dipstick", Tone::Cyan));
        control.name.push(text(
            format!("{} qt", fixed(oil_qt, 2)),
            if oil_qt >= 6.0 {
                Tone::Green
            } else {
                Tone::Amber
            },
        ));
        control.name.push(text("6 - 7 qt", Tone::Grey));
        control
    } else {
        Control::new(9, text("Oil dipstick", Tone::White))
            .with_state(text("Check level", Tone::Cyan))
    };
    let door = cargo(rt);
    let baggage = Control::new(10, text("Baggage door", Tone::White)).with_state(text(
        if door < 0.0 {
            "NO DATA"
        } else if f64::from(door) > 0.01 {
            "CLOSE"
        } else {
            "OPEN"
        },
        if f64::from(door) > 0.01 {
            Tone::Amber
        } else {
            Tone::Cyan
        },
    ));
    let wheels = chocked(rt);
    let chocks = Control::new(11, text("Wheel chocks", Tone::White)).with_state(text(
        if wheels < 0 {
            "NO DATA"
        } else if wheels > 0 {
            "REMOVE"
        } else {
            "INSTALL"
        },
        if wheels > 0 { Tone::Amber } else { Tone::Cyan },
    ));
    let inspect = Control::new(12, text("Inspect wheels and air data", Tone::Cyan));
    let right = [dipstick, baggage, chocks, inspect].map(|c| c.enabled(ready));
    let mut items = Vec::new();
    for (i, drain) in drains.into_iter().enumerate() {
        items.push(Some(drain));
        items.push(right.get(i).cloned());
    }
    body.push(Block::Controls { columns: 2, items });
    body.push(Block::Gap);
    body.push(heading("NATIVE FAILURE INDICATIONS"));
    if s.inspection != 0.0 {
        let failures = &rt.instruments.failures;
        let points = [
            &s.tire_n,
            &s.tire_l,
            &s.tire_r,
            &s.brake_l,
            &s.brake_r,
            &failures[0],
            &failures[3],
            &s.warning,
            &failures[4],
        ];
        const CAPTIONS: [&str; 9] = [
            "Nose tire",
            "Left tire",
            "Right tire",
            "Left brake",
            "Right brake",
            "Pitot",
            "Static 1",
            "Stall sensor",
            "Static 2",
        ];
        let mut rows = vec![Vec::new(); 3];
        for (i, point) in points.into_iter().enumerate() {
            let v = value(sim, point);
            let state = if v == 6 {
                text("FAULT", Tone::Red)
            } else if v < 0 {
                text("---", Tone::Grey)
            } else {
                text("OK", Tone::Green)
            };
            rows[i / 3].push(text(CAPTIONS[i], Tone::White));
            rows[i / 3].push(state);
        }
        body.push(Block::Table {
            header: Vec::new(),
            rows,
        });
    } else {
        body.push(one(
            "Run the inspection to check tire, brake and sensor faults.",
            Tone::Grey,
        ));
    }
    body.push(Block::Gap);
    body.push(Block::Note(text(
        "Samples use the simulator's shared water fault. No fuel is discarded.",
        Tone::Grey,
    )));
    body.push(Block::Note(text(
        "Inspection reads faults only. It cannot establish physical condition.",
        Tone::Grey,
    )));
    footer.push(if park {
        one(
            "Parked   /   Select a drain or inspection item",
            Tone::Green,
        )
    } else {
        one(
            "Unpause with the aircraft stationary and the propeller stopped.",
            Tone::Amber,
        )
    });
}

fn practice(rt: &Runtime, range: std::ops::Range<usize>, enabled: bool) -> Block {
    Block::Controls {
        columns: range.len(),
        items: range
            .map(|i| {
                let selected = rt.electrics.fault[i] != 0.0;
                let tone = if selected { Tone::Amber } else { Tone::White };
                Some(
                    Control::new(FAULT + i as u32, text(FAULT_LABEL[i], tone))
                        .selected(selected)
                        .enabled(enabled),
                )
            })
            .collect(),
    }
}

fn buses_panel(rt: &Runtime, body: &mut Vec<Block>) {
    let sim = &*rt.sim;
    let el = &rt.electrics;
    if !el.bound {
        body.push(one("Electrical data unavailable", Tone::Amber));
        return;
    }
    let enabled = !click_blocked(rt);
    // The three voltages and three currents the engine page shows, then the
    // alternators, batteries and relays beneath the first two.
    const RAIL: [&str; 3] = ["M BUS 1", "M BUS 2", "ESS BUS"];
    let mut rows = vec![Vec::new(); 4];
    for (i, rail) in RAIL.into_iter().enumerate() {
        rows[0].push(text(
            format!(
                "{}   {} V   {} A",
                rail,
                fixed(el.volts[i], 1),
                fixed(el.loads[i], 0)
            ),
            health(el.alert[i]),
        ));
    }
    for i in 0..2 {
        rows[1].push(text(
            format!(
                "ALT {}   {} A   {}",
                i + 1,
                signed(el.amps[i], 0),
                electrics::alternator_state(rt, i)
            ),
            health(el.alternator[i]),
        ));
        rows[2].push(text(
            format!(
                "BAT {}   {} A   {}%",
                i + 1,
                signed(el.battery_amps[i], 1),
                fixed(el.charge_pct[i], 0)
            ),
            if i == 0 && el.battery_alert != 0.0 {
                Tone::Amber
            } else {
                Tone::White
            },
        ));
        let contact = if el.relay[i] != 0.0 {
            "Relay closed"
        } else {
            "Relay open"
        };
        rows[3].push(text(
            if el.reserve_min[i] >= 0.0 {
                format!("{contact}   ~{} min", fixed(el.reserve_min[i], 0))
            } else {
                contact.to_owned()
            },
            Tone::Grey,
        ));
    }
    rows[1].push(text(
        electrics::source_label(rt),
        if el.backup != 0.0 {
            Tone::Amber
        } else {
            Tone::Cyan
        },
    ));
    rows[2].push(text(
        format!(
            "Ground power   {}",
            if el.ground_power == 0.0 {
                "OFF"
            } else if el.relay[2] != 0.0 {
                "ON BUS"
            } else {
                "PLUGGED IN"
            }
        ),
        if el.ground_power != 0.0 {
            Tone::Cyan
        } else {
            Tone::Grey
        },
    ));
    rows[3].push(if el.external_amps > 0.0 {
        text(
            format!("{} A from the cart", fixed(el.external_amps, 0)),
            Tone::Grey,
        )
    } else {
        text("", Tone::Grey)
    });
    body.push(Block::Table {
        header: Vec::new(),
        rows,
    });
    body.push(Block::Gap);
    body.push(heading("PANEL BUSES"));
    const ORDER: [Node; 10] = [
        Node::Ess1,
        Node::Ess2,
        Node::Main1,
        Node::Main2,
        Node::Main3,
        Node::Noness,
        Node::Ac1,
        Node::Ac2,
        Node::Avx,
        Node::Conv,
    ];
    let mut rows = vec![Vec::new(); 5];
    for (i, node) in ORDER.into_iter().enumerate() {
        let n = node as usize;
        let tone = if el.node_volts[n] > 9.5 {
            Tone::White
        } else {
            Tone::Grey
        };
        let row = &mut rows[i % 5];
        row.push(text(NODE_LABEL[n], tone));
        row.push(text(format!("{} V", fixed(el.node_volts[n], 1)), tone));
        row.push(text(format!("{} A", fixed(el.node_amps[n], 1)), tone));
    }
    body.push(Block::Table {
        header: Vec::new(),
        rows,
    });
    body.push(Block::Gap);
    body.push(heading("PRACTICE FAULTS     /     Select to set or clear"));
    body.push(practice(rt, 0..electrics::Fault::Gps1 as usize, enabled));
    let parts = el
        .parts
        .iter()
        .enumerate()
        .map(|(i, part)| {
            let faulted = !part.fault.handle.is_null() && sim.get_i(part.fault.handle) == 6;
            let tone = if part.blocked != 0.0 || part.open != 0.0 || faulted {
                Tone::Amber
            } else {
                Tone::Green
            };
            let state = if part.blocked != 0.0 {
                "EXTERNAL"
            } else if part.open != 0.0 {
                "FAILED"
            } else if faulted {
                "FAULT"
            } else {
                "NORMAL"
            };
            Some(
                Control::new(PART + i as u32, text(part.label, Tone::White))
                    .with_state(text(state, tone))
                    .enabled(enabled),
            )
        })
        .collect();
    body.push(Block::Controls {
        columns: 2,
        items: parts,
    });
    const BUTTON: [&str; 3] = [
        "Circuit breakers",
        "Ground power",
        "Reset breakers and faults",
    ];
    body.push(Block::Controls {
        columns: 3,
        items: BUTTON
            .into_iter()
            .enumerate()
            .map(|(i, label)| {
                Some(
                    Control::new(BREAKER_WINDOW + i as u32, text(label, Tone::Cyan))
                        .enabled(enabled),
                )
            })
            .collect(),
    });
    body.push(Block::Gap);
    if el.open_count != 0.0 || el.fuses_open != 0.0 {
        let mut names = String::new();
        let mut more = 0;
        let mut add = |kind: &str, label: &str| {
            if names.len() < 96 {
                if !names.is_empty() {
                    names.push_str(",  ");
                }
                names.push_str(kind);
                names.push_str(label);
            } else {
                more += 1;
            }
        };
        // An MCU fuse cannot be reached in flight. A reset replaces it.
        for (i, label) in FUSE_LABEL.into_iter().enumerate() {
            if el.model.blown[i] {
                add("FUSE ", label);
            }
        }
        for (i, breaker) in BREAKERS.iter().enumerate() {
            if el.open[i] != 0.0 {
                add("", breaker.label);
            }
        }
        body.push(one(
            format!("Open:   {names}{}", if more != 0 { "  ..." } else { "" }),
            Tone::Amber,
        ));
    } else {
        body.push(one("All circuit breakers in", Tone::Grey));
    }
    if el.imbalance_gal < 0.0 {
        body.push(one("Fuel senders unavailable", Tone::Amber));
        body.push(one("Low quantity flags unavailable", Tone::Grey));
    } else {
        let level = if el.imbalance == 3.0 {
            "WARNING"
        } else if el.imbalance == 2.0 {
            "CAUTION"
        } else if el.imbalance == 1.0 {
            "ADVISORY"
        } else {
            ""
        };
        body.push(one(
            format!(
                "Fuel difference   {} gal    {level}",
                fixed(el.imbalance_gal, 1)
            ),
            health(el.imbalance),
        ));
        let yes = |v: f64| if v != 0.0 { "YES" } else { "--" };
        body.push(one(
            format!(
                "Low fuel     Left  {}       Right  {}       Total  {}",
                yes(el.fuel_side[0]),
                yes(el.fuel_side[1]),
                yes(el.low_total)
            ),
            health(max(max(el.low_total, el.fuel_side[0]), el.fuel_side[1])),
        ));
    }
}

fn guidance(rt: &Runtime, body: &mut Vec<Block>) {
    let sim = &*rt.sim;
    let s = &rt.study;
    body.push(heading(format!(
        "NATIVE FLIGHT GUIDANCE     /     {} lb",
        fixed(rt.flight.lb, 0)
    )));
    body.push(line(vec![
        text(
            format!("Servos   {}", flag(value(sim, &s.servos))),
            Tone::White,
        ),
        text(format!("CDI   {}", cdi(value(sim, &s.source))), Tone::White),
        text(
            format!("Sequencing   {}", seq(value(sim, &s.sequencing))),
            Tone::White,
        ),
    ]));
    let channels = [&s.nav, &s.path, &s.approach, &s.gs];
    const CAPTIONS: [&str; 4] = ["NAV", "VNAV", "APPROACH", "GS / GP"];
    let states = channels
        .into_iter()
        .map(|channel| {
            let v = value(sim, channel);
            let tone = if v == 2 {
                Tone::Green
            } else if v == 1 {
                Tone::White
            } else {
                Tone::Grey
            };
            text(mode(v), tone)
        })
        .collect();
    body.push(Block::Table {
        header: CAPTIONS.map(|c| text(c, Tone::Grey)).to_vec(),
        rows: vec![states],
    });
    body.push(Block::Gap);
    body.push(heading("MODE CHANGES     /     newest first"));
    const LABELS: [&str; 7] = ["Time", "FD", "Lateral", "Vertical", "Source", "Path", "Seq"];
    let mut rows = Vec::new();
    let mut i: i32 = 0;
    while i < 5 && f64::from(i) < s.transitions {
        let tone = if i != 0 { Tone::White } else { Tone::Green };
        let e = &s.history[i as usize];
        let fields = [
            format!("{:02}:{:02}", e.secs / 60, e.secs % 60),
            fd(e.fd).to_owned(),
            if e.fd != 0 {
                letters(e.lateral, false)
            } else {
                "---"
            }
            .to_owned(),
            if e.fd != 0 {
                letters(e.vertical_mode, true)
            } else {
                "---"
            }
            .to_owned(),
            cdi(e.source).to_owned(),
            mode(e.path).to_owned(),
            seq(e.seq).to_owned(),
        ];
        rows.push(fields.map(|f| text(f, tone)).to_vec());
        i += 1;
    }
    body.push(Block::Table {
        header: LABELS.map(|l| text(l, Tone::Grey)).to_vec(),
        rows,
    });
    body.push(Block::Gap);
    body.push(heading(
        "GPS RECEIVERS     /     Select a fault to set or clear",
    ));
    let mask = if rt.eis.registered != 0.0 {
        rt.eis.gps_sources as i32
    } else {
        -1
    };
    let from = value(sim, &s.gps_flag);
    let scale = value(sim, &s.gps_scale);
    let phase_label = match scale {
        0 => "OCN",
        1 => "ENR",
        2 => "TERM",
        _ if scale < 0 => "---",
        _ => "OTHER",
    };
    let gps_text = |b: i32| {
        if mask < 0 {
            "---"
        } else if mask & b != 0 {
            "No fault"
        } else {
            "Failed"
        }
    };
    let lost = rt.eis.gps_solution == 0.0 && mask >= 0;
    let to_from = match from {
        1 => "TO",
        2 => "FROM",
        0 => "FLAG",
        _ => "---",
    };
    body.push(line(vec![
        text(
            format!("GPS 1   {}      GPS 2   {}", gps_text(1), gps_text(2)),
            if mask == 3 || mask < 0 {
                Tone::White
            } else {
                Tone::Amber
            },
        ),
        if lost {
            text(format!("CDI   {phase_label}     GPS NAV LOST"), Tone::Amber)
        } else {
            text(
                format!("CDI   {phase_label}     GPS   {to_from}"),
                Tone::Grey,
            )
        },
    ]));
    body.push(practice(
        rt,
        electrics::Fault::Gps1 as usize..FAULT_LABEL.len(),
        electrics::usable(rt) && rt.eis.registered != 0.0,
    ));
    body.push(Block::Gap);
    body.push(heading("WEIGHT REFERENCES     /     estimated KIAS"));
    body.push(line(vec![
        if s.glide != 0.0 {
            text(format!("Clean glide   {}", fixed(s.glide, 1)), Tone::White)
        } else {
            text("Clean glide   ---", Tone::Grey)
        },
        if s.maneuver != 0.0 {
            text(format!("Maneuver   {}", fixed(s.maneuver, 1)), Tone::White)
        } else {
            text("Maneuver   ---", Tone::Grey)
        },
    ]));
    body.push(Block::Note(text(
        match rt.instruments.bank_scale {
            sr20g6_core::afcs::esp::BankScale::Hidden => "Native speed bugs. No ESP roll marks.",
            sr20g6_core::afcs::esp::BankScale::Ready => {
                "Native speed bugs. ESP roll limits 45° L / 45° R."
            }
            sr20g6_core::afcs::esp::BankScale::Left => {
                "Native speed bugs. ESP roll limits 30° L / 45° R."
            }
            sr20g6_core::afcs::esp::BankScale::Right => {
                "Native speed bugs. ESP roll limits 45° L / 30° R."
            }
        },
        Tone::Grey,
    )));
}

fn engine_log(rt: &Runtime, body: &mut Vec<Block>) {
    let sim = &*rt.sim;
    let f = &rt.flight;
    let s = &rt.study;
    let eis = &rt.eis;
    let eng = &s.eng;
    let active = f.active != 0.0;
    body.push(heading(format!(
        "IO-390     /     {}",
        if active { "LIVE" } else { "LAST SAMPLE" }
    )));
    body.push(one(
        format!(
            "{} RPM      {} inHg      {} GPH      {} psi fuel",
            fixed(f.rpm, 0),
            fixed(f.indicated_map_inhg(), 1),
            fixed(f.gph, 1),
            fixed(f.fuel_pressure, 1)
        ),
        Tone::White,
    ));
    if active && eis.registered != 0.0 && !eis.bad_oil_p && !eis.bad_gea && eis.oil_psi.is_finite()
    {
        body.push(one(
            format!(
                "Indicated oil   {} psi     {} F       Boost   {}       Key   {}",
                fixed(eis.oil_psi, 1),
                fixed(f.oil_f, 0),
                flag(element(sim, &s.boost, 0)),
                element(sim, &s.key, 0)
            ),
            Tone::White,
        ));
    } else {
        body.push(one(
            if active {
                "Indicated oil pressure unavailable."
            } else {
                "Resume to read oil pressure and switch positions."
            },
            Tone::Grey,
        ));
    }
    if active {
        let switches = &rt.electrics.switches;
        body.push(one(
            format!(
                "ALT 1   {}     ALT 2   {}       Batteries   {} / {}",
                flag(element(sim, &s.generators, 0)),
                flag(element(sim, &s.generators, 1)),
                flag(element(sim, switches, 0)),
                flag(element(sim, switches, 1))
            ),
            Tone::White,
        ));
    }
    body.push(Block::Gap);
    body.push(heading("START OBSERVATIONS"));
    if eng.started_running {
        body.push(one(
            "Engine already running at load. No start captured.",
            Tone::Grey,
        ));
    } else {
        body.push(one(
            format!(
                "Prestart peaks   {} GPH     {} psi fuel",
                fixed(eng.prime_max, 2),
                fixed(eng.max_psi, 1)
            ),
            Tone::White,
        ));
        body.push(one(
            format!(
                "Cranking   {} s       Starter cooldown   {} s",
                fixed(eng.crank_max, 1),
                fixed(f.engine_transients.cooldown_s, 0)
            ),
            Tone::White,
        ));
        let waiting = if eng.started { Tone::Amber } else { Tone::Grey };
        body.push(line(vec![
            if eng.first_pressure >= 0.0 {
                text(
                    format!(
                        "Oil after firing     >1 psi   {} s",
                        fixed(eng.first_pressure, 2)
                    ),
                    Tone::White,
                )
            } else {
                text("Oil pressure rise   ---", waiting)
            },
            if eng.pressure25 >= 0.0 {
                text(
                    format!("25 psi   {} s", fixed(eng.pressure25, 2)),
                    Tone::White,
                )
            } else {
                text("25 psi   ---", waiting)
            },
        ]));
    }
    body.push(Block::Gap);
    body.push(heading("MAGNETO CHECK     /     parked, above 1,150 RPM"));
    if eng.both != 0.0 {
        let mut runs = vec![text(
            format!("Both   {} RPM", fixed(eng.both, 0)),
            Tone::White,
        )];
        for i in 0..2 {
            runs.push(text(
                format!("{} drop", if i != 0 { "Right" } else { "Left" }),
                Tone::White,
            ));
            runs.push(if eng.measured[i] {
                text(fixed(eng.drop[i], 0), Tone::White)
            } else {
                text("---", Tone::Grey)
            });
        }
        body.push(Block::Table {
            header: Vec::new(),
            rows: vec![runs],
        });
    } else {
        body.push(one("Awaiting run-up on both magnetos.", Tone::Grey));
    }
    body.push(Block::Gap);
    body.push(heading("CONDITION EFFECTS"));
    if active {
        body.push(one(
            format!(
                "Oil supply  {}%      Governor fault  {}     Power loss  {}%",
                fixed(f.effects.oil_supply * 100.0, 0),
                if f.governor_failure != 0.0 {
                    "YES"
                } else {
                    "--"
                },
                fixed(f.loss * 100.0, 1)
            ),
            if f.effects.starvation != 0.0 {
                Tone::Red
            } else {
                Tone::White
            },
        ));
    } else {
        body.push(one("Condition effects suspended", Tone::Grey));
    }
    let restricted = f.restricted != 0.0;
    let bypassed = f.bypassed != 0.0;
    let tone = if !restricted {
        Tone::Grey
    } else if bypassed {
        Tone::Green
    } else {
        Tone::Amber
    };
    let state = if !restricted {
        "Intake normal"
    } else if f.running == 0.0 {
        "Test selected"
    } else if bypassed {
        "ALT AIR bypass"
    } else {
        "Restricted"
    };
    body.push(Block::Gap);
    body.push(Block::Controls {
        columns: 1,
        items: vec![Some(
            Control::new(
                13,
                if restricted {
                    text("Clear intake restriction", Tone::Amber)
                } else {
                    text("Simulate restricted intake", Tone::Cyan)
                },
            )
            .with_state(text(state, tone))
            .enabled(!click_blocked(rt)),
        )],
    });
}

fn braking_log(rt: &Runtime, body: &mut Vec<Block>) {
    const LABELS: [&str; 5] = ["STANDBY", "ARMED", "ROLLING", "STOPPED", "REJECTED"];
    let s = &rt.study;
    let r = &s.recorder;
    let n = r.phase as i32;
    body.push(heading(format!(
        "LANDING ROLL     /     {}",
        if s.brake_phase < 0.0 {
            "NO WHEEL DATA"
        } else {
            LABELS[n as usize]
        }
    )));
    body.push(one(
        "Ground path from first main-wheel contact to rest",
        Tone::Grey,
    ));
    if n == 2 || n == 3 {
        body.push(one(format!("{} ft", fixed(r.roll_ft, 0)), Tone::White));
        body.push(Block::Gap);
        body.push(one(
            "Mean deceleration     /     50 to 10 kt groundspeed",
            Tone::Grey,
        ));
        body.push(if r.decel_mps2 > 0.0 {
            one(format!("{} m/s^2", fixed(r.decel_mps2, 2)), Tone::White)
        } else {
            one("---", Tone::Grey)
        });
        body.push(Block::Gap);
        body.push(Block::Table {
            header: vec![
                text("Peak toe brake", Tone::Grey),
                text("Peak skid under braking", Tone::Grey),
            ],
            rows: vec![vec![
                text(format!("{} %", fixed(r.peak_brake * 100.0, 1)), Tone::White),
                text(
                    format!("{} %", fixed(r.peak_skid * 100.0, 1)),
                    if r.peak_skid > 0.18 {
                        Tone::Amber
                    } else {
                        Tone::White
                    },
                ),
            ]],
        });
    } else {
        body.push(if n == 4 {
            one(
                "Contact or sample interrupted. Roll discarded.",
                Tone::Amber,
            )
        } else {
            one("No completed landing.", Tone::Grey)
        });
        body.push(Block::Gap);
        body.push(one(
            "Arms after 3 s airborne above 50 kt groundspeed.",
            Tone::White,
        ));
        body.push(one(
            "Touch down above 50 kt and stop to finish the record.",
            Tone::White,
        ));
    }
    body.push(Block::Gap);
    body.push(heading("SIMULATOR INPUTS"));
    body.push(one(
        "Toe brake shows the larger pedal command on either side.",
        Tone::Grey,
    ));
    body.push(one(
        "Pedal force and hydraulic line pressure are unmeasured.",
        Tone::Grey,
    ));
}

/// Whether the standby barometer buttons act now.
fn baro_usable(rt: &Runtime) -> bool {
    rt.eis.registered != 0.0 && (rt.electrics.volts[1] > 12.0 || rt.electrics.volts[2] > 12.0)
}

/// The crew alerting list, the same messages and order as the displays,
/// with acknowledgement and the practice faults.
fn crew_alerts(rt: &Runtime, enabled: bool, body: &mut Vec<Block>) {
    let cas = &rt.cas.cas;
    let level_word = |l: Level| match l {
        Level::Warning => "WARNING",
        Level::Caution => "CAUTION",
        Level::Advisory => "ADVISORY",
    };
    body.push(Block::Heading(
        text("CREW ALERTS", Tone::Cyan),
        Some(text(
            format!(
                "{} warning   {} caution   {} advisory   {} new",
                cas.count(Level::Warning),
                cas.count(Level::Caution),
                cas.count(Level::Advisory),
                cas.pending_count()
            ),
            Tone::White,
        )),
    ));
    let rows: Vec<Vec<Text>> = if !cas.has_alerts() {
        vec![vec![text("No messages", Tone::Grey)]]
    } else {
        cas.lines()
            .iter()
            .map(|e| {
                let tone = health(f64::from(e.level as u8));
                vec![
                    text(e.text(), tone),
                    text(level_word(e.level), tone),
                    text(if e.acked { "seen" } else { "NEW" }, Tone::White),
                    text(e.sentence(), Tone::Grey),
                ]
            })
            .chain(cas.messages().iter().map(|m| {
                let status = if !m.active {
                    "cleared"
                } else if m.acked {
                    "seen"
                } else {
                    "NEW"
                };
                let tone = if m.active { Tone::White } else { Tone::Grey };
                vec![
                    text(m.id.title(), tone),
                    text("MESSAGE", tone),
                    text(status, tone),
                    text(m.id.detail(), Tone::Grey),
                ]
            }))
            .collect()
    };
    body.push(Block::Table {
        header: Vec::new(),
        rows,
    });
    let (label, level, _) = cas.softkey();
    let ack = Control::new(
        CAS_ACK,
        text(
            if level.is_some() || cas.message_pending() {
                format!("Acknowledge {}", label.to_lowercase())
            } else if cas.any_window() {
                "Close Alerts window".to_owned()
            } else {
                "Open Alerts window".to_owned()
            },
            level.map_or(Tone::Cyan, |l| health(f64::from(l as u8))),
        ),
    );
    body.push(Block::Controls {
        columns: 1,
        items: vec![Some(ack.enabled(enabled))],
    });
    body.push(heading("PRACTICE FAULTS"));
    body.push(Block::Controls {
        columns: 3,
        items: PRACTICE
            .iter()
            .map(|&id| {
                let on = cas.practice[id.index()] != 0;
                Some(
                    Control::new(
                        CAS_PRACTICE + id.index() as u32,
                        text(id.spec().text, if on { Tone::Amber } else { Tone::White }),
                    )
                    .enabled(enabled),
                )
            })
            .collect(),
    });
    body.push(Block::Note(text(
        "Messages follow the aircraft's systems; a lost sensor drops only its own. Practice faults stand in for failures the simulator cannot make.",
        Tone::Grey,
    )));
}

fn alert_list(rt: &Runtime, body: &mut Vec<Block>) {
    let sim = &*rt.sim;
    let s = &rt.study;
    let a = &s.alerts;
    let eis = &rt.eis;
    let enabled = !click_blocked(rt);
    crew_alerts(rt, enabled, body);
    body.push(Block::Gap);
    body.push(heading("SIMULATED SENSOR INPUTS"));
    let brake_f = if s.brake_test == 2.0 {
        300.0
    } else if s.brake_test == 1.0 {
        280.0
    } else {
        a.brake_f
    };
    let brake = Control::new(
        24,
        text(
            format!(
                "Brake    {}  {} F",
                if s.brake_test != 0.0 {
                    "TEST"
                } else {
                    "estimate"
                },
                fixed(brake_f, 0)
            ),
            if s.brake_test != 0.0 {
                Tone::Amber
            } else {
                Tone::White
            },
        ),
    );
    let co = Control::new(
        23,
        text(
            format!(
                "CO    {}",
                if s.co_test != 0.0 {
                    "TEST   60 ppm"
                } else {
                    "Test off"
                }
            ),
            if s.co_test != 0.0 {
                Tone::Amber
            } else {
                Tone::White
            },
        ),
    );
    body.push(Block::Controls {
        columns: 2,
        items: vec![Some(brake.enabled(enabled)), Some(co.enabled(enabled))],
    });
    body.push(Block::Note(text(
        "Select a test to cycle its input. Brake temperature is approximate.",
        Tone::Grey,
    )));
    body.push(Block::Gap);
    body.push(Block::Heading(
        text("STANDBY BARO", Tone::Cyan),
        eis.standby_baro.bound().then(|| {
            text(
                format!("{} inHg", fixed(f64::from(eis.standby_baro.scalar(sim)), 2)),
                Tone::White,
            )
        }),
    ));
    let baro = enabled && baro_usable(rt);
    body.push(Block::Controls {
        columns: 3,
        items: [
            (BARO_DOWN, "- .01"),
            (BARO_UP, "+ .01"),
            (BARO_SYNC, "SYNC"),
        ]
        .map(|(id, label)| Some(Control::new(id, text(label, Tone::Cyan)).enabled(baro)))
        .to_vec(),
    });
    if rt.standby.bound {
        let m = &rt.standby.model;
        let tone = if !m.showing() || m.low_battery() {
            Tone::Amber
        } else {
            Tone::Grey
        };
        body.push(Block::Note(text(
            format!("MD302  {}", crate::standby::describe(rt)),
            tone,
        )));
    }
    body.push(Block::Gap);
    body.push(heading("CABIN AIR"));
    let cabin = &s.cabin;
    let air = if !cabin.powered {
        "Controls off"
    } else if cabin.recirc {
        "Recirculate"
    } else if cabin.blower == 0.0 {
        "Ram air"
    } else {
        "Fresh air"
    };
    body.push(one(
        format!(
            "Blower  {} / 3    Heat  {}%    A/C  {}    {}",
            fixed(cabin.blower, 0),
            fixed(100.0 * cabin.hot, 0),
            if cabin.ac { "ON" } else { "OFF" },
            air
        ),
        Tone::White,
    ));
    const ROUTES: [&str; 5] = ["Panel", "Panel + feet", "All three", "Defrost", "Recirc"];
    body.push(Block::Controls {
        columns: 5,
        items: ROUTES
            .into_iter()
            .enumerate()
            .map(|(i, route)| {
                let id = OUTLET + i as u32;
                let (chosen, usable) = if id == RECIRC {
                    (cabin.recirc, cabin.can_recirc)
                } else {
                    (cabin.outlet as usize == i, cabin.powered)
                };
                Some(
                    Control::new(
                        id,
                        text(
                            route,
                            if chosen && usable {
                                Tone::Cyan
                            } else {
                                Tone::Grey
                            },
                        ),
                    )
                    .selected(chosen)
                    .enabled(enabled && usable),
                )
            })
            .collect(),
    });
    let valve = |open| if open { "open" } else { "closed" };
    body.push(one(
        format!(
            "Floor valve  {}     Windshield valve  {}",
            valve(cabin.floor()),
            valve(cabin.windshield())
        ),
        Tone::Grey,
    ));
    body.push(Block::Gap);
    body.push(Block::Controls {
        columns: 2,
        items: vec![
            Some(
                Control::new(
                    25,
                    text(
                        format!(
                            "12V device   {}",
                            if s.socket != 0.0 {
                                "36 W connected"
                            } else {
                                "Unplugged"
                            }
                        ),
                        Tone::Cyan,
                    ),
                )
                .enabled(enabled),
            ),
            None,
        ],
    });
    body.push(one(
        format!(
            "Extra load   M1 {} A    M2 {} A",
            fixed(s.added[0], 1),
            fixed(s.added[1], 1)
        ),
        Tone::Grey,
    ));
}

/// The tab names, in tab order.
pub const TABS: [&str; 6] = [
    "Walkaround",
    "Electrical",
    "Guidance",
    "Start",
    "Braking",
    "Alerts",
];

/// What the window shows: the tab bar, then the selected tab.
pub fn page(rt: &Runtime) -> Page {
    let mut page = Page {
        tabs: TABS.map(str::to_owned).to_vec(),
        tab: usize::try_from(rt.study.tab).unwrap_or(0),
        ..Page::default()
    };
    let f = &rt.flight;
    if f.enabled == 0.0
        || f.matched == 0.0
        || !f.have_sample
        || rt.refs.replay.integer(&*rt.sim) != 0
    {
        page.body.push(one(
            "Waiting for an active Field Edition flight.",
            Tone::Amber,
        ));
        return page;
    }
    match rt.study.tab {
        PANEL => buses_panel(rt, &mut page.body),
        MODES => guidance(rt, &mut page.body),
        ENGINE => engine_log(rt, &mut page.body),
        BRAKING => braking_log(rt, &mut page.body),
        ALERTS => alert_list(rt, &mut page.body),
        _ => ramp(rt, &mut page.body, &mut page.footer),
    }
    page
}

/// Carry out what the pilot did in the window. Each control keeps the
/// conditions it has always had; a refused one does nothing.
pub fn apply(rt: &mut Runtime, action: view::Action) {
    let id = match action {
        view::Action::Tab(tab) => {
            if tab < TABS.len() {
                rt.study.tab = tab as i32;
            }
            return;
        }
        view::Action::Press(id) => id,
        view::Action::Secondary(_) => return,
    };
    let sim = rt.sim.clone();
    match id {
        // Walkaround items and the intake test check their own conditions.
        4..=13 => operate(rt, id as i32),
        _ if click_blocked(rt) => {}
        CAS_ACK => {
            crate::cas::press(rt);
        }
        23..=25 => operate(rt, id as i32),
        _ if (CAS_PRACTICE..CAS_PRACTICE + sr20g6_core::cas::COUNT as u32).contains(&id) => {
            rt.cas
                .cas
                .toggle_practice(Id::ALL[(id - CAS_PRACTICE) as usize]);
        }
        _ if (FAULT..FAULT + FAULT_LABEL.len() as u32).contains(&id) => {
            let state = &mut rt.electrics.fault[(id - FAULT) as usize];
            *state = if *state != 0.0 { 0.0 } else { 1.0 };
        }
        _ if (PART..PART + rt.electrics.parts.len() as u32).contains(&id) => {
            electrics::toggle_part(rt, (id - PART) as i32)
        }
        BREAKER_WINDOW => breaker_panel::toggle(rt),
        GROUND_POWER => electrics::toggle_ground(rt),
        RESET => {
            electrics::reset(rt);
            rt.study.co_test = 0.0;
            rt.study.brake_test = 0.0;
            rt.flight.restricted = 0.0;
            rt.flight.bypassed = 0.0;
        }
        BARO_DOWN | BARO_UP | BARO_SYNC if baro_usable(rt) => {
            if id == BARO_SYNC {
                rt.eis.last_baro = f64::NAN;
            } else {
                let cmd = sim.find_command(if id == BARO_DOWN {
                    "sim/instruments/barometer_stby_down"
                } else {
                    "sim/instruments/barometer_stby_up"
                });
                if !cmd.is_null() {
                    sim.command_once(cmd);
                }
            }
        }
        OUTLET..=RECIRC => operate(rt, super::cabin::FIRST + (id - OUTLET) as i32),
        _ => {}
    }
}
