//! The narrow engine strip: beside the map, on the fuel and loading pages
//! and on the pilot's display in reversion.
//!
//! Gauge sizes and positions follow the engine strip figures of Garmin
//! 190-02183-03 Rev A (the four-cylinder SR20) and 190-00820-12 Rev B, with
//! SR20 indications and scales. The gauges are the shared G1000 widgets. The
//! instrument font strikes advance 8, 11 and 14 texels.
use super::{
    display::{
        Align, BACKGROUND, BAND_GREEN, BLACK, Band, CYLINDER_GREEN, Fmt, Pen, limits, warning_color,
    },
    scene::{Arc, Bar, Graduations, Rail, Tape, Tick},
};
use crate::runtime::Runtime;
use sr20g6_core::{
    eis::{CYAN, GRAY, RED, WHITE, YELLOW, fuel_ink},
    num::max,
};
use xplane_g1000::{
    Layer,
    widgets::{BarStyle, CylinderBars, LinearScale, hottest},
};

/// Box behind the number of the hottest cylinder, as the pilot's guide
/// figures print it.
const HOTTEST: u32 = 0xffd8d79a;

const SMALL: i32 = 8;
const MEDIUM: i32 = 11;
const LARGE: i32 = 14;

/// A reading right-aligned at the margin so its digits stay put as it changes
/// sign or gains a digit. Leaves a few pixels around red and amber backgrounds.
#[allow(clippy::too_many_arguments)]
pub(super) fn digits(
    p: &mut Pen,
    baseline: f32,
    step: i32,
    band: Band,
    failed: bool,
    fmt: Fmt,
    value: f64,
    right: f32,
) {
    let mut step = step;
    let unit = step as f32;
    if failed || !value.is_finite() || band == Band::Invalid {
        p.flag(right - 22.0, baseline - 0.74 * unit, 18.0, 0.68 * unit);
        return;
    }
    let n = fmt.text(value).len() as i32;
    if !(1..=6).contains(&n) {
        p.flag(right - 22.0, baseline - 0.74 * unit, 18.0, 0.68 * unit);
        return;
    }
    if n * step > 48 {
        step = SMALL;
    }
    // The fixed cell spans the decimal point, sign and spaces as well.
    p.number(
        right - 0.5 * (n * step) as f32,
        baseline,
        step,
        limits::readout(band),
        fmt,
        value,
    );
}

/// The part of the pilot display's percent power field that is drawn over:
/// left, top, right, bottom. It lies inside the field's border and around
/// the simulator's own text, which spans about x 72 to 195 and y 18 to 35.
pub(super) const POWER_FIELD: [u16; 4] = [60, 8, 220, 48];

/// Percent power in the pilot display's field, where the simulator writes
/// its own figure. That figure is shaft power over the simulator's power
/// limit, which the engine deck trims in flight, so it drifts several points
/// from the engine pages. This one is the same reading the strip shows.
pub(super) fn power_field(p: &mut Pen, rt: &Runtime) {
    let e = &rt.eis;
    let power_pct = e.power_value(rt.flight.power_pct, e.bad_oat);
    let [l, t, r, b] = POWER_FIELD.map(f32::from);
    p.rect(l, t, r, b, BACKGROUND);
    // The caption keeps its place; the number grows to the left of it.
    p.text_at(137.0, 35.0, MEDIUM, WHITE, "Power", Align::Left);
    let failed = !e.power_available() || !power_pct.is_finite();
    if failed {
        p.flag(107.0, 27.0, 20.0, 9.0);
        return;
    }
    let text = format!("{}%", Fmt::Whole.text(max(0.0, power_pct)));
    p.live(|p| p.text_at(128.0, 35.0, LARGE, WHITE, &text, Align::Right));
}

fn power(p: &mut Pen, rt: &Runtime, (bad_adc, bad_oat): (bool, bool)) {
    let e = &rt.eis;
    let power_pct = e.power_value(rt.flight.power_pct, bad_oat);
    let scale = limits::POWER_SCALE;
    let failed = e.bad_gea || bad_adc || e.bad_map || e.bad_rpm || !power_pct.is_finite();
    // A thick green band inside a white rim that turns in at both ends. The
    // pointer turns about the lower centre of the arc, inside the band.
    p.arc(
        Arc {
            center: [75.5, 133.0],
            band: [59.0, 6.0],
            range: [scale.low as f32, scale.high as f32],
            start_degrees: 180.0,
            sweep_degrees: 139.0,
            bands: vec![(scale.low as f32, scale.high as f32, BAND_GREEN)],
            rim: [63.0, 2.0],
            foot: 51.0,
            pointer: [55.0, 35.0, 7.0],
        },
        GRAY,
        (!failed).then_some((power_pct, WHITE)),
    );
    if failed {
        p.flag(69.0, 101.0, 32.0, 14.0);
    }
    p.label(73.0, 140.0, MEDIUM, WHITE, "% Pwr");
    digits(
        p,
        140.0,
        LARGE,
        limits::power(power_pct),
        failed,
        Fmt::Whole,
        max(0.0, power_pct),
        143.0,
    );
}

fn fuel_bars(p: &mut Pen, rt: &Runtime, lean: f64, bad_adc: bool) {
    let e = &rt.eis;
    let f = &rt.flight;
    let el = &rt.electrics;
    let tank = limits::TANK_SCALE;
    let flow = limits::FLOW_SCALE;
    // Three texels a gallon above the red zero line.
    let quantity = LinearScale {
        range: [tank.low as f32, tank.high as f32],
        positions: [309.0, 225.0],
    };
    for i in 0..2 {
        let right = i == 1;
        let center = if right { 57.0 } else { 22.0 };
        let mut ticks: Vec<Tick> = (5..=25)
            .step_by(5)
            .map(|v| Tick {
                value: v as f32,
                length: 15.0,
                thickness: 1.0,
                ink: GRAY,
            })
            .collect();
        ticks.push(Tick {
            value: tank.low as f32,
            length: 16.0,
            thickness: 2.0,
            ink: RED,
        });
        // The tapes mirror each other about the scale numbers between them.
        let tape = Tape {
            x: if right { 52.0 } else { 26.0 },
            scale: quantity,
            bands: vec![
                (tank.low as f32, tank.green_low as f32, YELLOW),
                (tank.green_low as f32, tank.high as f32, BAND_GREEN),
            ],
            band_width: if right { 8.0 } else { -8.0 },
            rail_width: 1.0,
            pointer: [3.0, 14.5, 6.0],
            ticks,
        };
        let alert = limits::tank_alert(f.fuel_gal[i], f.fuel_gal[1 - i]);
        let failed = e.bad_gea || e.bad_qty || alert == Band::Invalid;
        p.tape(
            tape,
            GRAY,
            (!failed).then_some((f.fuel_gal[i], warning_color(alert))),
        );
        if failed {
            p.flag_ink(center, 267.0, 10.0, 38.0, RED);
        }
        let level = if e.bad_gea || e.bad_qty {
            0.0
        } else {
            el.fuel_side[i]
        };
        let side = if right { "R" } else { "L" };
        let text = if level != 0.0 {
            format!("{side} LO")
        } else {
            side.to_owned()
        };
        p.live(|p| p.label(center, 329.0, SMALL, fuel_ink(level), &text));
    }
    p.label(
        40.0,
        quantity.position(tank.high as f32) + 2.0,
        SMALL,
        WHITE,
        "F",
    );
    for v in (0..=25).step_by(5) {
        let y = quantity.position(v as f32) + 5.0;
        p.label(40.0, y, SMALL, WHITE, &v.to_string());
    }
    let low = if e.bad_gea { 0.0 } else { el.low_total };
    p.layer = Layer::Indications;
    p.label(
        40.0,
        346.0,
        SMALL,
        fuel_ink(low),
        if low != 0.0 { "LOW TOT" } else { "GAL" },
    );
    p.layer = Layer::Background;

    let scheduled = !bad_adc
        && !e.bad_gea
        && !e.bad_flow
        && f.climb_flow > 0.0
        && f.climb_flow <= flow.green_high;
    let rate = LinearScale {
        range: [flow.low as f32, flow.high as f32],
        positions: [305.0, 220.0],
    };
    // The normal range follows the altitude, so it is live under the pointer.
    if scheduled {
        let top = rate.position(f.climb_flow as f32);
        p.live(|p| p.rect(112.0, top, 120.0, 305.0, BAND_GREEN));
    }
    let band = limits::flow(
        f.gph,
        if scheduled {
            f.climb_flow
        } else {
            flow.green_high
        },
    );
    let failed = e.bad_gea || e.bad_flow || band == Band::Invalid;
    let stub = |value: f64| Tick {
        value: value as f32,
        length: 15.0,
        thickness: 1.0,
        ink: GRAY,
    };
    p.tape(
        Tape {
            x: 120.0,
            scale: rate,
            bands: Vec::new(),
            band_width: -8.0,
            rail_width: 1.0,
            pointer: [3.0, 14.0, 6.0],
            ticks: vec![stub(flow.low), stub(flow.high)],
        },
        GRAY,
        (!failed).then_some((f.gph, WHITE)),
    );
    if failed {
        p.flag(111.0, 263.0, 20.0, 46.0);
    } else {
        if lean > 0.0 && lean <= flow.high {
            let y = rate.position(lean as f32);
            p.live(|p| {
                p.rect(107.0, y - 2.5, 125.0, y + 2.5, BACKGROUND);
                p.rect(108.0, y - 1.5, 124.0, y + 1.5, CYAN);
            });
        }
        p.number(
            107.0,
            327.0,
            MEDIUM,
            limits::readout(band),
            Fmt::Tenths,
            f.gph,
        );
    }
    p.label(107.0, 346.0, SMALL, WHITE, "FFlow GPH");
}

fn oil_bar(p: &mut Pen, rt: &Runtime, temp: bool) {
    let e = &rt.eis;
    let scale = if temp {
        limits::OIL_TEMP_SCALE
    } else {
        limits::OIL_PRESSURE_SCALE
    };
    // Top of the hairline the bands stand on.
    let base: f32 = if temp { 429.0 } else { 476.0 };
    let [low, high, green_low, green_high] =
        [scale.low, scale.high, scale.green_low, scale.green_high].map(|v| v as f32);
    let bands = if temp {
        vec![(green_low, green_high, BAND_GREEN), (green_high, high, RED)]
    } else {
        vec![
            (low, 25.0, RED),
            (25.0, green_low, YELLOW),
            (green_low, green_high, BAND_GREEN),
            (green_high, high, YELLOW),
        ]
    };
    let v = if temp { rt.flight.oil_f } else { e.oil_psi };
    let band = if temp {
        limits::oil_temp(v)
    } else {
        limits::oil_pressure(v, if e.bad_rpm { f64::NAN } else { rt.flight.rpm })
    };
    let failed =
        e.bad_gea || (if temp { e.bad_oil_t } else { e.bad_oil_p }) || band == Band::Invalid;
    p.bar(
        Bar {
            y: base,
            scale: LinearScale {
                range: [low, high],
                positions: [7.0, 141.0],
            },
            bands,
            style: BarStyle::BAND,
        },
        GRAY,
        (!failed).then_some((v, WHITE)),
    );
    if failed {
        p.flag(75.0, base - 8.0, 59.0, 7.0);
    }
    p.label(
        if temp { 31.0 } else { 35.0 },
        base - 22.0,
        SMALL,
        WHITE,
        if temp { "Oil \u{b0}F" } else { "Oil PSI" },
    );
    digits(p, base - 22.0, MEDIUM, band, failed, Fmt::Whole, v, 143.0);
}

fn temperatures(p: &mut Pen, rt: &Runtime, is_cht: bool, fuel_page: bool) {
    // The marked EGT range is 1000-1600 F (POH 7-35). The hottest value stays
    // readable even when every bar is below the first tick.
    let e = &rt.eis;
    let values = if is_cht {
        &rt.flight.cht_f
    } else {
        &rt.flight.egt_f
    };
    let base: f32 = if is_cht {
        599.0
    } else if fuel_page {
        698.0
    } else {
        702.0
    };
    let (lo, hi) = if is_cht {
        (limits::CHT_SCALE.low, limits::CHT_SCALE.high)
    } else {
        (limits::EGT_SCALE.green_low, limits::EGT_SCALE.green_high)
    };
    let scale = LinearScale {
        range: [lo as f32, hi as f32],
        positions: [base, base - 60.0],
    };
    let bars = CylinderBars {
        first: 21.0,
        pitch: 28.4,
        width: 14.0,
        scale,
    };
    // Eight intervals with every other graduation short for the heads, six
    // equal intervals for the exhausts.
    let count = if is_cht { 8 } else { 6 };
    let marks = |short: bool| -> Vec<f32> {
        (0..=count)
            .filter(|i| (is_cht && i % 2 != 0) == short)
            .map(|i| (lo + (hi - lo) * f64::from(i) / f64::from(count)) as f32)
            .collect()
    };
    p.rail(
        Rail {
            x: 142.0,
            scale,
            width: 2.0,
            bands: if is_cht {
                vec![(465.0, hi as f32, RED), (435.0, 465.0, YELLOW)]
            } else {
                Vec::new()
            },
            band: [-7.0, 6.0],
            ticks: vec![
                Graduations {
                    values: marks(false),
                    reach: -13.0,
                    thickness: 2.0,
                },
                Graduations {
                    values: marks(true),
                    reach: -7.0,
                    thickness: 1.0,
                },
            ],
        },
        GRAY,
    );
    let failed = e.bad_gea || (if is_cht { e.bad_cht } else { e.bad_egt });
    let hot = if failed {
        None
    } else {
        hottest(&values.map(|v| v as f32))
    };
    p.layer = Layer::Indications;
    for (i, &v) in values.iter().enumerate() {
        let x = bars.center(i);
        if failed || !v.is_finite() {
            p.flag(x, base - 30.0, 7.0, 25.0);
        } else if scale.position(v as f32) < base {
            let band = if is_cht {
                limits::cht(v)
            } else {
                limits::egt(v)
            };
            let ink = if band == Band::Green {
                CYLINDER_GREEN
            } else {
                warning_color(band)
            };
            p.column(&bars, i, v as f32, ink);
        }
        let is_hot = hot == Some(i);
        if is_hot {
            p.rect(x - 5.0, base + 1.0, x + 5.0, base + 16.0, HOTTEST);
        }
        p.label(
            x,
            base + 13.0,
            SMALL,
            if is_hot { BLACK } else { WHITE },
            &(i + 1).to_string(),
        );
    }
    p.layer = Layer::Background;
    p.label(
        33.0,
        base + 35.0,
        SMALL,
        WHITE,
        if is_cht { "CHT \u{b0}F" } else { "EGT \u{b0}F" },
    );
    let v = hot.map_or(f64::NAN, |i| values[i]);
    let band = if is_cht {
        limits::cht(v)
    } else {
        limits::egt(v)
    };
    digits(
        p,
        base + 35.0,
        MEDIUM,
        band,
        hot.is_none(),
        Fmt::Whole,
        v,
        139.0,
    );
}

/// Common top of the engine and system strips.
pub(super) fn upper(
    p: &mut Pen,
    rt: &Runtime,
    alerts: &limits::Timers,
    fuel_page: bool,
    air: (bool, bool),
) {
    let e = &rt.eis;
    let f = &rt.flight;
    p.rect(
        0.0,
        57.0,
        151.0,
        if fuel_page { 738.0 } else { 742.0 },
        BACKGROUND,
    );
    power(p, rt, air);
    p.label(20.5, 170.0, MEDIUM, WHITE, "RPM");
    digits(
        p,
        170.0,
        MEDIUM,
        limits::rpm(f.rpm, alerts),
        e.bad_gea || e.bad_rpm,
        Fmt::Whole,
        limits::display_rpm(f.rpm),
        143.0,
    );
    p.label(42.5, 200.0, MEDIUM, WHITE, "Man \"Hg");
    let map = f.indicated_map_inhg();
    digits(
        p,
        200.0,
        MEDIUM,
        limits::manifold(map),
        e.bad_gea || e.bad_map,
        Fmt::Tenths,
        map,
        143.0,
    );
}

/// Draw the strip. `fuel_page` shortens it to clear the fuel and loading
/// pages' softkey labels.
pub(super) fn narrow(
    p: &mut Pen,
    rt: &Runtime,
    lean: f64,
    alerts: &limits::Timers,
    fuel_page: bool,
    air: (bool, bool),
) {
    let e = &rt.eis;
    let el = &rt.electrics;
    upper(p, rt, alerts, fuel_page, air);
    p.rect(3.0, 209.0, 145.0, 210.0, GRAY);
    fuel_bars(p, rt, lean, air.0);
    p.rect(3.0, 353.0, 145.0, 354.0, GRAY);
    p.layer = Layer::Indications;
    if !e.bad_gea && !e.bad_qty && el.imbalance != 0.0 {
        p.label(26.0, 376.0, SMALL, fuel_ink(el.imbalance), "IMBAL");
        p.label(72.0, 376.0, SMALL, WHITE, "Used");
    } else {
        p.label(48.0, 376.0, MEDIUM, WHITE, "GAL Used");
    }
    p.layer = Layer::Background;
    digits(
        p,
        376.0,
        MEDIUM,
        Band::White,
        !e.used_gal.is_finite() || e.used_gal < 0.0,
        Fmt::Tenths,
        e.used_gal,
        143.0,
    );
    p.rect(3.0, 383.0, 145.0, 384.0, GRAY);
    oil_bar(p, rt, true);
    oil_bar(p, rt, false);
    p.label(45.5, 503.0, MEDIUM, WHITE, "Batt1 A");
    let amps = e.current_a[2];
    digits(
        p,
        503.0,
        MEDIUM,
        limits::amps(amps, limits::Source::Battery, alerts),
        e.bad_gea,
        Fmt::Signed,
        if amps.abs() < 0.5 { 0.0 } else { amps.round() },
        143.0,
    );
    p.label(51.0, 531.0, MEDIUM, WHITE, "EssBus V");
    digits(
        p,
        531.0,
        MEDIUM,
        limits::volts(e.bus_v[0], limits::Bus::Essential),
        e.bad_gea,
        Fmt::Tenths,
        e.bus_v[0],
        143.0,
    );
    temperatures(p, rt, true, fuel_page);
    temperatures(p, rt, false, fuel_page);
}
