//! Fixed-texel egui widgets for stock G1000 avionics callbacks.
use crate::command::{Command, vertex};
use crate::{FontSize, FontStrike, Layer, Page, ProFont, TextAlign};
pub use egui;
use egui::{
    Color32, ColorImage, Context, Painter, Pos2, Rect, Stroke, TextureHandle, TextureOptions, Vec2,
    pos2, vec2,
};
use std::time::Instant;
mod radial;
pub(crate) mod raster;
pub use radial::{ArcGauge, DialRay, DialTicks, RadialGauge};
mod linear;
pub use linear::{
    BarGauge, BarStyle, ColumnStack, CylinderBars, GaugePointer, LinearScale, ScaleRail, TapeGauge,
    TemperatureColumn, hottest,
};
/// Shares the egui context and managed textures across the aircraft's page surfaces.
/// Coordinates are device texels at 1:1 regardless of window size or desktop DPI.
pub struct Renderer {
    context: Context,
    textures: crate::panel::Textures,
}

impl Default for Renderer {
    fn default() -> Self {
        let context = Context::default();
        Command::enable(&context);
        Self {
            context,
            textures: Default::default(),
        }
    }
}

impl Renderer {
    pub fn context(&self) -> &Context {
        &self.context
    }

    /// Run custom egui widgets on the page's cached background and indication layers.
    /// Retains instrument commands, ordinary egui meshes and their managed textures.
    pub fn update(
        &mut self,
        page: &mut Page,
        mut widgets: impl FnMut(&mut egui::Ui, Layer),
    ) -> bool {
        let size = page.size;
        let rect = Rect::from_min_size(Pos2::ZERO, vec2(size[0].into(), size[1].into()));
        let background = color(page.background_color);
        page.update_layers(Instant::now(), |layer| {
            let input = egui::RawInput {
                screen_rect: Some(rect),
                ..Default::default()
            };
            let output = self.context.run_ui(input, |ui| {
                if layer == Layer::Background && background.a() != 0 {
                    Command::Rect(rect, background).paint(ui.painter());
                }
                widgets(ui, layer)
            });
            let primitives = self
                .context
                .tessellate(output.shapes, output.pixels_per_point);
            self.textures
                .prepare(&self.context, primitives, output.textures_delta)
        })
    }
}

/// The three calibrated ProFont strikes as egui textures. Create once per context.
pub struct InstrumentFont([TextureHandle; 3]);
impl InstrumentFont {
    pub fn new(ctx: &Context, font: &ProFont) -> Self {
        Self(FontSize::ALL.map(|size| {
            let [w, h] = size.cell().map(usize::from);
            let mut image = ColorImage::filled(
                [16 * w, FontStrike::COUNT.div_ceil(16) * h],
                Color32::TRANSPARENT,
            );
            for (slot, ch) in FontStrike::characters().enumerate() {
                let mask = font.strike(size).glyph(ch).unwrap();
                for (row, src) in mask.chunks_exact(w).enumerate() {
                    let start = (slot / 16 * h + row) * image.width() + slot % 16 * w;
                    for (out, &a) in image.pixels[start..start + w].iter_mut().zip(src) {
                        *out = Color32::from_white_alpha(a);
                    }
                }
            }
            ctx.load_texture(
                format!("G1000 ProFont {size:?}"),
                image,
                TextureOptions::NEAREST,
            )
        }))
    }

    pub fn text(
        &self,
        painter: &Painter,
        anchor: Pos2,
        size: FontSize,
        align: TextAlign,
        text: &str,
        color: Color32,
    ) {
        let texture = &self.0[size as usize];
        let cell = Vec2::from(size.cell().map(f32::from));
        let extent = texture.size_vec2();
        let left = align
            .left(anchor.x, cell.x * text.chars().count() as f32)
            .round();
        let supported: String = text
            .chars()
            .map(|ch| {
                if FontStrike::slot(ch).is_some() {
                    ch
                } else {
                    ' '
                }
            })
            .collect();
        Command::Label {
            left,
            baseline: anchor.y.round(),
            text: std::ffi::CString::new(supported).unwrap(),
            size,
            color,
            texture: texture.id(),
            extent,
        }
        .paint(painter);
    }

    /// Text turned about its anchor by `angle` radians, clockwise on the display.
    /// A quarter turn counterclockwise, `-FRAC_PI_2`, reads from bottom to top
    /// as on a chart's vertical axis. The run is laid out as [`InstrumentFont::text`]
    /// would place it, then rotated, so the glyphs keep their calibrated masks.
    #[allow(clippy::too_many_arguments)]
    pub fn text_rotated(
        &self,
        painter: &Painter,
        anchor: Pos2,
        size: FontSize,
        align: TextAlign,
        text: &str,
        color: Color32,
        angle: f32,
    ) {
        self.text_transformed(
            painter,
            anchor,
            size,
            align,
            text,
            color,
            Vec2::splat(1.),
            angle,
        );
    }

    /// Draw an instrument readout using the selected bitmap strike. Scaling
    /// changes the run's on-screen dimensions around its baseline anchor,
    /// leaving the font atlas, glyph UVs and other display text untouched.
    #[allow(clippy::too_many_arguments)]
    pub fn text_transformed(
        &self,
        painter: &Painter,
        anchor: Pos2,
        size: FontSize,
        align: TextAlign,
        text: &str,
        color: Color32,
        scale: Vec2,
        angle: f32,
    ) {
        if !(scale.is_finite() && scale.x > 0. && scale.y > 0.) {
            return;
        }
        let texture = &self.0[size as usize];
        let cell = Vec2::from(size.cell().map(f32::from));
        let scaled = cell * scale;
        let extent = texture.size_vec2();
        let anchor = anchor.round();
        let left = align
            .left(anchor.x, scaled.x * text.chars().count() as f32)
            .round();
        let top = anchor.y - f32::from(size.baseline()) * scale.y;
        let mut mesh = egui::Mesh::with_texture(texture.id());
        for (index, ch) in text.chars().enumerate() {
            if let Some(slot @ 1..) = FontStrike::slot(ch) {
                let uv = vec2((slot % 16) as f32, (slot / 16) as f32) * cell;
                mesh.add_rect_with_uv(
                    Rect::from_min_size(pos2(left + index as f32 * scaled.x, top), scaled),
                    Rect::from_min_max((uv / extent).to_pos2(), ((uv + cell) / extent).to_pos2()),
                    color,
                );
            }
        }
        mesh.rotate(egui::emath::Rot2::from_angle(angle), anchor);
        painter.add(egui::Shape::mesh(mesh));
    }
}

/// The twelve softkey labels along the bottom edge of a native display, in
/// the stock layout: equal keys across the full width, each outlined in the
/// border color with its label centered in the small strike. A lit key is
/// filled and its label drawn in the lit ink.
pub struct SoftkeyBar<'a> {
    pub font: &'a InstrumentFont,
    /// Left to right; an empty label leaves the key blank.
    pub labels: [&'a str; 12],
    pub lit: [bool; 12],
    /// Top edge of the outline. The keys run to the bottom of the display.
    pub top: f32,
    pub border: u32,
    pub fill: u32,
    pub ink: u32,
    pub lit_fill: u32,
    pub lit_ink: u32,
}
impl SoftkeyBar<'_> {
    /// Left and right edge of key `index` (0 to 11), whole texels.
    pub fn key_edges(index: usize) -> [f32; 2] {
        let width = f32::from(crate::DISPLAY_SIZE[0]) / 12.;
        [index, index + 1].map(|i| (width * i as f32).round())
    }

    pub fn paint(&self, draw: &InstrumentPainter) {
        let bottom = f32::from(crate::DISPLAY_SIZE[1]);
        let height = bottom - self.top;
        let edges = (0..12).map(Self::key_edges);
        draw.rects(
            edges.clone().map(|[l, r]| [l, self.top, r - l, height]),
            self.border,
        );
        for (i, [l, r]) in edges.enumerate() {
            let lit = self.lit[i];
            draw.rect(
                l + 1.,
                self.top + 2.,
                r - l - 2.,
                height - 2.,
                if lit { self.lit_fill } else { self.fill },
            );
            if !self.labels[i].is_empty() {
                self.font.text(
                    &draw.painter,
                    draw.point([(l + r) / 2., self.top + 18.]),
                    FontSize::Small,
                    TextAlign::Center,
                    self.labels[i],
                    color(if lit { self.lit_ink } else { self.ink }),
                );
            }
        }
    }
}

/// A calibrated, fixed-cell text widget for numeric indications, units, and labels.
pub struct Readout<'a> {
    pub font: &'a InstrumentFont,
    pub text: &'a str,
    pub size: FontSize,
    pub color: Color32,
}
impl Readout<'_> {
    fn extent(&self) -> Vec2 {
        let [w, h] = self.size.cell().map(f32::from);
        vec2(w * self.text.chars().count() as f32, h)
    }
    /// Place a readout at a measured display baseline without moving the layout cursor.
    pub fn at(self, ui: &mut egui::Ui, baseline: Pos2, align: TextAlign) -> egui::Response {
        let extent = self.extent();
        let left = align.left(baseline.x, extent.x).round();
        let top = baseline.y.round() - f32::from(self.size.baseline());
        ui.place(Rect::from_min_size(pos2(left, top), extent), self)
    }
}
impl egui::Widget for Readout<'_> {
    fn ui(self, ui: &mut egui::Ui) -> egui::Response {
        let (rect, response) = ui.allocate_exact_size(self.extent(), egui::Sense::hover());
        let baseline = rect.min + vec2(0., f32::from(self.size.baseline()));
        self.font.text(
            &ui.painter_at(rect),
            baseline,
            self.size,
            TextAlign::Left,
            self.text,
            self.color,
        );
        response
    }
}

/// Drawing primitives in local, top-down instrument coordinates. Use the origin of
/// the rectangle allocated by the enclosing egui widget.
pub struct InstrumentPainter {
    pub painter: Painter,
    pub origin: Pos2,
}
pub fn color(argb: u32) -> Color32 {
    let [a, r, g, b] = argb.to_be_bytes();
    Color32::from_rgba_unmultiplied(r, g, b, a)
}
impl InstrumentPainter {
    pub fn point(&self, p: [f32; 2]) -> Pos2 {
        self.origin + Vec2::from(p)
    }
    fn snapped_rect(&self, [x, y, w, h]: [f32; 4]) -> Option<Rect> {
        (w > 0. && h > 0.).then(|| {
            Rect::from_min_max(
                self.point([x.round(), y.round()]),
                self.point([(x + w).round(), (y + h).round()]),
            )
        })
    }
    pub fn rect(&self, x: f32, y: f32, w: f32, h: f32, col: u32) {
        if let Some(rect) = self.snapped_rect([x, y, w, h]) {
            Command::Rect(rect, color(col)).paint(&self.painter);
        }
    }
    /// Paint consecutive, same-color rectangles as one command, preserving the gaps.
    pub fn rects(&self, bounds: impl IntoIterator<Item = [f32; 4]>, col: u32) {
        let mut rects = bounds.into_iter().filter_map(|r| self.snapped_rect(r));
        let Some(first) = rects.next() else { return };
        let command = match rects.next() {
            None => Command::Rect(first, color(col)),
            Some(second) => Command::rects([first, second].into_iter().chain(rects), color(col)),
        };
        command.paint(&self.painter);
    }
    /// Independent strokes of the same width and color, in painter-local coordinates.
    pub fn segments(&self, lines: impl IntoIterator<Item = [[f32; 2]; 2]>, col: u32, width: f32) {
        let mut lines = lines.into_iter();
        let Some(first) = lines.next() else { return };
        let Some(second) = lines.next() else {
            self.line(first[0], first[1], col, width);
            return;
        };
        let points = [first, second]
            .into_iter()
            .chain(lines)
            .map(|pair| pair.map(|p| vertex(self.point(p))))
            .collect();
        Command::Segments(points, Stroke::new(width, color(col))).paint(&self.painter);
    }
    pub fn line(&self, a: [f32; 2], b: [f32; 2], col: u32, width: f32) {
        Command::Stroke(
            vec![vertex(self.point(a)), vertex(self.point(b))],
            Stroke::new(width, color(col)),
        )
        .paint(&self.painter);
    }
    pub fn tri(&self, pts: [[f32; 2]; 3], col: u32) {
        Command::Fill(pts.map(|p| vertex(self.point(p))).to_vec(), color(col)).paint(&self.painter);
    }
    /// A filled convex polygon through the points, unsnapped. Fewer than three
    /// points draw nothing.
    pub fn polygon(&self, pts: &[[f32; 2]], col: u32) {
        if pts.len() >= 3 {
            Command::Fill(
                pts.iter().map(|&p| vertex(self.point(p))).collect(),
                color(col),
            )
            .paint(&self.painter);
        }
    }
    /// One connected stroke through the points. Fewer than two points draw nothing.
    pub fn polyline(&self, pts: &[[f32; 2]], col: u32, width: f32) {
        if pts.len() >= 2 {
            Command::Stroke(
                pts.iter().map(|&p| vertex(self.point(p))).collect(),
                Stroke::new(width, color(col)),
            )
            .paint(&self.painter);
        }
    }
    pub fn arc(&self, center: [f32; 2], r: f32, start: f32, sweep: f32, col: u32, width: f32) {
        if r <= 0. || sweep == 0. {
            return;
        }
        let center = self.point(center);
        let steps = (r * sweep.to_radians().abs() / 2.).ceil().clamp(2., 720.) as usize;
        let points = (0..=steps)
            .map(|i| {
                let (s, c) = (start + sweep * i as f32 / steps as f32)
                    .to_radians()
                    .sin_cos();
                vertex(center + vec2(c, s) * r)
            })
            .collect();
        Command::Stroke(points, Stroke::new(width, color(col))).paint(&self.painter);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn cached_background_retains_its_texture_and_alpha() {
        let mut renderer = Renderer::default();
        let mut page = Page::new([2, 1], 0, Duration::ZERO).unwrap();
        let mut texture = renderer.context().load_texture(
            "overlay",
            ColorImage::filled([1, 1], Color32::from_white_alpha(128)),
            TextureOptions::NEAREST,
        );
        for update in [false, true] {
            if update {
                texture.set(
                    ColorImage::filled([1, 1], Color32::RED),
                    TextureOptions::NEAREST,
                );
            }
            assert!(renderer.update(&mut page, |ui, layer| {
                let x = if layer == Layer::Background { 0. } else { 1. };
                ui.painter().image(
                    texture.id(),
                    Rect::from_min_size(pos2(x, 0.), vec2(1., 1.)),
                    Rect::from_min_max(Pos2::ZERO, pos2(1., 1.)),
                    Color32::WHITE,
                );
            }));
            let texels = page.pixels().unwrap().as_chunks::<4>().0;
            assert_eq!(texels[0], [255, 255, 255, 128]);
            assert_eq!(texels[1], if update { [0, 0, 255, 255] } else { texels[0] });
            assert!(!page.blit([0, 0, 2, 1], [0, 0]));
        }
    }

    #[test]
    fn polygon_and_polyline_fill_their_texels() {
        let mut renderer = Renderer::default();
        let mut page = Page::new([8, 8], 0xff000000, Duration::ZERO).unwrap();
        assert!(renderer.update(&mut page, |ui, layer| {
            let draw = InstrumentPainter {
                painter: ui.painter().clone(),
                origin: Pos2::ZERO,
            };
            if layer == Layer::Indications {
                // A diamond, a degenerate polygon and a polyline along row 7.
                draw.polygon(&[[0., 3.], [3., 0.], [6., 3.], [3., 6.]], 0xffff0000);
                draw.polygon(&[[0., 0.], [8., 0.]], 0xffffffff);
                draw.polyline(&[[0., 7.5], [4., 7.5], [8., 7.5]], 0xff00ff00, 1.);
                draw.polyline(&[[0., 0.]], 0xffffffff, 1.);
            }
        }));
        let px = page.pixels().unwrap().as_chunks::<4>().0;
        assert_eq!(px[3 * 8 + 3], [0, 0, 255, 255]);
        assert_eq!(px[0], [0, 0, 0, 255]);
        assert_eq!(px[7], [0, 0, 0, 255]);
        assert_eq!(px[7 * 8 + 2][1], 255);
        assert_eq!(px[7 * 8 + 6][1], 255);
    }

    #[test]
    fn bar_tape_and_arc_gauges_keep_scales_cached_and_pointers_live() {
        const GREEN: u32 = 0xff00ff00;
        const RED: u32 = 0xffff0000;
        const WHITE: u32 = 0xffffffff;
        let bar = BarGauge {
            scale: LinearScale {
                range: [0., 100.],
                positions: [10., 110.],
            },
            bands: &[(20., 80., GREEN), (80., 100., RED)],
            frame_color: WHITE,
            style: BarStyle::BAND,
        };
        let tape = TapeGauge {
            x: 140.,
            scale: LinearScale {
                range: [0., 10.],
                positions: [100., 40.],
            },
            bands: &[(0., 10., GREEN)],
            band_width: -8.,
            rail_width: 1.,
            frame_color: WHITE,
            pointer: [2., 14., 5.],
            outline: 0,
        };
        let arc = ArcGauge {
            center: [60., 100.],
            band: [30., 6.],
            range: [0., 100.],
            start_degrees: 180.,
            sweep_degrees: 180.,
            bands: &[(0., 100., GREEN)],
            rim: [34.5, 1.],
            rim_color: WHITE,
            foot: 25.,
            pointer: [26., 12., 5.],
        };
        assert_eq!(tape.band_rect(0., 5.), [132., 70., 8., 30.]);
        assert_eq!(arc.degrees(50.), 270.);
        assert_eq!(arc.degrees(500.), 360.);
        let mut renderer = Renderer::default();
        let mut page = Page::new([160, 120], 0xff000000, Duration::ZERO).unwrap();
        for reading in [None, Some(50.)] {
            assert!(renderer.update(&mut page, |ui, layer| {
                let draw = InstrumentPainter {
                    painter: ui.painter().clone(),
                    origin: Pos2::ZERO,
                };
                let live = reading.map(|v| (v, WHITE));
                bar.paint_at(&draw, 30., layer, live);
                tape.paint(&draw, layer, reading.map(|v| (v / 10., WHITE)));
                if layer == Layer::Background {
                    tape.ticks(&draw, [0., 10.], 15., 2., RED);
                }
                arc.paint(&draw, layer, live);
            }));
            let px = page.pixels().unwrap().as_chunks::<4>().0;
            let at = |x: usize, y: usize| px[y * 160 + x];
            let (green, red, white, black) =
                ([0, 255, 0, 255], [0, 0, 255, 255], [255; 4], [0, 0, 0, 255]);
            // Bar: thick bands standing on a hairline between two end stops.
            assert_eq!(at(50, 25), green);
            assert_eq!(at(100, 25), red);
            assert_eq!(at(15, 25), black);
            assert_eq!([at(9, 16), at(110, 16), at(60, 30)], [white; 3]);
            assert_eq!(at(60, 32), black);
            // Tape: bands left of the rail, graduations across them.
            assert_eq!(at(135, 50), green);
            assert_eq!(at(140, 50), white);
            assert_eq!([at(126, 99), at(126, 40)], [red; 2]);
            // Arc: the band under its rim.
            assert_eq!(at(60, 70), green);
            assert!(at(60, 65).iter().all(|&c| c > 240));
            assert_eq!(at(60, 62), black);
            assert!(at(30, 99)[0] > 0 || at(30, 100)[0] > 0);
            // The pointers appear with a reading and nowhere else.
            let pointers = [at(60, 15), at(128, 70), at(60, 85)];
            assert_eq!(pointers, [if reading.is_some() { white } else { black }; 3]);
        }
        // Without a finite reading there is no pointer position to label.
        let mut draw_nothing = |value| {
            let mut x = None;
            renderer.update(&mut page, |ui, layer| {
                let draw = InstrumentPainter {
                    painter: ui.painter().clone(),
                    origin: Pos2::ZERO,
                };
                if layer == Layer::Indications {
                    x = bar.paint_at(&draw, 30., layer, value);
                }
            });
            x
        };
        assert_eq!(draw_nothing(Some((f32::NAN, WHITE))), None);
        assert_eq!(draw_nothing(Some((200., WHITE))), Some(110.));
    }

    #[test]
    fn cylinder_bars_share_one_scale_with_their_rail() {
        const GREEN: u32 = 0xff00ff00;
        const RED: u32 = 0xffff0000;
        const CYAN: u32 = 0xff00ffff;
        const WHITE: u32 = 0xffffffff;
        assert_eq!(hottest(&[f32::NAN, 3., 5., 5.]), Some(2));
        assert_eq!(hottest(&[f32::NAN; 2]), None);
        assert_eq!(hottest(&[]), None);
        let scale = LinearScale {
            range: [0., 100.],
            positions: [70.5, 10.5],
        };
        let bars = CylinderBars {
            first: 20.,
            pitch: 20.,
            width: 14.,
            scale,
        };
        let rail = ScaleRail {
            x: 70.5,
            scale,
            color: WHITE,
            width: 1.,
            bands: &[(90., 100., RED)],
            band: [-6.5, 6.],
        };
        assert_eq!(bars.center(2), 60.);
        let mut renderer = Renderer::default();
        let mut page = Page::new([80, 80], 0xff000000, Duration::ZERO).unwrap();
        assert!(renderer.update(&mut page, |ui, layer| {
            let draw = InstrumentPainter {
                painter: ui.painter().clone(),
                origin: Pos2::ZERO,
            };
            if layer == Layer::Background {
                rail.paint(&draw);
                rail.ticks(&draw, [0., 50., 100.], -9., 1.);
            } else {
                bars.column(0, 12., WHITE).paint(&draw, 30., GREEN, None);
                bars.paint(&draw, 1, 50., GREEN, Some((80., CYAN)));
                bars.paint(&draw, 2, f32::NAN, GREEN, None);
            }
        }));
        let px = page.pixels().unwrap().as_chunks::<4>().0;
        let at = |x: usize, y: usize| px[y * 80 + x];
        let (green, black) = ([0, 255, 0, 255], [0, 0, 0, 255]);
        // The first column hangs from a dotted leader; the second has none.
        assert_eq!([at(20, 12), at(20, 15)], [[255; 4], black]);
        assert_eq!([at(14, 60), at(26, 60), at(20, 51)], [green, green, black]);
        assert_eq!([at(33, 55), at(46, 55), at(40, 35)], [green, green, black]);
        assert_eq!([at(32, 55), at(47, 55)], [black; 2]);
        // The peak marker overhangs its column by a texel on each side.
        assert_eq!([at(32, 22), at(47, 22)], [[255, 255, 0, 255]; 2]);
        // A missing reading draws nothing.
        assert!((0..80).all(|y| at(60, y) == black));
        // The rail, a graduation and the limit band beside it.
        assert_eq!([at(70, 40), at(65, 40)], [[255; 4]; 2]);
        assert_eq!(at(65, 45), black);
        assert_eq!(at(66, 13), [0, 0, 255, 255]);
    }

    #[test]
    fn softkeys_tile_the_display_width() {
        let mut right = 0.;
        for i in 0..12 {
            let [l, r] = SoftkeyBar::key_edges(i);
            assert_eq!(l, right);
            assert!((85. ..=86.).contains(&(r - l)));
            right = r;
        }
        assert_eq!(right, 1024.);
    }

    /// Needs the simulator's font: set XPLANE_PATH to the X-Plane folder.
    #[test]
    #[ignore]
    fn softkey_bar_and_rotated_text_paint_with_the_installed_font() {
        let root = std::env::var_os("XPLANE_PATH").expect("XPLANE_PATH");
        let face = ProFont::load(std::path::Path::new(&root)).unwrap();
        let mut renderer = Renderer::default();
        let font = InstrumentFont::new(renderer.context(), &face);
        let mut page = Page::new(crate::DISPLAY_SIZE, 0xff000000, Duration::ZERO).unwrap();
        let mut labels = [""; 12];
        labels[0] = "ENGINE";
        let mut lit = [false; 12];
        lit[0] = true;
        assert!(renderer.update(&mut page, |ui, layer| {
            let draw = InstrumentPainter {
                painter: ui.painter().clone(),
                origin: Pos2::ZERO,
            };
            if layer == Layer::Background {
                SoftkeyBar {
                    font: &font,
                    labels,
                    lit,
                    top: 742.,
                    border: 0xffffffff,
                    fill: 0xff202020,
                    ink: 0xffffffff,
                    lit_fill: 0xffffffff,
                    lit_ink: 0xff000000,
                }
                .paint(&draw);
                font.text_rotated(
                    &draw.painter,
                    pos2(100., 300.),
                    FontSize::Medium,
                    TextAlign::Center,
                    "WEIGHT",
                    Color32::WHITE,
                    -std::f32::consts::FRAC_PI_2,
                );
                for (x, scale) in [(200., 1.), (300., 2.), (400., 0.), (500., f32::NAN)] {
                    font.text_transformed(
                        &draw.painter,
                        pos2(x, 200.),
                        FontSize::Large,
                        TextAlign::Right,
                        "88",
                        Color32::WHITE,
                        Vec2::splat(scale),
                        0.,
                    );
                }
            }
        }));
        let px = page.pixels().unwrap().as_chunks::<4>().0;
        let at = |x: usize, y: usize| px[y * 1024 + x];
        // Outline, unlit fill, lit fill and the label ink on the lit key.
        assert_eq!(at(100, 742), [255; 4]);
        assert_eq!(at(130, 760), [32, 32, 32, 255]);
        assert_eq!(at(3, 765), [255; 4]);
        assert!((735..765).any(|y| (20..66).any(|x| at(x, y)[0] < 64)));
        // The rotated run is tall and narrow, left of its baseline.
        let inked = |x: usize, y: usize| at(x, y)[0] > 128;
        assert!((270..330).any(|y| (84..100).any(|x| inked(x, y))));
        assert!(!(270..330).any(|y| (101..120).any(|x| inked(x, y))));
        assert!(!(150..250).any(|y| (84..100).any(|x| inked(x, y))));
        // Each run expands left and above its own right-hand baseline.
        assert!((175..200).any(|y| (172..200).any(|x| inked(x, y))));
        assert!(!(150..200).any(|y| (144..172).any(|x| inked(x, y))));
        assert!((155..175).any(|y| (244..272).any(|x| inked(x, y))));
        assert!(!(150..210).any(|y| (301..540).any(|x| inked(x, y))));
    }

    #[test]
    fn native_texels_clip_and_repaint_with_partial_texture_updates() {
        let mut renderer = Renderer::default();
        let mut page = Page::new([6, 4], 0xff202020, Duration::ZERO).unwrap();
        let mut image = renderer.context().load_texture(
            "test",
            ColorImage::new([2, 1], vec![Color32::RED, Color32::WHITE]),
            TextureOptions::NEAREST,
        );
        for (foreground, expected_bgra) in [
            (Color32::WHITE, [255; 4]),
            (Color32::GREEN, [0, 255, 0, 255]),
            // Half-covered white over blue in linear light.
            (Color32::from_white_alpha(128), [255, 188, 188, 255]),
        ] {
            image.set_partial(
                [1, 0],
                ColorImage::filled([1, 1], foreground),
                TextureOptions::NEAREST,
            );
            assert!(renderer.update(&mut page, |ui, layer| {
                let painter = ui
                    .painter()
                    .with_clip_rect(Rect::from_min_max(pos2(1., 1.), pos2(4., 3.)));
                let draw = InstrumentPainter {
                    painter,
                    origin: Pos2::ZERO,
                };
                match layer {
                    Layer::Background => draw.rect(-3., 0., 9., 4., 0xff0000ff),
                    Layer::Indications => {
                        draw.painter.image(
                            image.id(),
                            Rect::from_min_size(pos2(2., 1.), vec2(2., 1.)),
                            Rect::from_min_max(Pos2::ZERO, pos2(1., 1.)),
                            Color32::WHITE,
                        );
                    }
                }
            }));
            let pixels = page.pixels().unwrap().as_chunks::<4>().0;
            assert_eq!(pixels[7], [255, 0, 0, 255]);
            assert_eq!(pixels[8], [0, 0, 255, 255]);
            assert_eq!(pixels[9], expected_bgra);
            for i in [0, 4, 6, 10, 18] {
                assert_eq!(pixels[i], [32, 32, 32, 255]);
            }
        }
    }
}
