//! Drawing helpers shared by every page, and the fuel and air data parts of
//! the full engine page.
//!
//! Garmin 190-02183-03 Rev A, figures 3-5 and 3-18. Positions are measured
//! from the upper-left of the display, y down, in display texels.
use super::scene::{Arc, Argb, Bar, Item, Rail, Scene, Shape, Softkey, Spacing, Tape, Tick};
use crate::runtime::Runtime;
pub(super) use sr20g6_core::eis::limits::{self, Band};
use sr20g6_core::eis::{GRAY, Ink, RED, WHITE, YELLOW, data, fuel_ink};
use xplane_g1000::{
    FontSize, Layer, TextAlign,
    widgets::{CylinderBars, LinearScale},
};

/// Strip and softkey background.
pub(super) const BACKGROUND: Ink = 0xff202020;
/// Bright green of the loading graph.
pub(super) const BAR_GREEN: Ink = 0xff00ff00;
/// Green of a gauge's normal operating band, as the Garmin pilot's guide
/// figures print it.
pub(super) const BAND_GREEN: Ink = 0xff46bc65;
/// Green of a cylinder's temperature bar in the same figures.
pub(super) const CYLINDER_GREEN: Ink = 0xff59c37b;
/// Black.
pub(super) const BLACK: Ink = sr20g6_core::eis::BLACK;

/// A page point: x right, y down from the upper-left of the display.
pub(super) fn pt(x: f32, y: f32) -> [f32; 2] {
    [x, y]
}

/// The page colours are alpha, blue, green, red from the high byte down;
/// the G1000 widgets take alpha, red, green, blue.
pub(super) fn argb(ink: Ink) -> Argb {
    (ink & 0xff00_ff00) | ((ink & 0xff) << 16) | ((ink >> 16) & 0xff)
}

/// The calibrated strike with this fixed advance: 7 and 8, 11 or 14 texels.
pub(super) fn strike(step: i32) -> FontSize {
    match step {
        ..=8 => FontSize::Small,
        9..=11 => FontSize::Medium,
        _ => FontSize::Large,
    }
}

/// Horizontal placement of a text run against its x position.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Align {
    Left,
    Center,
    Right,
}

/// A number format the pages use.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Fmt {
    /// No decimals.
    Whole,
    /// One decimal.
    Tenths,
    /// No decimals, always signed.
    Signed,
}

impl Fmt {
    pub(super) fn text(self, value: f64) -> String {
        match self {
            Self::Whole => format!("{value:.0}"),
            Self::Tenths => format!("{value:.1}"),
            Self::Signed => format!("{value:+.0}"),
        }
    }
}

/// Width of a fixed-advance run. A multi-byte character such as the degree
/// sign is one glyph.
pub(super) fn advance(step: i32, text: &str) -> f32 {
    (text.chars().count() as i32 * step) as f32
}

/// Colour of an indication in a band.
pub(super) fn warning_color(band: Band) -> Ink {
    if band == Band::Red {
        return RED;
    }
    if band == Band::Yellow {
        return YELLOW;
    }
    WHITE
}

/// The scene being described, the flash clock and the current layer, with
/// the page's drawing vocabulary.
///
/// Calls add to [`Pen::layer`]. Readings, pointers and failure flags always
/// go on the indication layer; static artwork stays on the cached background.
pub(super) struct Pen<'a> {
    pub scene: &'a mut Scene,
    /// Clock for flashing warnings, s.
    pub flash_seconds: f64,
    pub layer: Layer,
}

impl<'a> Pen<'a> {
    /// A pen that starts on the background layer.
    pub(super) fn new(scene: &'a mut Scene, flash_seconds: f64) -> Self {
        Self {
            scene,
            flash_seconds,
            layer: Layer::Background,
        }
    }

    /// Draw on the indication layer for the duration of `f`.
    pub(super) fn live<R>(&mut self, f: impl FnOnce(&mut Self) -> R) -> R {
        let layer = self.layer;
        self.layer = Layer::Indications;
        let result = f(self);
        self.layer = layer;
        result
    }

    fn push(&mut self, layer: Layer, ink: Ink, shape: Shape) {
        self.scene.items.push(Item {
            layer,
            ink: argb(ink),
            shape,
        });
    }

    pub(super) fn polygon(&mut self, ink: Ink, points: &[[f32; 2]]) {
        self.push(self.layer, ink, Shape::Fill(points.to_vec()));
    }

    pub(super) fn line_strip(&mut self, ink: Ink, width: f32, points: &[[f32; 2]]) {
        self.push(self.layer, ink, Shape::Strip(width, points.to_vec()));
    }

    /// Independent segments, two points each.
    pub(super) fn lines(&mut self, ink: Ink, width: f32, points: &[[f32; 2]]) {
        let pairs = points.as_chunks::<2>().0.to_vec();
        self.push(self.layer, ink, Shape::Lines(width, pairs));
    }

    pub(super) fn rect(&mut self, l: f32, t: f32, r: f32, b: f32, ink: Ink) {
        self.polygon(ink, &[pt(l, t), pt(l, b), pt(r, b), pt(r, t)]);
    }

    /// One cylinder's bar from the foot of the graph up to `value`. Live.
    pub(super) fn column(&mut self, bars: &CylinderBars, index: usize, value: f32, ink: Ink) {
        self.push(
            Layer::Indications,
            ink,
            Shape::Column {
                x: bars.center(index),
                width: bars.width,
                range: bars.scale.range,
                positions: bars.scale.positions,
                value,
            },
        );
    }

    /// A live marker with its tip at the point and its base `tail` beside it.
    pub(super) fn pointer(&mut self, x: f32, y: f32, tail: f32, ink: Ink) {
        self.live(|p| {
            p.polygon(
                ink,
                &[pt(x, y), pt(x + tail, y - 5.0), pt(x + tail, y + 5.0)],
            )
        });
    }

    /// A horizontal bar gauge: its bands and frame on the cached background
    /// and, with a reading, its live pointer. The bands hold page colours.
    pub(super) fn bar(&mut self, mut bar: Bar, frame: Ink, reading: Option<(f64, Ink)>) {
        for band in &mut bar.bands {
            band.2 = argb(band.2);
        }
        if let Some((value, ink)) = reading {
            let live = Shape::Bar(bar.clone(), Some(value as f32));
            self.push(Layer::Indications, ink, live);
        }
        self.push(Layer::Background, frame, Shape::Bar(bar, None));
    }

    /// A vertical tape gauge, cached and live as [`Pen::bar`]. The bands and
    /// graduations hold page colours.
    pub(super) fn tape(&mut self, mut tape: Tape, frame: Ink, reading: Option<(f64, Ink)>) {
        for band in &mut tape.bands {
            band.2 = argb(band.2);
        }
        for tick in &mut tape.ticks {
            tick.ink = argb(tick.ink);
        }
        if let Some((value, ink)) = reading {
            let live = Shape::Tape(tape.clone(), Some(value as f32));
            self.push(Layer::Indications, ink, live);
        }
        self.push(Layer::Background, frame, Shape::Tape(tape, None));
    }

    /// A banded arc in its rim colour, cached and live as [`Pen::bar`].
    pub(super) fn arc(&mut self, mut arc: Arc, rim: Ink, reading: Option<(f64, Ink)>) {
        for band in &mut arc.bands {
            band.2 = argb(band.2);
        }
        if let Some((value, ink)) = reading {
            let live = Shape::Arc(arc.clone(), Some(value as f32));
            self.push(Layer::Indications, ink, live);
        }
        self.push(Layer::Background, rim, Shape::Arc(arc, None));
    }

    /// The graduated rail beside a bar graph, on the cached background.
    pub(super) fn rail(&mut self, mut rail: Rail, ink: Ink) {
        for band in &mut rail.bands {
            band.2 = argb(band.2);
        }
        self.push(Layer::Background, ink, Shape::Rail(rail));
    }

    /// Text on the same baseline, snapped left edge and advances as the
    /// stock instrument font: the calibrated strike with the same advance.
    pub(super) fn text_at(
        &mut self,
        x: f32,
        y: f32,
        step: i32,
        ink: Ink,
        text: &str,
        align: Align,
    ) {
        let align = match align {
            Align::Left => TextAlign::Left,
            Align::Center => TextAlign::Center,
            Align::Right => TextAlign::Right,
        };
        self.push(
            self.layer,
            ink,
            Shape::Text {
                x,
                y: y.round(),
                size: strike(step),
                align,
                text: text.to_owned(),
                vertical: false,
            },
        );
    }

    /// Set a line in the native strike without resampling glyphs.
    pub(super) fn spaced(
        &mut self,
        x: f32,
        y: f32,
        step: i32,
        spacing: Spacing,
        ink: Ink,
        text: &str,
    ) {
        self.push(
            self.layer,
            ink,
            Shape::Spaced {
                x,
                y: y.round(),
                size: strike(step),
                spacing,
                text: text.to_owned(),
            },
        );
    }

    /// Centred text.
    pub(super) fn label(&mut self, x: f32, y: f32, step: i32, ink: Ink, text: &str) {
        self.text_at(x, y, step, ink, text, Align::Center);
    }

    /// Text centred on `y` that reads upward, its baseline at `x`.
    pub(super) fn vertical_label(&mut self, x: f32, y: f32, step: i32, ink: Ink, text: &str) {
        self.push(
            self.layer,
            ink,
            Shape::Text {
                x,
                y,
                size: strike(step),
                align: TextAlign::Center,
                text: text.to_owned(),
                vertical: true,
            },
        );
    }

    /// A crossed box over a failed indication.
    pub(super) fn flag(&mut self, cx: f32, cy: f32, w: f32, h: f32) {
        self.flag_ink(cx, cy, w, h, YELLOW);
    }

    pub(super) fn flag_ink(&mut self, cx: f32, cy: f32, w: f32, h: f32, ink: Ink) {
        let lines = [
            pt(cx - w, cy - h),
            pt(cx + w, cy + h),
            pt(cx - w, cy + h),
            pt(cx + w, cy - h),
        ];
        self.live(|p| p.lines(ink, 3.0, &lines));
    }

    /// A centred reading, a failure flag when it is missing, inverted while a
    /// red reading flashes. Always live.
    pub(super) fn number(
        &mut self,
        cx: f32,
        baseline: f32,
        step: i32,
        band: Band,
        fmt: Fmt,
        value: f64,
    ) {
        self.live(|p| p.number_here(cx, baseline, step, band, fmt, value));
    }

    fn number_here(&mut self, cx: f32, baseline: f32, step: i32, band: Band, fmt: Fmt, value: f64) {
        let size = 2.0 * step as f32;
        if !value.is_finite() || band == Band::Invalid {
            self.flag(cx, baseline - 0.36 * size, size, 0.36 * size);
            return;
        }
        let text = fmt.text(value);
        let mut ink = warning_color(band);
        if band == Band::Red && self.flash_seconds < 0.5 {
            let width = advance(step, &text) * 0.5 + 2.0;
            self.rect(
                cx - width,
                baseline - 0.78 * size,
                cx + width,
                baseline + 2.0,
                RED,
            );
            ink = WHITE;
        }
        self.text_at(cx, baseline, step, ink, &text, Align::Center);
    }

    /// An outlined group with its title set into the top edge.
    pub(super) fn frame(&mut self, l: f32, t: f32, r: f32, b: f32, title: &str) {
        let end = l + 20.0 + advance(8, title);
        let p = [
            pt(l + 15.0, t),
            pt(l, t),
            pt(l, b),
            pt(r, b),
            pt(r, t),
            pt(end, t),
            pt(end, t + 10.0),
            pt(l + 15.0, t + 10.0),
            pt(l + 15.0, t),
            pt(l + 15.0, t - 4.0),
        ];
        self.line_strip(WHITE, 1.5, &p);
        let side = [pt(end, t), pt(end, t - 4.0)];
        self.lines(WHITE, 1.5, &side);
        self.text_at(l + 18.0, t + 6.0, 8, WHITE, title, Align::Left);
    }

    /// A softkey label along the bottom edge, 1 to 12. The first call gives
    /// the page the whole row, blank keys included.
    pub(super) fn softkey(&mut self, key: i32, name: &str, lit: bool) {
        let keys = self.scene.softkeys.get_or_insert_with(Default::default);
        if let Some(slot) = usize::try_from(key - 1).ok().and_then(|i| keys.get_mut(i)) {
            *slot = Softkey {
                label: name.to_owned(),
                lit,
            };
        }
    }
}

/// Supplemental fuel messages, clear of the pilot display's alert window.
/// The electrical model owns the thresholds and latching.
pub(super) fn fuel_messages(p: &mut Pen, rt: &Runtime) {
    let e = &rt.eis;
    let el = &rt.electrics;
    if e.bad_gea {
        return;
    }
    if el.low_total != 0.0 {
        p.label(178.0, 590.0, 11, fuel_ink(el.low_total), "FUEL LOW TOTAL");
    }
    if e.bad_qty {
        return;
    }
    if el.imbalance != 0.0 {
        p.label(505.0, 590.0, 11, fuel_ink(el.imbalance), "FUEL IMBALANCE");
    }
    for side in 0..2 {
        let level = el.fuel_side[side];
        if level != 0.0 {
            p.label(
                if side == 1 { 505.0 } else { 178.0 },
                620.0,
                11,
                fuel_ink(level),
                if side == 1 {
                    "FUEL LOW RIGHT"
                } else {
                    "FUEL LOW LEFT"
                },
            );
        }
    }
}

/// The two tank gauges of the full engine page.
pub(super) fn tanks_page(p: &mut Pen, rt: &Runtime) {
    const X: f32 = 742.0;
    let e = &rt.eis;
    let fuel_gal = rt.flight.fuel_gal;
    let scale = LinearScale {
        range: [0.0, 28.0],
        positions: [585.0, 498.0],
    };
    let y = |v: f64| scale.position(v as f32);
    for side in 0..2 {
        let dx = if side == 1 { 1.0 } else { -1.0 };
        let shaft = X + dx * 16.0;
        // The tapes mirror each other about the scale numbers between them:
        // bands on the inner side, graduations and pointer on the outer.
        let tape = Tape {
            x: shaft - dx * 3.0,
            scale,
            bands: vec![(10.0, 28.0, BAND_GREEN), (0.0, 10.0, YELLOW)],
            band_width: dx * 6.0,
            rail_width: 0.0,
            pointer: [3.0, 17.0, 5.0],
            ticks: (0..=25)
                .step_by(5)
                .map(|v| Tick {
                    value: v as f32,
                    length: 17.0,
                    thickness: if v != 0 { 1.0 } else { 2.0 },
                    ink: if v != 0 { GRAY } else { RED },
                })
                .collect(),
        };
        let alert = limits::tank_alert(fuel_gal[side], fuel_gal[1 - side]);
        let failed = e.bad_gea || e.bad_qty || alert == Band::Invalid;
        p.tape(
            tape,
            GRAY,
            (!failed).then_some((fuel_gal[side], warning_color(alert))),
        );
        if failed {
            p.flag_ink(shaft + dx * 7.0, 543.0, 12.0, 46.0, RED);
        }
        p.label(
            shaft + dx * 5.0,
            601.0,
            8,
            WHITE,
            if side == 1 { "R" } else { "L" },
        );
    }
    for v in (0..=25).step_by(5) {
        p.label(X, y(f64::from(v)) + 4.0, 8, WHITE, &v.to_string());
    }
    p.label(X, y(28.0) + 2.0, 8, WHITE, "F");
    p.label(X, 620.0, 8, WHITE, "Gal");
}

/// Fuel used, remaining, time, range and economy.
pub(super) fn fuel_calculation(p: &mut Pen, rt: &Runtime) {
    const NAMES: [&str; 5] = ["Used", "Rem", "Time Rem", "Range", "Econ"];
    let e = &rt.eis;
    let fuel_gal = rt.flight.fuel_gal;
    for (i, name) in NAMES.iter().enumerate() {
        p.text_at(814.0, 500.0 + 30.0 * i as f32, 11, WHITE, name, Align::Left);
    }
    let f = &e.stats;
    let failed = e.bad_flow && !e.bad_gea;
    let show =
        |p: &mut Pen, baseline: f32, v: f64, limit: f64, unit: &str, fmt: Fmt, band: Band| {
            if failed {
                p.flag(935.0, baseline - 8.0, 18.0, 8.0);
            } else if v >= 0.0 && v < limit {
                p.number(935.0, baseline, 11, band, fmt, v);
            } else {
                p.live(|p| p.label(935.0, baseline, 11, WHITE, "---"));
            }
            p.text_at(997.0, baseline, 8, WHITE, unit, Align::Right);
        };
    let unknown = e.bad_qty || e.bad_gea;
    let band = limits::fuel_total(
        f.remaining,
        if unknown { f64::NAN } else { fuel_gal[0] },
        if unknown { f64::NAN } else { fuel_gal[1] },
    );
    show(p, 500.0, f.used, 100.0, "Gal", Fmt::Tenths, Band::White);
    show(
        p,
        530.0,
        f.remaining,
        100.0,
        "Gal",
        Fmt::Tenths,
        limits::readout(band),
    );
    p.live(|p| {
        if failed {
            p.flag(949.0, 552.0, 18.0, 8.0);
        } else if f.hours >= 0.0 && f.hours < 99.99 {
            let minutes = (f.hours * 60.0).round() as i32;
            p.label(
                949.0,
                560.0,
                11,
                WHITE,
                &format!("{}+{:02}", minutes / 60, minutes % 60),
            );
        } else {
            p.label(949.0, 560.0, 11, WHITE, "-+--");
        }
    });
    show(p, 590.0, f.range, 10000.0, "NM", Fmt::Whole, Band::White);
    show(p, 620.0, f.economy, 100.0, "NMPG", Fmt::Tenths, Band::White);
}

/// Density altitude, outside air temperature and its ISA deviation.
pub(super) fn air_data(p: &mut Pen, rt: &Runtime) {
    let f = &rt.flight;
    let bad_oat = rt.eis.bad_oat;
    let a = data::air(f.pa, f.oat);
    p.label(812.0, 687.0, 11, WHITE, "Density Alt");
    p.layer = xplane_g1000::Layer::Indications;
    if !bad_oat && a.density_ft.is_finite() && a.density_ft.abs() < 100000.0 {
        // Adding zero turns a negative zero into zero.
        p.label(
            957.0,
            687.0,
            11,
            WHITE,
            &format!("{:.0} FT", a.density_ft.round() + 0.0),
        );
    } else {
        p.label(957.0, 687.0, 11, WHITE, "----- FT");
    }
    if bad_oat || !a.isa_delta.is_finite() {
        p.flag(851.0, 714.0, 122.0, 10.0);
    } else {
        p.label(
            851.0,
            720.0,
            11,
            WHITE,
            &format!(
                "OAT {:.0} \u{b0}F   {:.0}\u{b0}C (ISA {:+.0}\u{b0}C)",
                (32.0 + 1.8 * f.oat).round() + 0.0,
                f.oat.round() + 0.0,
                a.isa_delta.round() + 0.0
            ),
        );
    }
    p.layer = xplane_g1000::Layer::Background;
}
