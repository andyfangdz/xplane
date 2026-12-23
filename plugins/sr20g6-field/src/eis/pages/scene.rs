//! What a page shows, as plain data: shapes and text in top-down display
//! texels, each on the cached background or the live indication layer.
//!
//! The pages describe a frame here while they hold the runtime; the display
//! callback paints the description with the shared G1000 widgets, and tests
//! read it without painting.
use xplane_g1000::{
    FontSize, Layer, TextAlign,
    widgets::{
        ArcGauge, BarGauge, BarStyle, CylinderBars, InstrumentFont, InstrumentPainter, LinearScale,
        ScaleRail, SoftkeyBar, TapeGauge, color,
    },
};

/// A colour as the G1000 widgets take it: alpha, red, green, blue from the
/// high byte down.
pub(crate) type Argb = u32;

/// Strip and softkey background.
const KEY_FILL: Argb = 0xff202020;
/// Dark edge that keeps a pointer legible over the bands it reaches into.
const POINTER_EDGE: Argb = 0xff000000;

/// An operating range on a gauge: low, high and colour.
pub(crate) type Range = (f32, f32, Argb);

/// A horizontal bar gauge at `y`, drawn with the shared [`BarGauge`].
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Bar {
    pub y: f32,
    pub scale: LinearScale,
    pub bands: Vec<Range>,
    pub style: BarStyle,
}

/// A graduation across a tape: reading, length from the rail, thickness and colour.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Tick {
    pub value: f32,
    pub length: f32,
    pub thickness: f32,
    pub ink: Argb,
}

/// A vertical tape gauge, drawn with the shared [`TapeGauge`].
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Tape {
    /// Left edge of the rail.
    pub x: f32,
    pub scale: LinearScale,
    pub bands: Vec<Range>,
    /// Negative puts the bands and the pointer left of the rail.
    pub band_width: f32,
    pub rail_width: f32,
    /// Distance of the pointer's tip from the rail, its length and half width.
    pub pointer: [f32; 3],
    pub ticks: Vec<Tick>,
}

/// A banded arc with a pointer inside it, drawn with the shared [`ArcGauge`].
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Arc {
    pub center: [f32; 2],
    pub band: [f32; 2],
    pub range: [f32; 2],
    pub start_degrees: f32,
    pub sweep_degrees: f32,
    pub bands: Vec<Range>,
    pub rim: [f32; 2],
    pub foot: f32,
    pub pointer: [f32; 3],
}

/// The graduated rail beside a bar graph, drawn with the shared [`ScaleRail`].
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Rail {
    pub x: f32,
    pub scale: LinearScale,
    pub width: f32,
    pub bands: Vec<Range>,
    /// Left edge of the bands from `x`, and their width.
    pub band: [f32; 2],
    pub ticks: Vec<Graduations>,
}

/// Graduations of one size on a scale rail.
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Graduations {
    /// The readings they mark.
    pub values: Vec<f32>,
    /// How far they reach from the rail; negative is to the left.
    pub reach: f32,
    pub thickness: f32,
}

/// Preserve the bitmap strike. Where a line is tight, take the slack
/// from word spacing first. Positions remain whole display texels at paint.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Spacing {
    letter: f32,
    blank: f32,
}

impl Spacing {
    /// Advance between successive glyph origins, including the blanks.
    pub(super) fn fit(text: &str, pitch: f32, span: f32) -> Self {
        let blanks = text.matches(' ').count() as f32;
        let gaps = text.chars().count().saturating_sub(1) as f32 - blanks;
        let blank = ((span - pitch * gaps) / blanks.max(1.)).clamp(4., pitch);
        let letter = ((span - blank * blanks) / gaps.max(1.)).min(pitch);
        Self { letter, blank }
    }

    fn advance(self, ch: char) -> f32 {
        if ch == ' ' { self.blank } else { self.letter }
    }

    #[cfg(test)]
    pub(super) fn span(self, text: &str) -> f32 {
        text.chars()
            .rev()
            .skip(1)
            .map(|ch| self.advance(ch))
            .sum::<f32>()
            .round()
    }
}

/// One drawing operation.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Shape {
    /// A filled convex polygon.
    Fill(Vec<[f32; 2]>),
    /// One connected stroke of the given width.
    Strip(f32, Vec<[f32; 2]>),
    /// Independent strokes of the given width.
    Lines(f32, Vec<[[f32; 2]; 2]>),
    /// A run of text on a baseline. `vertical` turns it a quarter turn to
    /// read upward about its anchor.
    Text {
        x: f32,
        y: f32,
        size: FontSize,
        align: TextAlign,
        text: String,
        vertical: bool,
    },
    /// A run of text from its left edge with adjustable spacing.
    Spaced {
        x: f32,
        y: f32,
        size: FontSize,
        spacing: Spacing,
        text: String,
    },
    /// A bar rising from `positions[0]` to the value on a vertical scale.
    Column {
        x: f32,
        width: f32,
        range: [f32; 2],
        positions: [f32; 2],
        value: f32,
    },
    /// A gauge's scale on the background layer in the frame colour, or its
    /// pointer at a reading on the indication layer in the pointer's colour.
    Bar(Bar, Option<f32>),
    /// As [`Shape::Bar`], for a tape.
    Tape(Tape, Option<f32>),
    /// As [`Shape::Bar`], for an arc. The colour is the rim's or the pointer's.
    Arc(Arc, Option<f32>),
    /// A scale rail in its colour.
    Rail(Rail),
}

/// A shape, its colour and its layer.
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Item {
    pub layer: Layer,
    pub ink: Argb,
    pub shape: Shape,
}

/// One softkey label.
#[derive(Clone, Debug, Default, PartialEq)]
pub(crate) struct Softkey {
    pub label: String,
    pub lit: bool,
}

/// Everything a page shows in one frame.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Scene {
    pub(crate) items: Vec<Item>,
    /// The twelve softkey labels, when the page owns the softkey row.
    pub(crate) softkeys: Option<[Softkey; 12]>,
}

impl Scene {
    /// The items of the cached layer, in drawing order.
    fn background(&self) -> impl Iterator<Item = &Item> {
        self.items.iter().filter(|i| i.layer == Layer::Background)
    }

    /// Whether the cached background would look the same as `other`'s.
    pub(crate) fn same_background(&self, other: &Self) -> bool {
        self.softkeys == other.softkeys && self.background().eq(other.background())
    }

    /// Paint one layer. The softkey row belongs to the background.
    pub(crate) fn paint(&self, draw: &InstrumentPainter, font: &InstrumentFont, layer: Layer) {
        for item in self.items.iter().filter(|i| i.layer == layer) {
            let ink = item.ink;
            match &item.shape {
                Shape::Fill(points) => draw.polygon(points, ink),
                Shape::Strip(width, points) => draw.polyline(points, ink, *width),
                Shape::Lines(width, pairs) => draw.segments(pairs.iter().copied(), ink, *width),
                Shape::Text {
                    x,
                    y,
                    size,
                    align,
                    text,
                    vertical,
                } => {
                    let anchor = draw.point([*x, *y]);
                    if *vertical {
                        font.text_rotated(
                            &draw.painter,
                            anchor,
                            *size,
                            *align,
                            text,
                            color(ink),
                            -std::f32::consts::FRAC_PI_2,
                        );
                    } else {
                        font.text(&draw.painter, anchor, *size, *align, text, color(ink));
                    }
                }
                Shape::Spaced {
                    x,
                    y,
                    size,
                    spacing,
                    text,
                } => {
                    let mut left = *x;
                    for (at, ch) in text.char_indices() {
                        if ch != ' ' {
                            font.text(
                                &draw.painter,
                                draw.point([left, *y]),
                                *size,
                                TextAlign::Left,
                                &text[at..at + ch.len_utf8()],
                                color(ink),
                            );
                        }
                        left += spacing.advance(ch);
                    }
                }
                Shape::Column {
                    x,
                    width,
                    range,
                    positions,
                    value,
                } => CylinderBars {
                    first: *x,
                    pitch: 0.,
                    width: *width,
                    scale: LinearScale {
                        range: *range,
                        positions: *positions,
                    },
                }
                .paint(draw, 0, *value, ink, None),
                Shape::Bar(bar, value) => {
                    BarGauge {
                        scale: bar.scale,
                        bands: &bar.bands,
                        frame_color: ink,
                        style: bar.style,
                    }
                    .paint_at(draw, bar.y, layer, value.map(|v| (v, ink)));
                }
                Shape::Tape(tape, value) => {
                    let gauge = TapeGauge {
                        x: tape.x,
                        scale: tape.scale,
                        bands: &tape.bands,
                        band_width: tape.band_width,
                        rail_width: tape.rail_width,
                        frame_color: ink,
                        pointer: tape.pointer,
                        outline: POINTER_EDGE,
                    };
                    gauge.paint(draw, layer, value.map(|v| (v, ink)));
                    if layer == Layer::Background {
                        for tick in &tape.ticks {
                            gauge.ticks(draw, [tick.value], tick.length, tick.thickness, tick.ink);
                        }
                    }
                }
                Shape::Arc(arc, value) => ArcGauge {
                    center: arc.center,
                    band: arc.band,
                    range: arc.range,
                    start_degrees: arc.start_degrees,
                    sweep_degrees: arc.sweep_degrees,
                    bands: &arc.bands,
                    rim: arc.rim,
                    rim_color: ink,
                    foot: arc.foot,
                    pointer: arc.pointer,
                }
                .paint(draw, layer, value.map(|v| (v, ink))),
                Shape::Rail(rail) => {
                    let gauge = ScaleRail {
                        x: rail.x,
                        scale: rail.scale,
                        color: ink,
                        width: rail.width,
                        bands: &rail.bands,
                        band: rail.band,
                    };
                    gauge.paint(draw);
                    for ticks in &rail.ticks {
                        let values = ticks.values.iter().copied();
                        gauge.ticks(draw, values, ticks.reach, ticks.thickness);
                    }
                }
            }
        }
        if layer == Layer::Background
            && let Some(keys) = &self.softkeys
        {
            SoftkeyBar {
                font,
                labels: std::array::from_fn(|i| keys[i].label.as_str()),
                lit: std::array::from_fn(|i| keys[i].lit),
                top: 742.0,
                border: 0xffffffff,
                fill: KEY_FILL,
                ink: 0xffffffff,
                lit_fill: 0xffffffff,
                lit_ink: 0xff000000,
            }
            .paint(draw);
        }
    }
}
