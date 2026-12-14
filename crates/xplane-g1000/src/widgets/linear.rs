use super::InstrumentPainter;
use crate::Layer;

/// Instrument units mapped to display coordinates. Reversed positions produce an upward scale.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct LinearScale {
    pub range: [f32; 2],
    pub positions: [f32; 2],
}
impl LinearScale {
    fn valid(&self) -> bool {
        let span = self.range[1] - self.range[0];
        span.is_finite() && span > 0. && self.positions.iter().all(|p| p.is_finite())
    }
    pub fn fraction(&self, value: f32) -> f32 {
        ((value - self.range[0]) / (self.range[1] - self.range[0])).clamp(0., 1.)
    }
    pub fn position(&self, value: f32) -> f32 {
        self.positions[0] + (self.positions[1] - self.positions[0]) * self.fraction(value)
    }
}

/// Index of the greatest finite reading, the first of equals. None when no reading is finite.
pub fn hottest(values: &[f32]) -> Option<usize> {
    let mut best = None;
    for (i, v) in values.iter().enumerate() {
        if v.is_finite() && best.is_none_or(|b: usize| *v > values[b]) {
            best = Some(i);
        }
    }
    best
}

/// Triangle on a gauge. The base can lie on either side of the tip.
pub struct GaugePointer {
    pub x: f32,
    pub tip: f32,
    pub base: f32,
    pub half_width: f32,
}
impl GaugePointer {
    pub fn vertices(&self) -> [[f32; 2]; 3] {
        [
            [self.x - self.half_width, self.base],
            [self.x + self.half_width, self.base],
            [self.x, self.tip],
        ]
    }
}

/// Fill a pointer and, for a nonzero outline color, trace its edge one texel wide.
fn pointer(draw: &InstrumentPainter, vertices: [[f32; 2]; 3], color: u32, outline: u32) {
    draw.tri(vertices, color);
    if outline != 0 {
        let [a, b, c] = vertices;
        draw.polyline(&[a, b, c, a], outline, 1.);
    }
}

/// Proportions of a [`BarGauge`], in texels measured from its `y`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BarStyle {
    /// Top of the colored bands, and their height.
    pub band: [f32; 2],
    /// Top, height and width of the two end stops, and how far each reaches inside the scale.
    pub stop: [f32; 4],
    /// Top and height of the line that joins the end stops.
    pub base: [f32; 2],
    /// Pointer tip, pointer base and half width.
    pub pointer: [f32; 3],
    /// Color of a one-texel edge around the pointer. Zero leaves it plain.
    pub outline: u32,
}
impl BarStyle {
    /// Thin bands over a heavy frame, with a broad pointer that can carry a cylinder number.
    pub const RAIL: Self = Self {
        band: [0., 3.],
        stop: [-8., 15., 2., 1.],
        base: [5., 2.],
        pointer: [2., -14., 11.],
        outline: 0,
    };
    /// Thick bands standing on a hairline frame, with a slim outlined pointer that
    /// reaches into them. `y` is the top of the hairline.
    pub const BAND: Self = Self {
        band: [-8., 8.],
        stop: [-15., 16., 1., 0.],
        base: [0., 1.],
        pointer: [-2.5, -18.5, 6.],
        outline: 0xff00_0000,
    };
}

/// Horizontal operating bands, end stops, and a live pointer.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BarGauge<'a> {
    pub scale: LinearScale,
    pub bands: &'a [(f32, f32, u32)],
    pub frame_color: u32,
    pub style: BarStyle,
}
impl BarGauge<'_> {
    /// Returns the moving pointer's x coordinate for an optional cylinder label.
    pub fn paint_at(
        &self,
        draw: &InstrumentPainter,
        y: f32,
        layer: Layer,
        value: Option<(f32, u32)>,
    ) -> Option<f32> {
        if !self.scale.valid() || !y.is_finite() {
            return None;
        }
        let style = &self.style;
        let [left, right] = self.scale.positions;
        if layer == Layer::Background {
            for &(lo, hi, color) in self.bands {
                if hi > lo {
                    let a = self.scale.position(lo);
                    let b = self.scale.position(hi);
                    draw.rect(
                        a.min(b),
                        y + style.band[0],
                        (b - a).abs(),
                        style.band[1],
                        color,
                    );
                }
            }
            let [top, height, width, inside] = style.stop;
            let outside = width - inside;
            draw.rects(
                [
                    [left - outside, y + top, width, height],
                    [right - inside, y + top, width, height],
                    [
                        left.min(right) - outside,
                        y + style.base[0],
                        (right - left).abs() + 2. * outside,
                        style.base[1],
                    ],
                ],
                self.frame_color,
            );
            return None;
        }
        let (value, color) = value.filter(|(v, _)| v.is_finite())?;
        let x = self.scale.position(value);
        let [tip, base, half_width] = style.pointer;
        pointer(
            draw,
            GaugePointer {
                x,
                tip: y + tip,
                base: y + base,
                half_width,
            }
            .vertices(),
            color,
            style.outline,
        );
        Some(x)
    }
}

/// Vertical operating bands against a rail, with a live pointer on the band side.
/// The scale's positions are the bottom and the top of the rail.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TapeGauge<'a> {
    /// Left edge of the rail.
    pub x: f32,
    pub scale: LinearScale,
    pub bands: &'a [(f32, f32, u32)],
    /// Width of the bands. A negative width puts them, the graduations and the
    /// pointer left of the rail.
    pub band_width: f32,
    pub rail_width: f32,
    pub frame_color: u32,
    /// Distance of the pointer's tip from the rail, its length and its half width.
    pub pointer: [f32; 3],
    /// Color of a one-texel edge around the pointer. Zero leaves it plain.
    pub outline: u32,
}
impl TapeGauge<'_> {
    fn valid(&self) -> bool {
        self.scale.valid() && self.x.is_finite() && self.band_width.is_finite()
    }
    /// The rail edge the bands stand against, and the direction they extend in.
    fn side(&self) -> (f32, f32) {
        if self.band_width < 0. {
            (self.x, -1.)
        } else {
            (self.x + self.rail_width, 1.)
        }
    }
    /// Left, top, width and height of a band between two readings.
    pub fn band_rect(&self, low: f32, high: f32) -> [f32; 4] {
        let (edge, _) = self.side();
        let a = self.scale.position(low);
        let b = self.scale.position(high);
        [
            edge.min(edge + self.band_width),
            a.min(b),
            self.band_width.abs(),
            (a - b).abs(),
        ]
    }
    /// Graduations across the bands at these readings, `length` long from the rail.
    pub fn ticks(
        &self,
        draw: &InstrumentPainter,
        values: impl IntoIterator<Item = f32>,
        length: f32,
        thickness: f32,
        color: u32,
    ) {
        if !self.valid() {
            return;
        }
        let (edge, direction) = self.side();
        let left = edge.min(edge + direction * length);
        draw.rects(
            values.into_iter().map(|v| {
                [
                    left,
                    self.scale.position(v) - thickness / 2.,
                    length,
                    thickness,
                ]
            }),
            color,
        );
    }
    /// The bands and the rail on the background, the pointer on the indication
    /// layer. Returns the pointer's y coordinate.
    pub fn paint(
        &self,
        draw: &InstrumentPainter,
        layer: Layer,
        value: Option<(f32, u32)>,
    ) -> Option<f32> {
        if !self.valid() {
            return None;
        }
        let [bottom, top] = self.scale.positions;
        if layer == Layer::Background {
            for &(lo, hi, color) in self.bands {
                if hi > lo {
                    let [x, y, w, h] = self.band_rect(lo, hi);
                    draw.rect(x, y, w, h, color);
                }
            }
            draw.rect(
                self.x,
                top.min(bottom),
                self.rail_width,
                (bottom - top).abs(),
                self.frame_color,
            );
            return None;
        }
        let (value, color) = value.filter(|(v, _)| v.is_finite())?;
        let y = self.scale.position(value);
        let (edge, direction) = self.side();
        let [inset, length, half_width] = self.pointer;
        let tip = edge + direction * inset;
        let base = tip + direction * length;
        pointer(
            draw,
            [[base, y - half_width], [base, y + half_width], [tip, y]],
            color,
            self.outline,
        );
        Some(y)
    }
}

/// Equally spaced segments of a vertical gauge. Negative pitch grows upward.
pub struct ColumnStack {
    pub first: [f32; 2],
    pub size: [f32; 2],
    pub pitch: f32,
}
impl ColumnStack {
    pub fn rectangles(&self, count: usize) -> impl Iterator<Item = [f32; 4]> + '_ {
        (0..count).map(|i| {
            [
                self.first[0],
                self.first[1] + self.pitch * i as f32,
                self.size[0],
                self.size[1],
            ]
        })
    }
}

/// Continuous cylinder indication with a dotted leader and optional lean-peak marker.
pub struct TemperatureColumn {
    pub x: f32,
    pub scale: LinearScale,
    pub leader_top: f32,
    pub leader_color: u32,
    pub width: f32,
}
impl TemperatureColumn {
    pub fn paint(
        &self,
        draw: &InstrumentPainter,
        value: f32,
        color: u32,
        peak: Option<(f32, u32)>,
    ) {
        if !value.is_finite() || !self.scale.valid() || !self.leader_top.is_finite() {
            return;
        }
        let y = self.scale.position(value);
        let leader = ColumnStack {
            first: [self.x, self.leader_top],
            size: [1., 2.],
            pitch: 7.,
        };
        let clip = draw.painter.clip_rect();
        let clip_top = clip.top() - draw.origin.y;
        let clip_bottom = clip.bottom() - draw.origin.y;
        let first = ((clip_top - self.leader_top - leader.size[1] - 0.5) / leader.pitch)
            .ceil()
            .max(0.) as usize;
        let end = (((y - 2.).min(clip_bottom + 0.5) - self.leader_top) / leader.pitch)
            .ceil()
            .max(0.) as usize;
        draw.rects(leader.rectangles(end).skip(first), self.leader_color);
        draw.rect(
            self.x - self.width / 2.,
            y,
            self.width,
            self.scale.positions[0] - y,
            color,
        );
        if let Some((peak, ink)) = peak.filter(|(v, _)| v.is_finite()) {
            draw.rect(
                self.x - self.width / 2. - 1.,
                self.scale.position(peak) - 2.,
                self.width + 2.,
                3.,
                ink,
            );
        }
    }
}

/// Evenly spaced cylinder columns on one vertical scale, as in a CHT or EGT bar graph.
/// The scale's positions are the foot and the top of the columns.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CylinderBars {
    /// Center of the first cylinder's column.
    pub first: f32,
    pub pitch: f32,
    pub width: f32,
    pub scale: LinearScale,
}
impl CylinderBars {
    /// Center of a cylinder's column, for its number, readout and markers.
    pub fn center(&self, index: usize) -> f32 {
        self.first + self.pitch * index as f32
    }
    /// One cylinder's column. A dotted leader runs from `leader_top` down to the
    /// column when that lies above it.
    pub fn column(&self, index: usize, leader_top: f32, leader_color: u32) -> TemperatureColumn {
        TemperatureColumn {
            x: self.center(index),
            scale: self.scale,
            leader_top,
            leader_color,
            width: self.width,
        }
    }
    /// Paint one cylinder's column without a leader.
    pub fn paint(
        &self,
        draw: &InstrumentPainter,
        index: usize,
        value: f32,
        color: u32,
        peak: Option<(f32, u32)>,
    ) {
        self.column(index, self.scale.position(value), color)
            .paint(draw, value, color, peak);
    }
}

/// The graduated rail beside a bar graph, with limit bands standing against it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ScaleRail<'a> {
    /// Center of the rail's stroke.
    pub x: f32,
    pub scale: LinearScale,
    pub color: u32,
    pub width: f32,
    pub bands: &'a [(f32, f32, u32)],
    /// Left edge of the bands measured from `x`, and their width.
    pub band: [f32; 2],
}
impl ScaleRail<'_> {
    /// The rail, then its bands.
    pub fn paint(&self, draw: &InstrumentPainter) {
        if !self.scale.valid() || !self.x.is_finite() {
            return;
        }
        let [foot, top] = self.scale.positions;
        draw.line([self.x, top], [self.x, foot], self.color, self.width);
        for &(lo, hi, color) in self.bands {
            if hi > lo {
                let a = self.scale.position(hi);
                let b = self.scale.position(lo);
                draw.rect(self.x + self.band[0], a, self.band[1], b - a, color);
            }
        }
    }
    /// Graduations at these readings, from the rail to `reach` beside it
    /// (negative to the left), in the rail's color.
    pub fn ticks(
        &self,
        draw: &InstrumentPainter,
        values: impl IntoIterator<Item = f32>,
        reach: f32,
        width: f32,
    ) {
        if !self.scale.valid() || !self.x.is_finite() {
            return;
        }
        draw.segments(
            values.into_iter().map(|v| {
                let y = self.scale.position(v);
                [[self.x, y], [self.x + reach, y]]
            }),
            self.color,
            width,
        );
    }
}
