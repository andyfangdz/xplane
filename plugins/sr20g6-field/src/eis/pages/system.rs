//! Combined flight display, ENGINE > SYSTEM (Garmin 190-02183-03 Rev A,
//! Figure 3-20, SR20 column). Only the lower part of the strip changes.
use super::{
    display::{
        Align, Band, Fmt, Pen,
        limits::{self, Bus, Source},
        warning_color,
    },
    strip,
};
use crate::runtime::Runtime;
use sr20g6_core::eis::{GRAY, WHITE};

const LEFT: f32 = 5.0;
const RIGHT: f32 = 145.0;
const SMALL: i32 = 8;
const MEDIUM: i32 = 11;

fn heading(p: &mut Pen, y: f32, title: &str) {
    let margin = 0.5 * title.len() as f32 * MEDIUM as f32 + 3.0;
    p.rect(3.0, y, 75.0 - margin, y + 1.0, GRAY);
    p.rect(75.0 + margin, y, 147.0, y + 1.0, GRAY);
    p.label(75.0, y + 7.0, MEDIUM, WHITE, title);
}

fn label(p: &mut Pen, y: f32, name: &str) {
    p.text_at(LEFT, y, SMALL, WHITE, name, Align::Left);
}

fn calculated(p: &mut Pen, y: f32, value: f64, band: Band, steady: bool) {
    if !value.is_finite() || !(-999.9..=9999.9).contains(&value) {
        p.live(|p| p.text_at(RIGHT, y, MEDIUM, WHITE, "---", Align::Right));
    } else if steady {
        // Fuel at destination is the exception to flashing warnings.
        let text = Fmt::Tenths.text(value);
        let size = if text.len() > 4 { SMALL } else { MEDIUM };
        p.live(|p| p.text_at(RIGHT, y, size, warning_color(band), &text, Align::Right));
    } else {
        strip::digits(p, y, MEDIUM, band, false, Fmt::Tenths, value, RIGHT);
    }
}

fn fuel(p: &mut Pen, rt: &Runtime) {
    let e = &rt.eis;
    let f = &e.stats;
    heading(p, 219.0, "Fuel Calc");
    label(p, 249.0, "GAL Dest");
    let dest = f.destination(e.forecast.hours, rt.flight.gph);
    calculated(p, 249.0, dest, limits::totalizer(dest.max(0.0)), true);
    label(p, 276.0, "FFlow GPH");
    let flow = rt.flight.gph;
    strip::digits(
        p,
        276.0,
        MEDIUM,
        limits::flow(flow, limits::FLOW_SCALE.green_high),
        e.bad_gea || e.bad_flow,
        Fmt::Tenths,
        flow,
        RIGHT,
    );
    label(p, 303.0, "GAL Used");
    label(p, 330.0, "GAL Rem");
    let [left, right] = if e.bad_gea || e.bad_qty {
        [f64::NAN; 2]
    } else {
        rt.flight.fuel_gal
    };
    if e.bad_flow && !e.bad_gea {
        for y in [303.0, 330.0] {
            p.flag(121.0, y - 8.0, 18.0, 7.0);
        }
    } else {
        calculated(p, 303.0, f.used, Band::White, false);
        calculated(
            p,
            330.0,
            f.remaining,
            limits::fuel_total(f.remaining, left, right),
            false,
        );
    }
    label(p, 357.0, "Time Rem");
    p.live(|p| {
        let minutes = (f.hours * 60.0).round();
        let text = if (0.0..6000.0).contains(&minutes) {
            let m = minutes as u32;
            format!("{}+{:02}", m / 60, m % 60)
        } else {
            String::from("--:--")
        };
        p.text_at(RIGHT, 357.0, MEDIUM, WHITE, &text, Align::Right);
    });
    label(p, 384.0, "Econ NMPG");
    calculated(p, 384.0, f.economy, Band::White, false);
}

pub(super) fn draw(p: &mut Pen, rt: &Runtime, air: (bool, bool)) {
    let e = &rt.eis;
    strip::upper(p, rt, &e.delays, false, air);
    fuel(p, rt);
    heading(p, 403.0, "Electrical");
    for (idx, source, y, name) in [
        (2, Source::Battery, 434.0, "Batt1"),
        (0, Source::Alt1, 470.0, "Alt1"),
        (1, Source::Alt2, 497.0, "Alt2"),
    ] {
        label(p, y, name);
        p.text_at(RIGHT, y, MEDIUM, WHITE, "A", Align::Right);
        let raw = e.current_a[idx];
        let signed = if raw.abs() < 0.5 { 0.0 } else { raw.round() };
        strip::digits(
            p,
            y,
            MEDIUM,
            limits::amps(raw, source, &e.delays),
            e.bad_gea,
            Fmt::Signed,
            signed,
            126.0,
        );
    }
    for y in [445.0, 509.0] {
        p.rect(3.0, y, 147.0, y + 1.0, GRAY);
    }
    for (idx, bus, name) in [
        (0, Bus::Essential, "Ess Bus"),
        (1, Bus::Main1, "M. Bus 1"),
        (2, Bus::Main2, "M. Bus 2"),
    ] {
        let y = 535.0 + 27.0 * idx as f32;
        label(p, y, name);
        p.text_at(RIGHT, y, MEDIUM, WHITE, "V", Align::Right);
        let volts = e.bus_v[idx];
        strip::digits(
            p,
            y,
            MEDIUM,
            limits::volts(volts, bus),
            e.bad_gea,
            Fmt::Tenths,
            volts,
            126.0,
        );
    }
    heading(p, 608.0, "Misc");
    label(p, 640.0, "Eng Hrs");
    calculated(p, 640.0, rt.flight.condition.hours, Band::White, false);
}
