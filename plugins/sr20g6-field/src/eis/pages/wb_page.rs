//! The weight-and-balance page: graph, load editor and weight sheet.
//!
//! Readouts in the display font, after 190-02183-03 Rev A pp. 264-267. This
//! is the avionics planning calculator, independent of the simulator's own
//! loading menu, so there is no airline-style weight entry.
use super::{
    display::{Align, BACKGROUND, BLACK, Pen, advance},
    wb_graph::wb_graph,
    wb_load::wb_load,
};
use crate::runtime::Runtime;
use sr20g6_core::{
    eis::{CYAN, Ink, WHITE},
    wb::{self as w, Editor, Inputs, Result},
};

const AMBER: Ink = 0xff00bfff;

fn name(pen: &mut Pen, x: f32, y: f32, title: &str) {
    pen.text_at(x, y, 8, WHITE, title, Align::Left);
}

/// How one readout of the sheet is shown.
#[derive(Clone, Copy)]
struct Style {
    caution: bool,
    decimals: i32,
    ink: Ink,
    centered_cursor: bool,
    editing: bool,
}

const PLAIN: Style = Style {
    caution: false,
    decimals: 0,
    ink: WHITE,
    centered_cursor: false,
    editing: false,
};

fn caution(caution: bool) -> Style {
    Style { caution, ..PLAIN }
}

fn quantity(pen: &mut Pen, right: f32, y: f32, v: f64, suffix: &str, style: Style) {
    pen.live(|pen| quantity_here(pen, right, y, v, suffix, style));
}

fn quantity_here(pen: &mut Pen, right: f32, y: f32, v: f64, suffix: &str, style: Style) {
    let digits = if !v.is_finite() || v.abs() > 99999.0 {
        "----".to_owned()
    } else if style.decimals != 0 {
        format!("{v:.1}")
    } else {
        format!("{v:.0}")
    };
    let color = if style.caution && v.is_finite() {
        AMBER
    } else {
        style.ink
    };
    let end = right - advance(8, suffix) - 3.0;
    if style.centered_cursor {
        let start = end - advance(11, &digits);
        pen.rect(start - 2.0, y - 18.0, end + 2.0, y + 5.0, CYAN);
        if style.editing {
            pen.rect(start, y + 2.0, end, y + 4.0, BLACK);
        }
    }
    pen.text_at(
        end,
        y,
        11,
        if style.centered_cursor { BLACK } else { color },
        &digits,
        Align::Right,
    );
    pen.text_at(right, y, 8, color, suffix, Align::Right);
}

fn weights(pen: &mut Pen, input: &Inputs, r: &Result, state: &Editor) {
    pen.frame(155.0, 468.0, 705.0, 610.0, "Aircraft Weight and Balance");
    name(pen, 165.0, 495.0, "Basic Empty Weight");
    quantity(pen, 443.0, 495.0, w::EMPTY_LB, "LB", PLAIN);
    name(pen, 165.0, 521.0, "Zero Fuel Weight");
    quantity(
        pen,
        443.0,
        521.0,
        r.zero.lb,
        "LB",
        caution(r.zero.lb > w::MAX_TAKEOFF_LB),
    );
    name(pen, 165.0, 547.0, "Fuel on Board");
    let tenths = Style {
        decimals: 1,
        ..PLAIN
    };
    quantity(pen, 358.0, 547.0, input.remaining_gal, "GAL", tenths);
    quantity(
        pen,
        443.0,
        547.0,
        input.remaining_gal * w::FUEL_LB_PER_GAL,
        "LB",
        PLAIN,
    );
    name(pen, 165.0, 573.0, "Ramp Weight");
    quantity(
        pen,
        443.0,
        573.0,
        r.ramp.lb,
        "LB",
        caution(r.ramp.lb > w::MAX_RAMP_LB),
    );
    let pounds = |field, caution| Style {
        caution,
        ink: CYAN,
        centered_cursor: state.field == field,
        editing: state.editing,
        ..PLAIN
    };
    name(pen, 165.0, 599.0, "Taxi Fuel");
    quantity(
        pen,
        358.0,
        599.0,
        input.taxi_lb / w::FUEL_LB_PER_GAL,
        "GAL",
        tenths,
    );
    let over = input.taxi_lb > input.initial_gal * w::FUEL_LB_PER_GAL;
    quantity(pen, 443.0, 599.0, input.taxi_lb, "LB", pounds(7, over));
    name(pen, 466.0, 495.0, "Takeoff Weight");
    quantity(
        pen,
        693.0,
        495.0,
        r.takeoff.lb,
        "LB",
        caution(r.takeoff.lb > w::MAX_TAKEOFF_LB),
    );
    name(pen, 466.0, 521.0, "Current Weight");
    quantity(
        pen,
        693.0,
        521.0,
        r.current.lb,
        "LB",
        caution(!r.current.inside),
    );
    name(pen, 466.0, 547.0, "Station");
    quantity(
        pen,
        693.0,
        547.0,
        r.current.fs,
        "IN",
        Style {
            caution: !r.current.inside,
            decimals: 1,
            ..PLAIN
        },
    );
    name(pen, 466.0, 573.0, "MAC");
    quantity(
        pen,
        693.0,
        573.0,
        w::percent_mac(r.current.fs),
        "%",
        Style {
            caution: !r.current.inside,
            ..tenths
        },
    );
    pen.frame(155.0, 627.0, 705.0, 702.0, "Estimated Weight");
    #[allow(clippy::neg_cmp_op_on_partial_ord)]
    let low = r.landing_fuel_lb <= 0.0 || r.excess_lb <= 0.0;
    name(pen, 165.0, 660.0, "Est Landing Weight");
    quantity(
        pen,
        413.0,
        660.0,
        r.landing.lb,
        "LB",
        caution(r.landing.lb > w::MAX_LANDING_LB),
    );
    name(pen, 165.0, 687.0, "Est Landing Fuel");
    quantity(pen, 413.0, 687.0, r.landing_fuel_lb, "LB", caution(low));
    name(pen, 421.0, 660.0, "Fuel Reserves");
    quantity(pen, 610.0, 660.0, input.reserve_gal, "GAL", tenths);
    quantity(
        pen,
        693.0,
        660.0,
        input.reserve_gal * w::FUEL_LB_PER_GAL,
        "LB",
        pounds(6, false),
    );
    name(pen, 421.0, 687.0, "Excess Fuel");
    quantity(pen, 693.0, 687.0, r.excess_lb, "LB", caution(low));
}

/// Draw the page for the editor's stage, sheet and inputs.
pub(super) fn paint(pen: &mut Pen, rt: &Runtime, state: &Editor, input: &Inputs, result: &Result) {
    let e = &rt.eis;
    // Stay inside the centre title band; keep navigation data and radios.
    pen.rect(268.0, 33.0, 755.0, 54.0, BACKGROUND);
    pen.label(511.0, 49.0, 11, CYAN, "AUX - WEIGHT AND BALANCE");
    wb_graph(pen, result, state.zoom);
    wb_load(pen, &state.plan.load, state.field, state.editing);
    if !state.zoom {
        weights(pen, input, result, state);
    }
    if state.graph {
        pen.softkey(3, "ZOOM", state.zoom);
        pen.softkey(11, "BACK", false);
    } else {
        pen.softkey(1, if state.from_map { "BACK" } else { "ENGINE" }, false);
        pen.softkey(3, "GRAPH", false);
        if !e.bad_flow {
            pen.softkey(7, "FUEL", false);
        }
        pen.softkey(10, "UNDO", false);
        pen.softkey(11, "CONFIRM", false);
        if state.field >= 0 {
            pen.label(
                430.0,
                728.0,
                8,
                CYAN,
                if state.editing {
                    "ENT  Accept field     CLR  Cancel"
                } else {
                    "FMS  Select or edit     ENT  Accept field"
                },
            );
        } else if state.changed_fuel {
            pen.label(430.0, 728.0, 8, CYAN, "Fuel change pending");
        }
        if e.bad_flow {
            pen.label(861.0, 728.0, 8, AMBER, "Fuel data unavailable");
        } else if e.fuel_write_error {
            pen.label(861.0, 728.0, 8, AMBER, "Fuel change failed");
        } else if !state.plan.verified {
            pen.label(861.0, 728.0, 8, WHITE, "Verify imported seat split");
        }
    }
}
